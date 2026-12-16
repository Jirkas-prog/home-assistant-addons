'use strict';

// localPosition is one-based. Zero means "always last", even when another PC joins.
function rulePlan(row){
 const mode=!row.enabled?'local':row.localLimit===0?'remote':'both';
 return {mode,order:[...row.order],localPosition:row.localPosition||0,
  localLimit:row.localLimit||previousLocalLimits.get(row.slug)||1};
}
function fullOrder(plan){
 const ids=[...plan.order];
 ids.splice(plan.localPosition?plan.localPosition-1:ids.length,0,'@local');
 return ids;
}
function planSequence(plan){
 return plan.mode==='local'?['@local']:plan.mode==='remote'?[...plan.order]:fullOrder(plan);
}
function planCapacity(plan){
 return planSequence(plan).reduce((sum,id)=>sum+(id==='@local'?plan.localLimit:model.peers[id]?.limit??1),0);
}
function routingRequest(row,plan){
 if(!['both','remote','local'].includes(plan.mode)||(!plan.order.length&&plan.mode!=='local')||
  !Number.isInteger(plan.localLimit)||plan.localLimit<1||plan.localLimit>8||
  !Number.isInteger(plan.localPosition)||plan.localPosition<0||plan.localPosition>plan.order.length||
  new Set(plan.order).size!==plan.order.length||plan.order.some(id=>!Object.hasOwn(model.peers,id)))throw Error('routingInvalid');
 return {action:'routing',slug:row.slug,order:[...plan.order],enabled:plan.mode!=='local',
  localPosition:plan.localPosition,localLimit:plan.mode==='remote'?0:plan.localLimit};
}
function setOrder(plan,ids){
 const i=ids.indexOf('@local');
 return {...plan,order:ids.filter(id=>id!=='@local'),localPosition:i===ids.length-1?0:i+1};
}
function moveEncoder(plan,id,delta){
 const ids=planSequence(plan),idx=ids.indexOf(id),to=idx+delta;
 if(idx<0||to<0||to>=ids.length||Math.abs(delta)!==1)return plan;
 [ids[idx],ids[to]]=[ids[to],ids[idx]];
 return plan.mode==='remote'?{...plan,order:ids}:setOrder(plan,ids);
}
function policyStatus(row,id,summary){
 const local=id==='@local',p=model.peers[id],s=summary?.peers?.[id];
 const limit=local?row.localLimit:p?.limit??1;
 const snapshots=Object.values(summary?.encoders||{}).map(v=>jobCount(v,id));
 const complete=!!summary?.encoders?.[row.slug]&&snapshots.every(n=>n!==null);
 const known=snapshots.reduce((a,b)=>a+(b||0),0);
 const online=s?.state==='connected'&&s.healthy!==false;
 const count=online&&Number.isInteger(s.jobs)?s.jobs:complete?known:null;
 const result=(text,ready=false)=>({text,ready,count});
 if(row.issue)return result(t('Check configuration','Zkontroluj konfiguraci'));
 if(!row.installed)return result(t('Not installed','Nenainstalováno'));
 if(local&&!limit)return result(t('Local encoding disabled','Místní kódování vypnuto'));
 if(!local){
  if(!row.order.includes(id))return result(t('Not assigned','Nepřiřazeno'));
  if(!row.enabled)return result(t('Local only','Pouze Raspberry Pi'));
  if(p?.drain)return result(t('Paused in Home Assistant','Pozastaveno v Home Assistantu'));
  if(!online)return result(connectionLabel(s?.state||'stale'));
  if(s.localDrain)return result(t('Paused on computer','Pozastaveno na počítači'));
  if(s.remoteDrain)return result(t('Resume pending','Čeká na obnovení'));
 }
 if(count==null)return result(t('No current reading','Bez aktuálních dat'));
 if(Math.max(count,s?.streams||0)>=limit)return result(t('At capacity','Plně vytíženo'));
 if(!local&&!s.ready)return result(t('PC not accepting jobs','PC nepřijímá úlohy'));
 return result(t('Ready','Připraveno'),true);
}
function modeName(mode){
 return ({local:t('Raspberry Pi only','Pouze Raspberry Pi'),remote:t('Computers only','Pouze počítače'),
  both:t('Computers and Raspberry Pi','Počítače i Raspberry Pi')})[mode];
}
function encoderName(id){return id==='@local'?'Raspberry Pi':hostLabel(id);}
function localRule(plan){
 if(plan.mode==='local')return t('Only Raspberry Pi receives new videos. Computers keep their saved order.',
  'Nová videa dostává jen Raspberry Pi. Pořadí počítačů zůstane uložené.');
 if(plan.mode==='remote')return t('Raspberry Pi will not encode videos. Jobs can wait when PCs are unavailable and fail if no PC supports the format.',
  'Raspberry Pi nebude kódovat videa. Při nedostupnosti počítačů mohou úlohy čekat. Nepodporovaný formát může skončit chybou.');
 if(plan.localPosition===1)return t('Raspberry Pi gets the next video if it has a free slot. Computers can take other videos at the same time.',
  'Má-li Raspberry Pi volné místo, dostane nové video jako první. Počítače mezitím mohou převádět další videa.');
 const first=plan.order.slice(0,plan.localPosition?plan.localPosition-1:undefined).map(encoderName).join(' → ');
 return t('Raspberry Pi gets a video when none of the preceding computers can take it. It follows ',
  'Raspberry Pi dostane video, když ho žádný z předchozích počítačů nepřevezme. V pořadí před ním je ')+first+'.';
}
function deviceRules(device){
 const rows=device.local?[device.row]:device.plans;
 if(!rows.length)return jump('routing',t('Assign to video encoding','Přiřadit ke kódování videí'));
 return rows.map(row=>{
  const plan=rulePlan(row),order=planSequence(plan),index=order.indexOf(device.local?'@local':device.id);
  const title=rows.length>1?row.slug+' · ':'';
  const label=device.local?localRule(plan):index<0?modeName(plan.mode):
   t('Priority ','Pořadí ')+(index+1)+' / '+order.length+' · '+order.map(encoderName).join(' → ');
  return '<div class="device-rule"><span>'+safe(title+label)+'</span>'+jump('routing',t('Encoding rules','Pravidla kódování'),row.slug)+'</div>';
 }).join('');
}
function ruleEditor(row){
 const slug=row.slug,attr=idAttr(slug),draft=drafts.get(slug),plan=draft||rulePlan(row);
 const candidates=planSequence(plan),local=plan.mode!=='remote',pcs=plan.mode!=='local';
 const count=planCapacity(plan),invalid=pcs&&!plan.order.length;
 const option=(value,label,current)=>'<option value="'+value+'"'+(value===current?' selected':'')+'>'+safe(label)+'</option>';
 const priorities=plan.order.map((id,i)=>option(i+1,i===0?t('First, before all PCs','Jako první, před počítači'):
  (i+1)+t('. after ','. po ')+hostLabel(plan.order[i-1]),plan.localPosition)).join('')+
  option(0,t('Last, as fallback','Jako poslední, záloha'),plan.localPosition);
 const active=plan.mode==='both'&&plan.order.length>0;
 let html='<div class="rule-modes" role="group" aria-label="'+safe(t('Who can encode','Kdo může kódovat'))+'">'+
  ['both','remote','local'].map(mode=>btn('ruleMode',modeName(mode),'',attr+' data-mode="'+mode+'" aria-pressed="'+(mode===plan.mode)+'"')).join('')+'</div>';
 html+='<div class="pi-panel"><div class="pi-title">'+icon('chip')+'<strong>Raspberry Pi</strong>'+
  '<span class="pi-flag'+(local?' on':'')+'">'+safe(local?t('Allowed','Povoleno'):t('Disabled','Vypnuto'))+'</span></div>'+
  '<div class="pi-fields">'+field(t('When to use Raspberry Pi','Kdy zapojit Raspberry Pi'),
   '<select data-rule-field="localPosition"'+(active?'':' disabled')+'>'+(active?priorities:option(0,local?t('All videos','Všechna videa'):t('Never','Nikdy'),0))+'</select>')+
  field(t('Max. videos on Pi','Max. videí na RPi'),'<select data-rule-field="localLimit"'+(local?'':' disabled')+'>'+
    (local?Array.from({length:8},(_,i)=>option(i+1,i+1,plan.localLimit)).join(''):option(0,0,0))+'</select>')+'</div>'+
  '<p class="rule-explanation">'+safe(invalid?t('Add at least one computer below or choose Raspberry Pi only.',
    'Přidej dole alespoň jeden počítač nebo vyber možnost Pouze Raspberry Pi.'):localRule(plan))+'</p>'+
  '<div class="pi-live" data-rule-live></div></div>';
 html+='<div class="rule-order-title"><h3>'+safe(t('Order for new videos','Pořadí pro nová videa'))+'</h3>'+
  '<span>'+safe(draft?t('Unsaved changes','Neuložené změny'):t('Saved rules','Uložená pravidla'))+'</span></div>';
 const excluded=fullOrder(plan).filter(id=>!candidates.includes(id));
 for(const id of [...candidates,...excluded]){
  const i=candidates.indexOf(id),isPi=id==='@local',p=model.peers[id];
  const title=encoderName(id),args=attr+' data-peer="'+safe(id)+'"';
  const updown=(dir,caption,disabled)=>'<button type="button" class="rule-arrow '+dir+'" data-act="'+dir+'" '+args+
   ' aria-label="'+safe(caption+' · '+title)+'" title="'+safe(caption)+'"'+(disabled?' disabled':'')+'>'+icon('chevron')+'</button>';
  const position=i<0?'–':String(i+1);
  const scope=i<0?t('Excluded','Mimo pořadí'):isPi?t('Local encoder','Místní kodér'):p.drain?t('Paused in HA','Pozastaveno v HA'):t('Assigned','Přiřazeno');
  const limit=i<0?0:isPi?plan.localLimit:p.limit??1;
  const target=isPi?'local-'+slug:'peer-'+id;
  html+='<div class="rule-line'+(i<0?' excluded':'')+'" data-rule-device="'+safe(id)+'">'+
   '<span class="rule-rank">'+position+'</span><div class="rule-name">'+(isPi&&!row.installed?'<strong>Raspberry Pi</strong>':
    jump('device',title,target,'rule-link'))+'<small>'+safe(scope)+' · '+safe(t('Limit ','Limit '))+limit+'</small></div>'+
   '<div class="rule-reading"><small>'+safe(t('Live status','Aktuální stav'))+'</small><span data-reading>—</span></div>'+
   '<div class="rule-buttons">'+(i>=0&&candidates.length>1?updown('routeUp',t('Move up','Posunout nahoru'),i===0)+
    updown('routeDown',t('Move down','Posunout dolů'),i===candidates.length-1):'')+
   (!isPi?btn('routeDrop',t('Remove','Odebrat'),'rule-drop',args+' aria-label="'+safe(t('Remove from task','Odebrat z úlohy')+' · '+title)+'"'):'')+
   '</div></div>';
 }
 const free=Object.keys(model.peers).filter(id=>!plan.order.includes(id));
 if(free.length)html+='<div class="rule-unassigned"><small>'+safe(t('Not assigned','Nepřiřazené počítače'))+'</small>'+
  free.map(id=>btn('routeAdd',t('+ Add ','+ Přidat ')+hostLabel(id),'',attr+' data-peer="'+safe(id)+'"')).join('')+'</div>';
 if(!Object.keys(model.peers).length)html+=jump('pairing',t('Pair computer','Spárovat počítač'));
 html+='<p class="rule-help">'+safe(t('The first available compatible encoder receives each new video. Select a computer to change its limit or pause it. Removing it here keeps it paired.',
  'Každé nové video dostane první volný kodér, který podporuje jeho formát. Kliknutím na název počítače upravíš limit nebo příjem pozastavíš. Odebrání z pořadí zachová párování.'))+'</p>';
 const actual=row.queueSync?.actual;
 html+='<div class="rule-footer'+(draft?' editing':'')+'"><div><strong>'+safe(draft?t('Capacity after saving','Kapacita po uložení'):t('Configured capacity','Nastavená kapacita'))+' · '+count+
  '</strong><small>'+safe(t('Immich queue limit','Limit fronty Immichu'))+' · <span data-rule-actual>'+safe(actual??'—')+'</span></small></div>'+
  '<div class="rule-actions">'+(draft?btn('resetRule',t('Discard','Zahodit'),'',attr):'')+
   btn('routeSave',t('Save rules','Uložit pravidla'),'primary',attr+(invalid||(!draft&&row.installed)?' disabled':''))+'</div></div>';
 if(!row.queueWrites&&draft)html+='<p class="queue-notice" role="status">'+safe(warningText({desired:count,actual}))+'</p>';
 return html+'<small class="rule-help">'+safe(t('Changes apply to new videos. Active conversions finish where they started. Thumbnails always run locally.',
  'Změny platí pro nová videa. Rozběhnuté převody se dokončí na původním zařízení. Miniatury se vytvářejí vždy místně.'))+'</small>';
}
function nextEncoder(row,data){
 if(!row.installed||row.issue||!data)return '';
 const order=planSequence(rulePlan(row));
 const first=order.find(id=>policyStatus(row,id,data).ready);
 return first?t('First ready for a compatible video under saved rules','První připravený pro kompatibilní video podle uložených pravidel')+' · '+encoderName(first):
  t('No encoder currently reports a free slot under the saved rules.','Podle uložených pravidel teď žádný kodér nehlásí volné místo.');
}
function paintRuleReadings(root,row,data){
 const actual=root.querySelector('[data-rule-actual]');
 actual.textContent=data?.limits?.[row.slug]??'—';
 root.querySelector('[data-rule-live]').textContent=nextEncoder(row,data);
 for(const line of root.querySelectorAll('[data-rule-device]')){
  const id=line.dataset.ruleDevice,reading=policyStatus(row,id,data);
  const el=line.querySelector('[data-reading]');
  el.textContent=reading.text+(reading.count==null?'':' · '+t('Active ','Aktivní ')+reading.count+' / '+
   (id==='@local'?row.localLimit:model.peers[id]?.limit??1));
  el.classList.toggle('ready',reading.ready);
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
function editRule(control,action){
 const root=control.closest('[data-rules]'),slug=root.dataset.rules;
 const row=model.encoders.find(r=>r.slug===slug),id=control.dataset.peer;
 let plan=drafts.get(slug)||rulePlan(row);
 if(action==='ruleMode')plan={...plan,mode:control.dataset.mode};
 if(action==='select')plan={...plan,[control.dataset.ruleField]:Number(control.value)};
 if(action==='routeUp'||action==='routeDown')plan=moveEncoder(plan,id,action==='routeUp'?-1:1);
 if(action==='routeDrop')plan=setOrder(plan,fullOrder(plan).filter(key=>key!==id));
 if(action==='routeAdd'&&!plan.order.includes(id))plan={...plan,order:[...plan.order,id]};
 if(action==='resetRule'||JSON.stringify(plan)===JSON.stringify(rulePlan(row)))drafts.delete(slug);
 else drafts.set(slug,plan);
 root.innerHTML=ruleEditor(row);
 if(root._summary!==undefined)paintRuleReadings(root,row,root._summary);
 const next=Array.from(root.querySelectorAll('button,select')).find(node=>
  ['act','mode','peer','ruleField'].every(key=>node.dataset[key]===control.dataset[key])&&!node.disabled);
 (next||root.querySelector('[data-act="routeSave"]:enabled')||root.querySelector('[aria-pressed=true]'))?.focus({preventScroll:true});
}
