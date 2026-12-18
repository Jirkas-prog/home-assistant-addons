
const units=['B/s','KiB/s','MiB/s','GiB/s'];

function rate(bytes, lang) {
  const exponent = Math.min(3, Math.max(0, Math.floor(Math.log2(bytes || 1) / 10)));
  const number = new Intl.NumberFormat(lang,{maximumFractionDigits: exponent ? 1 : 0});
  return number.format(bytes / 1024**exponent) + ' ' + units[exponent];
}

// Round up within one unit so the grid labels stay readable even at low rates.
function rateScale(points, lang) {
  const peak = points.reduce((max,p)=>Math.max(max,p.read ?? 0,p.write ?? 0),4);
  const unit = Math.min(3,Math.floor(Math.log2(peak)/10));
  const size = 1024**unit;
  const step = peak / size / 4;
  const magnitude = 10**Math.floor(Math.log10(step));
  const top = [1,2,2.5,4,5,8,10].find(n=>n*magnitude>=step) * magnitude * 4;
  const number = new Intl.NumberFormat(lang,{maximumFractionDigits:2});
  return {max:top*size, label:part=>number.format(part*top)+(part===1?' '+units[unit]:'')};
}

function prepareSeries(ctx, layout, points, key, color) {
  const {x,y,top,bottom,interval}=layout;
  const line = new Path2D(), area = new Path2D();
  let prev;
  for (const [index,point] of points.entries()) {
    if (!Number.isFinite(point[key])) { prev=null; continue; }
    const px=x(point), py=y(point[key]);
    if (!prev || prev.ageMs-point.ageMs > 2*interval) {
      // Closing each area segment along the baseline avoids shading a gap.
      line.moveTo(px,py);
      area.moveTo(px,bottom);
    }
    line.lineTo(px,py);
    area.lineTo(px,py);
    prev=point;
    const next=points[index+1];
    if (!Number.isFinite(next?.[key]) || point.ageMs-next.ageMs>2*interval) area.lineTo(px,bottom);
  }
  const fade = ctx.createLinearGradient(0,top,0,bottom);
  fade.addColorStop(0,color);
  fade.addColorStop(1,'transparent');
  // Pointer movement only repaints the paths prepared on refresh.
  return () => {
    ctx.globalAlpha=.35;
    ctx.fillStyle=fade;
    ctx.fill(area);
    ctx.globalAlpha=1;
    ctx.strokeStyle=color;
    ctx.lineWidth=2;
    ctx.lineJoin=ctx.lineCap='round';
    ctx.stroke(line);
    if (prev) dot(ctx,x(prev),y(prev[key]),color,2.8);
  };
}

function dot(ctx,x,y,color,radius) {
  ctx.fillStyle=color;
  ctx.beginPath();
  ctx.arc(x,y,radius,0,Math.PI*2);
  ctx.fill();
}

