'use strict';

// The saved plan remembers the local limit while paused. Keep a session
// fallback for older responses without savedLocalLimit.
const previousLocalLimits=new Map();
function rememberLocalLimit(slug,limit){
 if(Number.isInteger(limit)&&limit>=1&&limit<=8)previousLocalLimits.set(slug,limit);
}
function selectedDevice(target){
 if(typeof target!=='string')return null;
 if(target.startsWith('local-')){
  const id=target.slice(6),row=model.encoders.find(r=>r.slug===id);
  if(!row?.installed)return null;
  return {id,local:true,row,limit:row.localLimit,name:'Home Assistant'};
 }
 if(!target.startsWith('peer-'))return null;
 const id=target.slice(5);
 if(!Object.hasOwn(model.peers,id))return null;
 const peer=model.peers[id],plans=model.encoders.filter(r=>r.order.includes(id));
 return {id,local:false,peer,plans,limit:peer.limit??1,name:peer.name};
}

function peerAssignments(device){
 return device.plans.filter(row=>row.enabled&&!row.disabled?.includes(device.id));
}
function acceptsJobs(device){
 if(device.local)return !device.row.issue&&device.limit>0;
 return !device.peer.drain&&peerAssignments(device).some(row=>row.installed&&!row.issue);
}
function devicePolicy(device){
 const {local,row,peer,plans,limit}=device;
 if(local){
  if(row.issue)return t('Check configuration','Zkontroluj konfiguraci');
  return limit>0?t('Enabled','Povoleno'):t('Paused','Pozastaveno');
 }
 if(peer.drain)return t('Paused','Pozastaveno');
 if(!plans.length)return t('Not assigned','Nepřiřazeno');
 if(!plans.some(r=>r.enabled))return t('Offloading disabled','Offloading vypnutý');
 if(!peerAssignments(device).length)return t('Disabled in encoding rules','Vypnuto v pravidlech kódování');
 if(!acceptsJobs(device))return t('Check configuration','Zkontroluj konfiguraci');
 return t('Enabled','Povoleno');
}

function deviceReading(device,s,snapshot){
 const {local,peer,limit}=device;
 const reported=snapshot.stale?null:snapshot.activity?.videos.length;
 const link=local?null:peerDisplay(s,peer);
 const direct=link?.online&&Number.isInteger(s.jobs);
 const count=direct?s.jobs:(local||reported>0?reported:null);
 const assigned=acceptsJobs(device);
 const full=(count!=null&&count>=limit)||(!local&&link.online&&s.streams>=limit);
 const available=assigned&&!full&&(local?count!=null:link.available);
 let state;
 if(local){
  state=count==null?t('Waiting for data','Čekám na údaje'):
   !assigned?(count?t('Finishing jobs','Dokončuje převody'):t('Idle','V klidu')):
   full?t('At capacity','Plně vytížen'):count?t('Encoding','Kóduje'):t('Idle','V klidu');
 }else if(!link.online)state=link.state;
 else if(!assigned)state=count?t('Finishing jobs','Dokončuje převody'):devicePolicy(device);
 else if(s.localDrain)state=t('Paused on computer','Pozastaveno na počítači');
 else if(s.remoteDrain)state=peer.drain?link.ready:t('Waiting for resume','Čekám na obnovení');
 else if(full)state=t('At capacity','Plně vytížen');
 else state=link.ready;
 return {state,link,count,available,direct};
}

function deviceControls(device){
 const {id,local,row,peer,limit}=device;
 const attrs=idAttr(id);
 let toggle='',note='';
 if(local){
  rememberLocalLimit(id,limit);
  const restore=row.savedLocalLimit??previousLocalLimits.get(id)??1;
  if(row.enabled&&!row.issue){
   toggle=btn('setLocalAdmission',limit?t('Pause new jobs','Pozastavit nové úlohy'):
    t('Resume with limit ','Obnovit s limitem ')+restore,'secondary',attrs+' data-limit="'+(limit?0:restore)+'"');
   note=t('Pausing sets the local limit to zero. Active videos can finish.',
    'Pozastavení nastaví místní limit na nulu. Rozběhnuté převody doběhnou.');
  }else if(!row.enabled)note=t('Local-only mode requires at least one slot.','Bez vzdálených kodérů nelze nastavit nulu.');
 }else{
  toggle=btn('setDrain',peer.drain?t('Resume new jobs','Obnovit příjem úloh'):t('Pause new jobs','Pozastavit nové úlohy'),'secondary',attrs);
  note=t('Active videos can finish after you pause.','Po pozastavení rozběhnuté převody doběhnou.');
 }
 const limitHint=local?t('The local limit counts towards total capacity.','Místní limit se započítává do celkové kapacity.'):
  t('This limit is shared across installations that enable this computer.','Limit je společný pro všechny instalace, které mají tento počítač povolený.');
 const min=local&&row.enabled?0:1;
 return '<div class="device-policy"><div><span>'+safe(local?t('Local encoding','Místní kódování'):t('Jobs from Home Assistant','Úlohy z Home Assistantu'))+'</span>'+
  '<strong>'+safe(devicePolicy(device))+'</strong></div><div><span>'+safe(t('Encoder status','Stav kodéru'))+'</span>'+
  '<strong data-machine-status>'+safe(connectionLabel('checking'))+'</strong></div>'+toggle+'</div>'+
  '<div class="device-limits"><div><label for="encoder-max">'+safe(t('Maximum simultaneous videos','Maximum současných videí'))+'</label>'+
  '<div class="device-editor"><input id="encoder-max" type="number" step="1" min="'+min+'" max="8" value="'+limit+'" class="'+(local?'local-limit':'peer-limit')+'"'+(row?.issue?' disabled':'')+'>'+
  btn(local?'saveLocal':'savePeerLimit',t('Save limit','Uložit limit'),'primary',attrs+(row?.issue?' disabled':''))+'</div></div>'+
  '<div><span>'+safe(t('Encoding now','Aktivní převody'))+'</span><div class="device-count"><b data-count>—</b> / '+limit+'</div></div></div>'+
  '<p class="device-note">'+safe([note,limitHint].filter(Boolean).join(' '))+'</p>';
}

