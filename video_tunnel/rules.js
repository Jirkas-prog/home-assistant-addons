'use strict';

const ruleBatch=new Map();
Object.assign(icons,{
 rgParallel:'M3 12h2a5 5 0 0 0 5-5 2 2 0 0 1 2-2h9m-3-3 3 3-3 3M5 12a5 5 0 0 1 5 5 2 2 0 0 0 2 2h9m-3-3 3 3-3 3',
 rgSolo:'M7 4h13M7 12h10M7 20h7M3 4h.3M3 12h.3M3 20h.3',
 rgGrip:'M8 5h.02M16 5h.02M8 12h.02M16 12h.02M8 19h.02M16 19h.02',
 rgTo1:'M12 3v13m-5-5 5 5 5-5M4 21h16',rgTo0:'M12 21V8m-5 5 5-5 5 5M4 3h16',
 rgPlus:'M5 12h14M12 5v14',rgMinus:'M5 12h14',rgClose:'m6 6 12 12M6 18 18 6',
 rgPreview:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0 M10 8l6 4-6 4z',
 rgArrow:'M3 12h18m-6-6 6 6-6 6',rgLaptop:'M4 4h16v12H4z M2 19h20M10 16h4'
});
function modeName(mode){
 return ({local:t('Raspberry Pi only','Pouze Raspberry Pi'),remote:t('Computers only','Pouze počítače'),
  both:t('Computers and Raspberry Pi','Počítače i Raspberry Pi'),none:t('No encoder','Žádný kodér')})[mode];
}
function encoderName(id){return id==='@local'?'Raspberry Pi':hostLabel(id);}
function groupName(g){return g?t('One at a time','Samostatně'):t('Parallel','Paralelně');}
function rulePlan(row){
 const order=[...row.order],localPosition=row.localPosition||0;
 return {
  mode:!row.enabled?'local':row.localLimit===0?'remote':'both',order,localPosition,
  localLimit:row.localLimit||row.savedLocalLimit||previousLocalLimits.get(row.slug)||1,
  solo:[...(row.solo??(!localPosition&&order.length?['@local']:[]))],
  policy:row.policy??'overflow',disabled:order.filter(id=>!row.enabled||row.disabled?.includes(id)),limits:{}
 };
}
// localPosition is one-based. Zero means "always last".
function fullOrder(plan){
 const ids=[...plan.order];
 ids.splice(plan.localPosition?plan.localPosition-1:ids.length,0,'@local');
 return ids;
}
function ruleGroups(plan){
 const ids=fullOrder(plan);
 return [ids.filter(id=>!plan.solo.includes(id)),ids.filter(id=>plan.solo.includes(id))];
}
function ruleOn(plan,id){return id==='@local'?['local','both'].includes(plan.mode):!plan.disabled.includes(id);}
function ruleLimit(plan,id){return id==='@local'?plan.localLimit:plan.limits[id]??model.peers[id]?.limit??1;}
function planSequence(plan){return ruleGroups(plan).flat().filter(id=>ruleOn(plan,id));}
function planCapacity(plan){return planSequence(plan).reduce((sum,id)=>sum+ruleLimit(plan,id),0);}
function setRuleGroups(plan,groups,disabled=plan.disabled,piOn=ruleOn(plan,'@local')){
 const ids=groups.flat(),i=ids.indexOf('@local'),order=ids.filter(id=>id!=='@local');
 const off=order.filter(id=>disabled.includes(id)),pcOn=off.length<order.length;
 const mode=piOn?(pcOn?'both':'local'):(pcOn?'remote':'none');
 return {...plan,mode,order,disabled:off,localPosition:i===ids.length-1?0:i+1,solo:groups[1]};
}
function changeRuleDevice(plan,id,enabled,limit=ruleLimit(plan,id)){
 const disabled=plan.disabled.filter(key=>key!==id);
 if(!enabled&&id!=='@local')disabled.push(id);
 const result=setRuleGroups(plan,ruleGroups(plan),disabled,id==='@local'?enabled:ruleOn(plan,'@local'));
 if(id==='@local')result.localLimit=limit;
 else{
  result.limits={...plan.limits};
  if(limit===(model.peers[id].limit??1))delete result.limits[id];
  else result.limits[id]=limit;
 }
 return result;
}
function placeEncoder(plan,id,group,position){
 const groups=ruleGroups(plan).map(ids=>ids.filter(key=>key!==id));
 groups[group].splice(position,0,id);
 return setRuleGroups(plan,groups);
}
function moveEncoder(plan,id,delta){
 const g=Number(plan.solo.includes(id)),ids=ruleGroups(plan)[g],idx=ids.indexOf(id),to=idx+delta;
 if(idx<0||to<0||to>=ids.length||Math.abs(delta)!==1)return plan;
 return placeEncoder(plan,id,g,to);
}
function routingRequest(row,plan){
 const {order,localPosition,localLimit,disabled,solo,policy,limits,mode}=plan;
 const validLimit=n=>Number.isInteger(n)&&n>=1&&n<=8;
 const subset=(list,ids)=>new Set(list).size===list.length&&list.every(id=>ids.includes(id));
 if(!['both','remote','local'].includes(mode)||!['overflow','outage'].includes(policy)||
  !validLimit(localLimit)||!Number.isInteger(localPosition)||localPosition<0||localPosition>order.length||
  !subset(order,Object.keys(model.peers))||!subset(solo,fullOrder(plan))||!subset(disabled,order)||
  (order.length!==disabled.length)!==(mode!=='local')||
  Object.entries(limits).some(([id,n])=>!order.includes(id)||!validLimit(n)))throw Error('routingInvalid');
 return {action:'routing',slug:row.slug,order:[...order],enabled:mode!=='local',localPosition,
  localLimit:mode==='remote'?0:localLimit,...(mode==='remote'?{savedLocalLimit:localLimit}:{}),
  solo:[...solo],policy,disabled:[...disabled],limits:{...limits}};
}

