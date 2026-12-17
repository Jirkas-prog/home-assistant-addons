import { escapeHTML as e, groupName, entityIds } from './model.js?v=1.2.3';
import { I } from './artwork.js?v=1.2.3';

export function orderedGroups(schedules, saved = []) {
  const rest = new Map(schedules.map(s=>[s.schedule_id,s]));
  const groups = new Map();
  for (const {name,ids} of saved) {
    const rows = [];
    for (const id of ids) {
      const row = rest.get(id);
      if (row && groupName(row)===name) { rows.push(row);rest.delete(id); }
    }
    groups.set(name,rows);
  }
  for(const s of rest.values()) {
    const group = groupName(s);
    if (!groups.has(group)) groups.set(group,[]);
    groups.get(group).push(s);
  }
  return [...groups].filter(([name,items])=>name||items.length);
}

export function moveItem(groups, from, row, to, position) {
  const source = row == null ? groups : groups[from].ids;
  const target = row == null ? groups : groups[to].ids;
  const index = row == null ? from : row;
  const [item] = source.splice(index,1);
  target.splice(position - (source===target && position>index ? 1 : 0),0,item);
}

export function removeGroup(groups,index) {
  const [group]=groups.splice(index,1);
  if (!group.ids.length) return;
  let dest=groups.find(g=>!g.name);
  if (!dest) { dest={name:'',ids:[]}; groups.push(dest); }
  dest.ids.push(...group.ids);
}