function deviceTools(device){
 const {id,peer,plans}=device,attrs=idAttr(id);
 return '<details class="device-tools"><summary>'+safe(t('Connection and pairing','Spojení a párování'))+'</summary>'+
  stats([[t('Address','Adresa'),peer.address],[t('Encoder','Kodér'),peerEncoder(peer)],
   [t('Assigned to','Přiřazeno k'),plans.map(r=>r.slug).join(', ')||'—']])+
  '<div class="actions">'+btn('probePeer',t('Test connection','Ověřit spojení'),'secondary',attrs)+
  btn('samplePeer',t('Test video','Otestovat video'),'secondary',attrs)+
  btn('editPeer',t('Edit pairing','Upravit párování'),'secondary',attrs)+
  btn('forgetPeer',t('Unpair','Zrušit párování'),'danger',attrs)+'</div></details>';
}

function deviceDetail(target){
 const device=selectedDevice(target);
 if(!device)return '<p class="muted">'+safe(t('This encoder is no longer configured.','Tento kodér již není nastaven.'))+'</p>';
 const {local,id,peer,name}=device;
 return '<article id="device-detail" data-target="'+safe(target)+'">'+
  '<div class="device-title">'+icon(local?'chip':'offload')+'<div><h2>'+safe(name)+'</h2><small>'+
  safe(local?t('Local encoder','Místní kodér')+' · '+id:peer.address+' · '+peerEncoder(peer))+'</small></div></div>'+
  '<section class="device-controls">'+deviceControls(device)+deviceRules(device)+'</section>'+
  '<section class="device-metrics"><div data-rates></div><div class="video-activity" data-averages></div></section>'+
  '<div class="video-activity" data-tasks><p>'+safe(t('Reading progress…','Načítám průběh…'))+'</p></div>'+
  '<div class="video-activity" data-history></div>'+(local?'':deviceTools(device))+'</article>';
}

function deviceStatistics(device,reading,snapshot){
 const {link}=reading;
 const rows=device.local?[
  [t('Configured capacity','Nastavená kapacita'),device.row.totalLimit],
  [t('Immich queue limit','Limit fronty Immichu'),device.row.queueSync?.actual??'—']
 ]:[[t('To computer','Odesílání do PC'),link.send],[t('From computer','Příjem z PC'),link.receive]];
 let note=link?.diagnostics||'';
 if(snapshot.stale)note=t('Waiting for updated statistics','Čekám na aktuální statistiky');
 else if(!device.local&&!reading.direct&&reading.count&&!note)note=t('Progress from Immich','Průběh z Immichu');
 return stats(rows)+(note?'<small>'+safe(note)+'</small>':'');
}

function paintDevice(root,device,payload){
 const s=device.local?{}:(payload?.[device.id]??{state:'stale'});
 const data=device.local?payload:s.activity;
 // The local endpoint already filters the database by encoder. Never display
 // another peer's video or file history if the endpoint includes a mixed row.
 const scoped=device.local&&Array.isArray(data?.videos)?
  {...data,videos:data.videos.filter(v=>v.peer==='@local'),
   history:(data.history||[]).filter(v=>v.peer==='@local')}:data;
 const snapshot=progressSnapshot(root,scoped,!payload||s.activityStale);
 const {activity,stale,age}=snapshot;
 const reading=deviceReading(device,s,snapshot);
 root.dataset.available=reading.available?'yes':'no';
 root.querySelector('[data-machine-status]').textContent=reading.state;
 root.querySelector('[data-count]').textContent=reading.count??'—';
 updateActivity(root.querySelector('[data-rates]'),deviceStatistics(device,reading,snapshot));
 updateActivity(root.querySelector('[data-averages]'),activity?processingAverages(activity):'');
 updateActivity(root.querySelector('[data-tasks]'),videoRows(activity,device.local||reading.link.online,stale,age));
 updateActivity(root.querySelector('[data-history]'),activity?conversionHistory(activity.history||[]):'');
}

async function refreshDevice(){
 const root=document.querySelector('#device-detail');
 if(!root)return;
 const selected=root.dataset.target,device=selectedDevice(selected);
 if(!device)return;
 const request=Symbol();
 root._deviceRequest=request;
 let payload=null;
 try{
  const url=device.local?'api/local?slug='+encodeURIComponent(device.id):'api/live';
  const response=await fetch(url,{cache:'no-store',signal:AbortSignal.timeout(6000)});
  if(response.ok)payload=await response.json();
 }catch{} // Keep the previous display read-only for a bounded telemetry gap.
 if(root!==document.querySelector('#device-detail')||root._deviceRequest!==request||root.dataset.target!==selected)return;
 showOnline(!!payload);
 paintDevice(root,device,payload);
}