// A what-if batch uses the draft alone. Live data and queue writes never enter the simulation.
function simulateRules(plan,n){
 const [top,bottom]=ruleGroups(plan).map(ids=>ids.filter(id=>ruleOn(plan,id)));
 const spare=(plan.policy==='overflow'||!top.length)?bottom[0]:null;
 const slots=[...top,...(spare?[spare]:[])].flatMap(id=>Array(ruleLimit(plan,id)).fill(id));
 const active=Object.fromEntries(fullOrder(plan).map(id=>[id,0]));
 for(const id of slots.slice(0,n))active[id]++;
 const next=slots[n],busy=Math.min(n,slots.length);
 const reason=!slots.length?t('Enable at least one encoder.','Zapni alespoň jeden kodér.'):
  next&&next===spare?(top.length?t('The parallel group is full. The first standby encoder has room.','Horní skupina je plná. První dostupná záloha má volno.'):
   t('No parallel encoder is enabled.','V horní skupině není zapnutý žádný kodér.')):
  next?t('First free encoder in priority order.','Má nejvyšší prioritu z volných kodérů.'):
  spare?t('The selected standby encoder is full. The others wait.','Vybraný samostatný kodér má plno. Ostatní dole čekají.'):
  bottom.length?t('Standby encoders wait until every parallel encoder is unavailable.','Záloha čeká, až budou všechny horní kodéry nedostupné.'):
  t('All enabled encoders are full.','Zapnuté kodéry mají plno.');
 return {slots,active,next,busy,waiting:n-busy,reason};
}
function policyStatus(row,id,summary){
 const local=id==='@local',p=model.peers[id],s=summary?.peers?.[id];
 const limit=local?row.localLimit:p?.limit??1;
 const snapshots=Object.values(summary?.encoders||{}).map(v=>jobCount(v,id));
 const complete=!!summary?.encoders?.[row.slug]&&snapshots.every(n=>n!==null);
 const known=snapshots.reduce((a,b)=>a+(b||0),0);
 const online=s?.state==='connected'&&s.healthy!==false;
 const count=online&&Number.isInteger(s.jobs)?s.jobs:complete?known:null;
 const result=(text,ready=false,occupied=false)=>({text,ready,count,occupied});
 if(row.issue)return result(t('Check configuration','Zkontroluj konfiguraci'));
 if(!row.installed)return result(t('Not installed','Nenainstalováno'));
 if((local&&!limit)||(!local&&(!row.enabled||row.disabled?.includes(id))))return result(t('Disabled','Vypnuto'));
 if(!local){
  if(!row.order.includes(id))return result(t('Not assigned','Nepřiřazeno'));
  if(p?.drain)return result(t('Paused in HA','Pozastaveno v HA'));
  if(!online)return result(connectionLabel(s?.state||'stale'));
  if(s.localDrain)return result(t('Paused on PC','Pozastaveno na PC'));
  if(s.remoteDrain)return result(t('Resume pending','Čeká na obnovení'));
 }
 if(count==null)return result(t('No current reading','Bez aktuálních dat'));
 if(Math.max(count,s?.streams||0)>=limit)return result(t('At capacity','Plně vytíženo'),false,true);
 if(!local&&!s.ready)return result(t('Not accepting jobs','Nepřijímá úlohy'));
 return result(count?t('Encoding','Kóduje'):t('Ready','Připraveno'),true);
}
function nextEncoder(row,data){
 if(!row.installed||row.issue||!data)return '';
 const plan=rulePlan(row),[top,bottom]=ruleGroups(plan).map(ids=>ids.filter(id=>ruleOn(plan,id)));
 const state=id=>policyStatus(row,id,data),available=id=>state(id).ready||state(id).occupied;
 let first=top.find(id=>state(id).ready);
 if(!first&&(plan.policy==='overflow'||!top.some(available))){
  const spare=bottom.find(id=>state(id).count>0)||bottom.find(available);
  if(spare&&state(spare).ready)first=spare;
 }
 return first?t('Next compatible video under saved rules','Další kompatibilní video podle uložených pravidel')+' · '+encoderName(first):
  t('No encoder currently reports a free slot under the saved rules.','Podle uložených pravidel teď žádný kodér nehlásí volné místo.');
}
function deviceRules(device){
 const rows=device.local?[device.row]:device.plans;
 if(!rows.length)return jump('routing',t('Assign to video encoding','Přiřadit ke kódování videí'));
 return rows.map(row=>{
  const plan=rulePlan(row),id=device.local?'@local':device.id,group=Number(plan.solo.includes(id));
  const order=ruleGroups(plan)[group];
  const label=[rows.length>1?row.slug:'',groupName(group),t('Priority ','Pořadí ')+(order.indexOf(id)+1)+' / '+order.length,
   ruleOn(plan,id)?'':t('Disabled','Vypnuto')].filter(Boolean).join(' · ');
  return '<div class="device-rule"><span>'+safe(label)+'</span>'+jump('routing',t('Encoding rules','Pravidla kódování'),row.slug)+'</div>';
 }).join('');
}

