function rate(bytes, lang) {
  const units = ['B/s','KiB/s','MiB/s','GiB/s'];
  const exponent = Math.min(3, Math.max(0, Math.floor(Math.log2(bytes || 1) / 10)));
  const number = new Intl.NumberFormat(lang,{ maximumFractionDigits: exponent ? 1 : 0 });
  return number.format(bytes / 1024**exponent) + ' ' + units[exponent];
}

export function drawActivity(activity, lang, t) {
  const canvas = document.getElementById('swapChart');
  const points = activity?.points ?? [];
  const last = activity?.status === 'ready' ? points.at(-1) : null;
  for (const key of ['read','write']) {
    document.getElementById(key + 'Rate').textContent = last ? rate(last[key],lang) : '—';
  }
  const message = document.getElementById('activityStatus');
  message.hidden = Boolean(last);
  message.textContent = t(activity?.status === 'unavailable' ? 'activityMissing' : 'firstSample');
  const width = canvas.clientWidth, height = canvas.clientHeight;
  if (!width || !height) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext('2d');
  ctx.scale(ratio,ratio);
  const css = getComputedStyle(canvas);
  const color = key => css.getPropertyValue(key).trim();
  const left = 2, right = width-2, top = 8, bottom = height-4;
  const peak = Math.max(2,...points.map(p => Math.max(p.read,p.write)));
  document.getElementById('chartScale').textContent = points.length ? rate(peak,lang) : '—';
  document.getElementById('halfScale').textContent = points.length ? rate(peak/2,lang) : '';
  ctx.strokeStyle = color('--chart-grid');
  for (let i=1;i<5;i++) {
    const x=left+(right-left)*i/5;
    ctx.beginPath(); ctx.moveTo(x,top); ctx.lineTo(x,bottom); ctx.stroke();
  }
  for (const y of [top,(bottom+top)/2,bottom]) {
    ctx.beginPath(); ctx.moveTo(left,y); ctx.lineTo(right,y); ctx.stroke();
  }
  for (const key of ['read','write']) {
    ctx.strokeStyle = ctx.fillStyle = color('--chart-'+key);
    ctx.lineWidth = 2;
    ctx.setLineDash(key === 'write' ? [5,3] : []);
    ctx.lineJoin='round';
    let previous;
    ctx.beginPath();
    for (const point of points) {
      const x = right - point.ageMs / activity.windowMs * (right-left);
      const y = bottom - point[key] / peak * (bottom-top);
      if (!previous || previous.ageMs - point.ageMs > 2 * activity.intervalMs) {
        ctx.moveTo(x,y); ctx.fillRect(x-1,y-1,2,2);
      } else ctx.lineTo(x,y);
      previous = point;
    }
    ctx.stroke();
  }
}