function draw(history, lang, t, percent) {
  const canvas = document.getElementById(percent?'memoryChart':'swapChart');
  const message = document.getElementById(percent?'memoryStatus':'activityStatus');
  const keys = percent ? ['ram','swap'] : ['read','write'];
  const labels = percent ? ['RAM','Swap'] : [t('swapRead'),t('swapWrite')];
  const formatPct = new Intl.NumberFormat(lang,{maximumFractionDigits:1,style:'percent'});
  const format = value=>!Number.isFinite(value) ? '—' : percent ? formatPct.format(value/100) : rate(value,lang);
  const interval=history?.intervalMs || 15000, span=history?.windowMs || 600000;
  const points=(history?.points ?? []).filter(p=>p.ageMs>=0 && p.ageMs<=span);
  const last = history?.status && history.status!=='ready' ? null : points.at(-1);
  for(const key of keys) document.getElementById(key+'Rate').textContent=format(last?.[key]);
  message.hidden=keys.some(key=>Number.isFinite(last?.[key]));
  const unavailable=history?.status==='unavailable' || last;
  message.textContent=message.hidden ? '' : t(unavailable ? 'activityMissing':'firstSample');

  const width=canvas.clientWidth, height=canvas.clientHeight;
  if (!width || !height) return;
  const ratio=window.devicePixelRatio || 1;
  canvas.width=Math.round(width*ratio);
  canvas.height=Math.round(height*ratio);
  const ctx=canvas.getContext('2d');
  ctx.scale(ratio,ratio);
  const style=getComputedStyle(canvas);
  const color=name=>style.getPropertyValue('--'+name).trim();
  const colors=[color('chart-read'),color('chart-write')];
  const font=width<420?10:12;
  ctx.font=font+'px '+style.fontFamily;
  ctx.textBaseline='middle';
  const scale=percent ? {max:100,label:f=>formatPct.format(f)} : rateScale(points,lang);
  const left=Math.ceil(ctx.measureText(scale.label(1)).width)+10;
  const top=font, bottom=height-2*font-5, right=width-5;
  if (right<=left || bottom<=top) return;
  const x=p=>right-(right-left)*p.ageMs/span;
  const y=value=>bottom-(bottom-top)*value/scale.max;
  const layout={x,y,top,bottom,interval};
  const series=keys.map((key,i)=>prepareSeries(ctx,layout,points,key,colors[i]));
  // Resizing or switching languages must not move samples forward in time.
  const now=history?.receivedAt ?? Date.now();
  const clock={hour:'2-digit',minute:'2-digit',hourCycle:'h23'};
  const ticks=new Intl.DateTimeFormat(lang,clock);
  const instant=new Intl.DateTimeFormat(lang,{...clock,second:'2-digit'});

  function graph() {
    ctx.clearRect(0,0,width,height);
    ctx.fillStyle=color('muted');
    ctx.textAlign='right';
    ctx.strokeStyle=color('chart-grid');
    ctx.lineWidth=1/ratio;
    for(let i=0;i<=4;i++) {
      const row=(Math.round(y(i*scale.max/4)*ratio)+.5)/ratio;
      ctx.fillText(scale.label(i/4),left-10,row);
      ctx.beginPath();ctx.moveTo(left,row);ctx.lineTo(right,row);ctx.stroke();
    }
    const count=Math.max(2,Math.min(span===3600000?6:5,Math.floor((right-left)/66)));
    for(let i=0;i<=count;i++) {
      ctx.textAlign=i===0?'left':i===count?'right':'center';
      const text=i===count?t('now'):ticks.format(now-span*(1-i/count));
      ctx.fillText(text,left+(right-left)*i/count,height-font+1);
    }
    for (const paint of series) paint();
  }

  let selected=-1;
  function select(index) {
    if (selected===index) return;
    selected=index;
    graph();
    const p=points[index];
    if (!p) {canvas.removeAttribute('aria-description');return;}
    const px=x(p), time=instant.format(now-p.ageMs);
    const lines=keys.map((key,i)=>labels[i]+'  '+format(p[key]));
    canvas.setAttribute('aria-description',[time,...lines].join(' · '));
    ctx.strokeStyle=color('muted');
    ctx.lineWidth=1;
    ctx.beginPath();ctx.moveTo(px,top);ctx.lineTo(px,bottom);ctx.stroke();
    keys.forEach((key,i)=>{
      if(Number.isFinite(p[key])) dot(ctx,px,y(p[key]),colors[i],4);
    });
    const box=Math.min(width-2,Math.max(...lines.map(s=>ctx.measureText(s).width))+40);
    const start=Math.max(1,px+box+12>width?px-box-12:px+12);
    ctx.fillStyle='#14202b';
    ctx.strokeStyle='#405163';
    ctx.beginPath();ctx.roundRect(start,top,box,72,8);ctx.fill();ctx.stroke();
    ctx.textAlign='left';
    ctx.fillStyle='#ecf2fa';
    ctx.fillText(time,start+11,top+14);
    lines.forEach((line,i)=>{
      ctx.fillStyle=colors[i];
      ctx.fillText(line,start+11,top+35+i*20,box-20);
    });
  }

  function pointAt(event) {
    const rect=canvas.getBoundingClientRect();
    const pos=(event.clientX-rect.left)*width/rect.width;
    let distance=Math.max(6,(right-left)*interval/span*.55), closest=-1;
    for(const [i,p] of points.entries()) {
      const delta=Math.abs(x(p)-pos);
      if(delta<=distance){distance=delta;closest=i;}
    }
    return closest;
  }
  canvas.removeAttribute('aria-description');
  canvas.tabIndex=points.length ? 0 : -1;
  canvas.onpointermove=e=>select(pointAt(e));
  canvas.onpointerdown=e=>select(pointAt(e));
  canvas.onpointerleave=e=>{if(e.pointerType!=='touch')select(-1);};
  canvas.onblur=canvas.onpointercancel=()=>select(-1);
  canvas.onkeydown=e=>{
    if (!points.length) return;
    switch(e.key) {
      case 'Escape':select(-1);break;
      case 'Home':select(0);break;
      case 'End':select(points.length-1);break;
      case 'ArrowLeft':select(selected<0?points.length-1:Math.max(0,selected-1));break;
      case 'ArrowRight':select(Math.min(points.length-1,selected+1));break;
      default:return;
    }
    e.preventDefault();
  };
  graph();
}

export function drawActivity(activity,lang,t) {
  draw(activity,lang,t,false);
}

export function drawUtilization(utilization,lang,t) {
  draw(utilization,lang,t,true);
}