function ruleColor(id){
 if(id==='@local')return 'rg-pi';
 return 'rg-c'+(Object.keys(model.peers).indexOf(id)%5);
}
function ruleButton(action,content,label,attrs='',cls='rg-icon'){
 return `<button type="button" class="${cls}" data-act="${action}" ${attrs} title="${safe(label)}" aria-label="${safe(label)}">${content}</button>`;
}
function ruleOption(value,label,current){
 return `<option value="${safe(value)}"${value===current?' selected':''}>${safe(label)}</option>`;
}
function ruleLine(plan,id,g,k,length){
 const title=encoderName(id),on=ruleOn(plan,id),attrs=`data-peer="${safe(id)}"`,limit=ruleLimit(plan,id);
 const subtitle=on?(id==='@local'?t('Local encoder','Místní kodér'):peerEncoder(model.peers[id])):t('Encoding disabled','Kódování vypnuto');
 const glyph=id==='@local'?'chip':/notebook|laptop|lenovo/i.test(title)?'rgLaptop':'offload';
 const name=`<span class="rg-machine">${icon(glyph)}</span><span>${safe(title)}<small>${safe(subtitle)} · ${t('Limit','Limit')} ${limit}</small></span>`;
 const dir=(up,disabled)=>ruleButton(up?'routeUp':'routeDown',icon('chevron'),
  (up?t('Move up','Posunout výš'):t('Move down','Posunout níž'))+' · '+title,attrs+(disabled?' disabled':''));
 const transfer=ruleButton('ruleMove',icon('rgTo'+(1-g))+`<span>${groupName(1-g)}</span>`,
  t('Move to ','Přesunout do skupiny ')+groupName(1-g)+' · '+title,attrs,'rg-transfer');
 return `<div role="listitem" class="rg-line ${ruleColor(id)}${on?'':' rg-off'}" data-rule-device="${safe(id)}">
  <span class="rg-grip" aria-hidden="true" title="${t('Drag to reorder','Přetáhnout zařízení')}">${icon('rgGrip')}</span>
  <span class="rg-rank">${k+1}</span>${ruleButton('ruleEdit',name,t('Configure ','Nastavit ')+title,attrs,'rg-name')}
  <div class="rg-reading"><span data-reading>—</span><span class="rg-cap"><span data-meter aria-hidden="true"></span><span data-used>—</span></span></div>
  ${ruleButton('ruleToggle','',t('Allow encoding','Povolit kódování')+' · '+title,attrs+` role="switch" aria-checked="${on}"`,'toggle')}
  <div class="rg-controls">${dir(true,k===0)}${dir(false,k===length-1)}${transfer}</div></div>`;
}
function ruleGroup(plan,ids,g){
 const desc=g?t('One available encoder at a time. When it fills up, the next video waits.',
  'Pracuje jen první dostupné zařízení. Když má plno, další video čeká.'):
  t('Encoders can work together. The first free device in this order takes the next video.',
    'Zařízení mohou kódovat současně. První volné v pořadí dostane další video.');
 const items=ids.map((id,k)=>ruleLine(plan,id,g,k,ids.length)).join('')||
  `<div class="rg-empty">${icon('rgGrip')}${t('Drag a device here','Přetáhni sem zařízení')}</div>`;
 const policy=g?`<label class="rg-policy">${t('When to use the lower group','Kdy zapojit spodní skupinu')}
  <select data-rule-field="policy">${ruleOption('overflow',t('When no parallel slot is free','Když nahoře není volné místo'),plan.policy)}
   ${ruleOption('outage',t('Only if all parallel encoders are unavailable','Jen když jsou všechny nahoře nedostupné'),plan.policy)}</select></label>`:'';
 return `<section class="rg-group" aria-label="${groupName(g)}" data-group="${g}">
  <div class="rg-head"><span class="rg-symbol">${icon(g?'rgSolo':'rgParallel')}</span>
  <div><h3>${groupName(g)}<span>${ids.length}</span></h3><p>${desc}</p></div></div>
  <div class="rg-entries" role="list">${items}</div>${policy}</section>`;
}
function ruleSimulation(slug,plan){
 const n=ruleBatch.get(slug)??5,sim=simulateRules(plan,n);
 const max=Math.max(32,sim.slots.length+1);
 const items=sim.slots.map((id,k)=>`<span class="rg-slot ${ruleColor(id)}${k<n?' rg-filled':''}" title="${safe((k+1)+' · '+encoderName(id))}">${k<n?icon('film'):k+1}</span>`).join('');
 const rows=ruleGroups(plan).flat().map(id=>`<div class="rg-legend ${ruleColor(id)}"><span><i></i>${safe(encoderName(id))}</span><b>${sim.active[id]}</b></div>`).join('');
 const steps=[1,5,7,10].map(i=>ruleButton('ruleBatch',i,t('Set batch size to ','Počet videí ')+i,`data-batch="${i}" aria-pressed="${i===n}"`,'rg-pick')).join('');
 const counter=(delta,disabled)=>ruleButton('ruleBatch',icon(delta>0?'rgPlus':'rgMinus'),
  delta>0?t('Add one video','Přidat jedno video'):t('Remove one video','Odebrat jedno video'),
  `data-delta="${delta}" data-batch="${n+delta}"${disabled?' disabled':''}`);
 return `<div class="rg-sim-title">${icon('rgPreview')}<h3>${t('Simulation','Simulace')}</h3></div>
  <div class="rg-batch"><span>${t('Videos in batch','Počet videí')}</span><div class="rg-counter">${counter(-1,!n)}<strong>${n}</strong>${counter(1,n>=max)}</div></div>
  <div class="rg-picks">${steps}</div>
  <div class="rg-allocation"><div class="rg-spread"><b>${t('Occupied slots','Obsazená místa')}</b><span>${sim.busy} / ${sim.slots.length}</span></div>
   <div class="rg-slots" aria-hidden="true">${items||`<p>${t('Encoding is disabled.','Kódování je vypnuté.')}</p>`}</div>
   ${rows}<div class="rg-legend rg-wait${sim.waiting?' rg-amber':''}"><span>${icon('clock')}${t('Queued','Čeká ve frontě')}</span><b>${sim.waiting}</b></div></div>
  <div class="rg-next" aria-live="polite"><small>${t('Next video','Další video')}</small><strong class="${sim.next?'':'rg-amber'}">${icon('rgArrow')}${sim.next?safe(encoderName(sim.next)):t('Stays queued','Zůstane ve frontě')}</strong><p>${sim.reason}</p></div>
  <p class="rg-caption">${t('Preview only. Assumes all enabled devices are online, idle and compatible. No videos are sent.',
   'Pouze simulace. Počítá se všemi zapnutými kodéry jako volnými a kompatibilními. Žádné video neodešle.')}</p>`;
}
function ruleEditor(row){
 const slug=row.slug,attr=idAttr(slug),draft=drafts.get(slug),plan=draft||rulePlan(row);
 const count=planCapacity(plan),actual=row.queueSync?.actual;
 const free=Object.keys(model.peers).filter(id=>!plan.order.includes(id));
 const add=free.length?`<div class="rule-unassigned"><small>${t('Unassigned computers','Nepřiřazené počítače')}</small>
   ${free.map(id=>btn('routeAdd',t('+ Add ','+ Přidat ')+hostLabel(id),'',attr+' data-peer="'+safe(id)+'"')).join('')}</div>`:
  !Object.keys(model.peers).length?jump('pairing',t('Pair computer','Spárovat počítač')):'';
 const invalid=!count;
 let html=`<div class="rg-title"><div><h3>${t('Load distribution','Rozdělení zátěže')}</h3>
  <p>${t('Drag encoders to set priority. Select a name to edit limits. The rows show live readings for the saved rules.',
   'Přetáhni kodéry podle priority. Kliknutím na název změníš limit. V řádcích vidíš aktuální stav podle uložených pravidel.')}</p></div>
  ${ruleButton('ruleHelp',icon('help'),t('How distribution works','Jak rozdělování funguje'))}</div>
  <div class="rg-layout"><div class="rg-lists">${ruleGroups(plan).map((ids,g)=>ruleGroup(plan,ids,g)).join('')}${add}
  <div class="rg-live" data-rule-live></div></div><aside class="rg-sim" aria-label="${t('Simulation','Simulace')}">${ruleSimulation(slug,plan)}</aside></div>
  <div class="rule-footer${draft?' editing':''}"><div><strong>${draft?t('Capacity after saving','Kapacita po uložení'):t('Configured capacity','Nastavená kapacita')} · ${count}</strong>
   <small>${t('Immich queue limit','Limit fronty Immichu')} · <span data-rule-actual>${safe(actual??'—')}</span></small></div>
   <div class="rule-actions">${draft?btn('resetRule',t('Discard','Zahodit'),'',attr):''}
   ${btn('routeSave',t('Save rules','Uložit pravidla'),'primary',attr+(invalid||(!draft&&row.installed)?' disabled':''))}</div></div>`;
 if(invalid)html+=`<p class="queue-notice" role="alert">${t('Enable at least one encoder before saving.','Před uložením zapni alespoň jeden kodér.')}</p>`;
 if(!row.queueWrites&&draft)html+='<p class="queue-notice" role="status">'+safe(warningText({desired:count,actual}))+'</p>';
 return html+'<small class="rule-help">'+t('The queue limit counts all enabled slots. Only one lower device can run at a time. Running conversions finish on their original device.',
  'Do limitu fronty se počítají všechna povolená místa. Dole smí současně pracovat jediný kodér. Rozběhnuté převody se dokončí na původním zařízení.')+'</small>';
}
function paintRuleReadings(root,row,data){
 root.querySelector('[data-rule-actual]').textContent=data?.limits?.[row.slug]??'—';
 root.querySelector('[data-rule-live]').textContent=nextEncoder(row,data);
 for(const line of root.querySelectorAll('[data-rule-device]')){
  const id=line.dataset.ruleDevice,reading=policyStatus(row,id,data);
  const el=line.querySelector('[data-reading]'),limit=id==='@local'?row.localLimit:model.peers[id]?.limit??1;
  el.textContent=reading.text;
  el.classList.toggle('ready',reading.ready);
  el.classList.toggle('full',reading.occupied);
  const used=line.querySelector('[data-used]'),meter=line.querySelector('[data-meter]');
  used.textContent=(reading.count??'—')+' / '+limit;
  used.title=t('Currently active / saved limit','Právě aktivní / uložený limit');
  const key=reading.count+'/'+limit;
  if(meter.dataset.value!==key){
   meter.dataset.value=key;
   meter.innerHTML=Array.from({length:limit},(_,n)=>n<reading.count?'<i class="used"></i>':'<i></i>').join('');
  }
 }
}
async function refreshRules(){
 const roots=Array.from(document.querySelectorAll('[data-rules]'));
 if(!roots.length)return;
 let data=null;
 try{
  const result=await fetch('api/summary',{cache:'no-store',signal:AbortSignal.timeout(6000)});
  if(result.ok)data=await result.json();
 }catch{} // Unknown availability must not appear as a free slot.
 for(const root of roots){
  if(!root.isConnected)continue;
  const row=model.encoders.find(r=>r.slug===root.dataset.rules);
  root._summary=data;
  showOnline(!!data);
  paintRuleReadings(root,row,data);
 }
}