export function organize(ui) {
  const t=k=>ui.t(k), dialog=ui.$('#editor'), q=sel=>dialog.querySelector(sel);
  const before=structuredClone(ui.info.layout);
  let groups=structuredClone(before);
  const plans=new Map(ui.schedules.map(s=>[s.schedule_id,s]));
  const title=g=>g.name||t('Bez skupiny');
  const label=i=>e(title(groups[i]));
  const button=(act,icon,name,disabled=false)=>`<button type="button" class="order-btn ${act}" data-move="${act}" title="${e(name)}" aria-label="${e(name)}" ${disabled?'disabled':''}>${I(icon)}</button>`;
  const controls=(ix,n,name)=>button('up','chevron',t('Posunout nahoru')+' · '+name,!ix)+button('down','chevron',t('Posunout dolů')+' · '+name,ix===n-1);
  const grip=name=>button('grip','grip',t('Přetáhnout')+' · '+name);
  dialog.innerHTML=`<div class="order-box"><div class="dialog-head"><h2 id="dialog-title">${t('Uspořádat skupiny a časovače')}</h2><button class="icon" data-action="close" aria-label="${t('Zavřít')}">${I('close')}</button></div>
    <div class="order-tools"><input maxlength="60" aria-label="${t('Název nové skupiny')}" placeholder="${t('Název nové skupiny')}"><button class="secondary" data-move="add">${I('plus')}${t('Přidat skupinu')}</button></div>
    <div class="order-body"></div><div class="order-msg" role="status"></div>
    <div class="form-actions"><button data-move="undo">${I('undo')}${t('Zpět')}</button><button data-action="close">${t('Zrušit')}</button><button class="primary" data-move="save">${t('Uložit změny')}</button></div></div>`;
  const box=q('.order-box'), body=q('.order-body'), msg=q('.order-msg'), input=q('.order-tools input');
  const history=[];
  const backup=()=>history.push(structuredClone(groups));
  function draw(focus) {
    body.innerHTML=groups.map((g,i)=>`<section class="order-group" data-g="${i}" style="--tone:var(--c${i%5})">
      <div class="order-head">${grip(title(g))}<span class="order-emblem">${I('list')}</span><strong>${label(i)}</strong><b>${g.ids.length}</b><span class="order-spacer"></span>${controls(i,groups.length,title(g))}${g.name?button('remove','trash',t('Odebrat skupinu')+' · '+g.name):''}</div>
      ${g.ids.map((id,j)=>{
        const plan=plans.get(id), name=plan?.name||t('Bez názvu');
        const icon=({light:'lamp',fan:'fan',switch:'plug',cover:'blind'})[entityIds(plan||{timeslots:[]})[0]?.split('.')[0]]||'clock';
        return `<div class="order-row" data-r="${j}">${grip(name)}<span class="order-number">${j+1}</span><span class="order-emblem">${I(icon)}</span><strong>${e(name)}</strong>
        <div class="order-actions">${controls(j,g.ids.length,name)}
        <select aria-label="${t('Přesunout do skupiny')} · ${e(name)}">${groups.map((group,k)=>`<option value="${k}" ${k===i?'selected':''}>${label(k)}</option>`).join('')}${groups.some(x=>!x.name)?'':`<option value="${groups.length}">${t('Bez skupiny')}</option>`}</select></div></div>`;
      }).join('') || `<div class="drop-empty">${t('Sem přetáhněte časovač')}</div>`}
    </section>`).join('');
    q('[data-move=undo]').disabled=!history.length;
    q('[data-move=save]').disabled=JSON.stringify(before)===JSON.stringify(groups);
    if(focus) {
      const item=q(focus);
      item?.scrollIntoView({block:'nearest'});
      item?.querySelector('.grip')?.focus({preventScroll:true});
    }
  }
  const location=el=>[Number(el.closest('[data-g]').dataset.g),el.closest('[data-r]')?Number(el.closest('[data-r]').dataset.r):null];
  function move(i,j,k,pos) {
    const from=j===null?i:j;
    if((j===null||i===k)&&(pos===from||pos===from+1)) return;
    backup();
    if(k===groups.length && j!==null) groups.push({name:'',ids:[]});
    moveItem(groups,i,j,k,pos);
    const at=pos-((j===null||i===k)&&pos>from?1:0);
    msg.textContent='';
    draw(j===null?`[data-g="${at}"]`:`[data-g="${k}"] [data-r="${at}"]`);
  }
  input.onkeydown=ev=>{if(ev.key==='Enter'){ev.preventDefault();q('[data-move=add]').click()}};
  body.onchange=ev=>{
    if(!ev.target.matches('select')||ui.busy)return;
    const [i,j]=location(ev.target), k=Number(ev.target.value);
    move(i,j,k,groups[k]?.ids.length||0);
  };
  box.onclick=async ev=>{
    const button=ev.target.closest('[data-move]');
    if(!button||ui.busy||button.disabled)return;
    const act=button.dataset.move;
    msg.textContent='';
    if(act==='add') {
      const name=input.value.trim();
      if(!name||groups.some(g=>title(g).toLocaleLowerCase()===name.toLocaleLowerCase())) {
        msg.textContent=t('Zadejte jedinečný název skupiny.');input.focus();return;
      }
      backup();groups.push({name,ids:[]});input.value='';draw(`[data-g="${groups.length-1}"]`);
    } else if(act==='undo') {groups=history.pop();draw();}
    else if(act==='save') {
      if(!ui.canWrite)return;
      const layout=groups.filter(g=>g.name||g.ids.length);
      ui.busy=true;box.inert=true;button.textContent=t('Ukládání…');
      try {
        await ui._hass.callWS({type:'scheduler/workflow_layout',before,layout});
        ui.folded.clear();dialog.close();await ui.refresh();
        ui.toast(()=>ui.t('Uspořádání uloženo.'));
      } catch(error) {
        msg.textContent=error.code==='layout_conflict'?t('Skupiny se mezitím změnily. Zavřete okno a otevřete ho znovu.'):t('Uspořádání se nepodařilo uložit.');
        await ui.refresh();
      } finally {ui.busy=false;box.inert=false;button.textContent=t('Uložit změny');ui.render();}
    } else if(act!=='grip'){
      const [i,j]=location(button);
      if(act==='remove'){backup();const count=groups[i].ids.length;removeGroup(groups,i);if(count)msg.textContent=t('Časovače zůstaly zachované v části Bez skupiny.');draw();}
      else move(i,j,i,(j??i)+(act==='up'?-1:2));
    }
  };
  body.onpointerdown=ev=>{
    const handle=ev.target.closest('.grip');
    if(!handle||!ev.isPrimary||ev.button!==0||ui.busy)return;
    const [i,j]=location(handle), region=body.getBoundingClientRect();
    let dest,frame,x=ev.clientX,y=ev.clientY;
    handle.setPointerCapture(ev.pointerId);
    const source=handle.closest(j===null?'[data-g]':'[data-r]');
    const clean=()=>body.querySelectorAll('.drop-before,.drop-after').forEach(el=>el.classList.remove('drop-before','drop-after'));
    function update(){
      clean();dest=null;
      const hit=ui.shadowRoot.elementFromPoint(x,y), g=hit?.closest('[data-g]');
      if(!g||!body.contains(g))return;
      const k=Number(g.dataset.g);
      const target=j===null?g:hit.closest('[data-r]')||g;
      const bounds=target.getBoundingClientRect(), after=y>bounds.top+bounds.height/2;
      if(j!==null && target===g){
        dest=[k,groups[k].ids.length];g.classList.add('drop-after');
      }else{
        dest=[k,(j===null?k:Number(target.dataset.r))+Number(after)];
        target.classList.add(after?'drop-after':'drop-before');
      }
    }
    function scroll(){
      const delta=y<region.top+36?-9:y>region.bottom-36?9:0;
      if(delta){body.scrollTop+=delta;update();}
      frame=requestAnimationFrame(scroll);
    }
    handle.onpointermove=event=>{
      x=event.clientX;y=event.clientY;
      if(!frame&&Math.hypot(x-ev.clientX,y-ev.clientY)<4)return;
      if(!frame){source.classList.add('dragging');scroll();}
      update();
    };
    handle.onpointercancel=handle.onlostpointercapture=handle.onpointerup=event=>{
      cancelAnimationFrame(frame); clean();source.classList.remove('dragging');
      handle.onpointermove=handle.onpointerup=handle.onpointercancel=handle.onlostpointercapture=null;
      if(event.type==='pointerup'&&dest) move(i,j,...dest);
    };
  };
  draw();dialog.showModal();
}