function ruleDialog(root,row,plan,id){
 const dialog=document.createElement('dialog');
 dialog.className='rg-dialog';
 const title=id?encoderName(id):t('How distribution works','Jak rozdělování funguje');
 dialog.setAttribute('aria-label',title);
 const close=ruleButton('ruleClose',icon('rgClose'),t('Close','Zavřít'));
 let body=`<div class="rg-spread"><h2>${safe(title)}</h2>${close}</div>`;
 if(id){
  const g=Number(plan.solo.includes(id)),groups=ruleGroups(plan),local=id==='@local';
  const select=(key,label,options)=>`<label class="rg-field">${label}<select name="${key}">${options}</select></label>`;
  body+=`<p>${safe(local?t('Local encoder','Místní kodér'):peerEncoder(model.peers[id]))}</p>
   <label class="rg-field">${t('Allow encoding','Povolit kódování')}<input type="checkbox" name="on"${ruleOn(plan,id)?' checked':''}></label>
   ${select('limit',t('Concurrent video limit','Limit souběžných videí'),Array.from({length:8},(_,k)=>ruleOption(k+1,k+1,ruleLimit(plan,id))).join(''))}
   ${select('group',t('Group','Režim'),[0,1].map(n=>ruleOption(n,groupName(n),g)).join(''))}
   ${select('position',t('Priority in group','Priorita ve skupině'),'')}
   ${local?'':`<p>${t('The limit applies to this computer across installations. The switch applies only to this rule. Removing the computer here keeps it paired.',
    'Limit počítače platí pro všechny instalace. Přepínač se týká jen tohoto pravidla. Odebráním ze seznamu zachováš párování.')}</p>`}
   <div class="rg-foot">${local?'':btn('routeDrop',t('Remove from task','Odebrat z úlohy'),'danger',`data-peer="${safe(id)}"`)}
   ${btn('ruleApply',t('Done','Hotovo'),'primary',`data-peer="${safe(id)}"`)}</div>`;
 }else{
  body+=`<h3>1 · ${groupName(0)}</h3><p>${t('The first compatible encoder with a free slot takes the next video. Other parallel encoders can start when earlier ones are full or unavailable.',
   'Další video dostane první volný kompatibilní kodér. Další kodéry mohou začít pracovat, když předchozí nemají volno nebo nejsou dostupné.')}</p>
   <h3>2 · ${groupName(1)}</h3><p>${t('Only one device in this group can take videos at once, up to its own limit. When full, further videos wait. Another device can take over if it is unavailable.',
    'V této skupině pracuje vždy jen jeden kodér až do svého limitu. Při zaplnění další videa čekají. Jiný ho zastoupí při nedostupnosti.')}</p>
   <h3>${t('When does the second group start?','Kdy se zapojí spodní skupina?')}</h3>
   <p>${t('Choose whether full parallel encoders are enough or all must be unavailable. An empty upper list allows the lower group in both cases.',
    'Vyber, zda stačí zaplnění horní skupiny, nebo musí být všechny její kodéry nedostupné. Prázdný horní seznam dovolí použít spodní v obou případech.')}</p>
   <h3>${t('Try a batch','Zkus si rozdělit videa')}</h3><p>${t('Drag the six dots or use the arrows. Click a device name to edit its limit and priority. The preview recalculates immediately. Only Save rules changes routing.',
    'Táhni za šest teček nebo použij šipky. Kliknutím na název změníš limit a prioritu. Simulace se přepočítá hned. Směrování změní až tlačítko Uložit pravidla.')}</p>
   <div class="rg-foot">${btn('ruleClose',t('Got it','Rozumím'),'primary')}</div>`;
 }
 dialog.innerHTML=body;
 root.append(dialog);
 if(id){
  const group=dialog.querySelector('[name=group]'),position=dialog.querySelector('[name=position]');
  const positions=()=>{
   const ids=ruleGroups(plan)[Number(group.value)],count=ids.includes(id)?ids.length:ids.length+1;
   position.innerHTML=Array.from({length:count},(_,i)=>ruleOption(i,(i+1)+'.',ids.includes(id)?ids.indexOf(id):count-1)).join('');
  };
  positions();
  group.addEventListener('change',positions);
 }
 dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 dialog.showModal();
}
function repaintRule(root,row,plan,control){
 if(JSON.stringify(plan)===JSON.stringify(rulePlan(row)))drafts.delete(row.slug);
 else drafts.set(row.slug,plan);
 root.innerHTML=ruleEditor(row);
 if(root._summary!==undefined)paintRuleReadings(root,row,root._summary);
 const next=Array.from(root.querySelectorAll('button,select')).find(node=>
  ['act','peer','ruleField'].every(key=>node.dataset[key]===control.dataset[key])&&!node.disabled);
 const fallback=Array.from(root.querySelectorAll('[data-act=ruleEdit]')).find(el=>el.dataset.peer===control.dataset.peer);
 (next||fallback||root.querySelector('[data-act="routeSave"]:enabled')||root.querySelector('[data-act=ruleHelp]'))?.focus({preventScroll:true});
}
function editRule(control,action){
 const root=control.closest('[data-rules]'),slug=root.dataset.rules;
 const row=model.encoders.find(r=>r.slug===slug),id=control.dataset.peer;
 let plan=drafts.get(slug)||rulePlan(row);
 if(action==='ruleBatch'){
  const sim=root.querySelector('.rg-sim');
  ruleBatch.set(slug,Number(control.dataset.batch));
  sim.innerHTML=ruleSimulation(slug,plan);
  const target=Array.from(sim.querySelectorAll('button')).find(b=>control.dataset.delta?
   b.dataset.delta===control.dataset.delta:!b.dataset.delta&&b.dataset.batch===control.dataset.batch);
  (target?.disabled?sim.querySelector('[data-delta]:enabled'):target)?.focus({preventScroll:true});
  return;
 }
 if(action==='ruleEdit'||action==='ruleHelp'){ruleDialog(root,row,plan,id);return;}
 if(action==='ruleClose'){control.closest('dialog').close();return;}
 if(action==='ruleApply'){
  const dialog=control.closest('dialog'),input=name=>dialog.querySelector(`[name="${name}"]`);
  plan=changeRuleDevice(plan,id,input('on').checked,Number(input('limit').value));
  plan=placeEncoder(plan,id,Number(input('group').value),Number(input('position').value));
  dialog.close();
 }
 if(action==='select')plan={...plan,policy:control.value};
 if(action==='ruleToggle')plan=changeRuleDevice(plan,id,!ruleOn(plan,id));
 if(action==='routeUp'||action==='routeDown')plan=moveEncoder(plan,id,action==='routeUp'?-1:1);
 if(action==='ruleMove')plan=placeEncoder(plan,id,plan.solo.includes(id)?0:1,Infinity);
 if(action==='routeDrop'){
  control.closest('dialog')?.close();
  plan=setRuleGroups(plan,ruleGroups(plan).map(ids=>ids.filter(key=>key!==id)));
  plan.limits={...plan.limits};
  delete plan.limits[id];
 }
 if(action==='routeAdd'&&!plan.order.includes(id))plan=placeEncoder(plan,id,0,Infinity);
 if(action==='resetRule')plan=rulePlan(row);
 repaintRule(root,row,plan,control);
}

// Pointer capture works with a mouse, pen or touch. A drop cannot cross Immich installations.
document.addEventListener('pointerdown',event=>{
 const handle=event.target.closest('.rg-grip');
 if(!handle||pending||!event.isPrimary||event.button!==0||document.querySelector('.rg-ghost'))return;
 event.preventDefault();
 const line=handle.closest('[data-rule-device]'),id=line.dataset.ruleDevice,root=handle.closest('[data-rules]');
 const row=model.encoders.find(r=>r.slug===root.dataset.rules),plan=drafts.get(row.slug)||rulePlan(row);
 const groups=Array.from(root.querySelectorAll('[data-group]')),rect=line.getBoundingClientRect();
 const ghost=document.createElement('div'),marker=document.createElement('div');
 ghost.className='rg-ghost';ghost.setAttribute('aria-hidden','true');ghost.textContent=encoderName(id);
 marker.className='rg-marker';marker.hidden=true;
 handle.setPointerCapture(event.pointerId);
 document.body.append(ghost,marker);
 line.classList.add('rg-source');
 let frame,target=null,x=event.clientX,y=event.clientY;
 function locate(){
  ghost.style.left=Math.max(4,Math.min(innerWidth-ghost.offsetWidth-4,x-(event.clientX-rect.left)))+'px';
  ghost.style.top=(y-ghost.offsetHeight/2)+'px';
  const group=groups.find(el=>{
   const r=el.getBoundingClientRect();
   return x>=r.left-10&&x<=r.right+10&&y>=r.top-8&&y<=r.bottom+8;
  });
  groups.forEach(el=>el.classList.toggle('rg-target',el===group));
  target=null;marker.hidden=!group;
  if(!group)return;
  const nodes=Array.from(group.querySelectorAll('[data-rule-device]')).filter(el=>el!==line);
  let index=nodes.findIndex(el=>{const b=el.getBoundingClientRect();return b.top+b.height/2>y;});
  if(index<0)index=nodes.length;
  const r=group.querySelector('.rg-entries').getBoundingClientRect();
  const top=nodes[index]?.getBoundingClientRect().top??nodes.at(-1)?.getBoundingClientRect().bottom??r.top+r.height/2;
  target=[Number(group.dataset.group),index];
  Object.assign(marker.style,{top:(top-2)+'px',left:(r.left+8)+'px',width:(r.width-16)+'px'});
 }
 function scroll(){
  if(!line.isConnected){finish();return;}
  const edge=(document.querySelector('.mast')?.offsetHeight||0)+48;
  const amount=y<edge?-Math.ceil((edge-y)/4):y>innerHeight-60?Math.ceil((y-innerHeight+60)/4):0;
  if(amount){window.scrollBy(0,Math.max(-18,Math.min(18,amount)));locate();}
  frame=requestAnimationFrame(scroll);
 }
 const listeners=new AbortController(),options={signal:listeners.signal};
 function finish(commit=false){
  listeners.abort();cancelAnimationFrame(frame);
  if(handle.hasPointerCapture(event.pointerId))handle.releasePointerCapture(event.pointerId);
  ghost.remove();marker.remove();line.classList.remove('rg-source');
  groups.forEach(el=>el.classList.remove('rg-target'));
  if(commit&&target&&line.isConnected&&!pending)repaintRule(root,row,placeEncoder(plan,id,...target),line.querySelector('.rg-name'));
 }
 const update=e=>{if(e.pointerId===event.pointerId){x=e.clientX;y=e.clientY;locate();}};
 handle.addEventListener('pointermove',update,options);
 handle.addEventListener('pointerup',e=>{if(e.pointerId===event.pointerId){update(e);finish(true);}},options);
 handle.addEventListener('lostpointercapture',()=>finish(),options);
 handle.addEventListener('pointercancel',()=>finish(),options);
 document.addEventListener('keydown',e=>{if(e.key==='Escape')finish();},options);
 window.addEventListener('blur',()=>finish(),options);
 locate();frame=requestAnimationFrame(scroll);
});
