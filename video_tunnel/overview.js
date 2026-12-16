'use strict';
function overview(offloading=false){
 const title=offloading?'Offloading':names().overview;
 const lead=offloading?t('Video encoding across all devices.','Kódování videí na všech zařízeních.'):
  t('Devices, watchdogs and custom scripts.','Zařízení, hlídače a vlastní skripty.');
 const header=head(title,lead,offloading?jump('routing',t('Who can encode?','Kdo může kódovat?'),'','primary'):
  jump('pairing',t('Manage devices','Správa zařízení'),'','primary'));
 const cards=fleetCards();
 if(!offloading)return header+cards+'<div id="automations">'+automationSummary(null)+'</div>';
 const machines=model.encoders.filter(row=>row.installed);
 if(!machines.length)return header+cards+jump('routing',t('Connect Immich','Připojit Immich'));
 let out='<div class="subheading"><h3>'+safe(t('Video progress','Průběh převodů'))+'</h3>'+
  jump('history',t('Conversion history','Historie převodů'))+'</div>';
 for(const row of machines){
  if(machines.length>1)out+='<h4>'+safe(row.slug)+'</h4>';
  out+='<section data-jobs="'+safe(row.slug)+'"><p class="muted">'+safe(t('Reading progress…','Načítám průběh…'))+'</p></section>';
 }
 return header+cards+out;
}
function fleetCards(){
 const devices=Object.entries(model.peers),machines=model.encoders.filter(r=>r.installed);
 function tile(label,glyph,target,network,attr){
  return '<article class="device" '+attr+'><button type="button" data-section="device" data-target="'+safe(target)+'">'+icon(glyph)+
   '<span><strong>'+safe(label)+'</strong><small>'+safe(network)+'</small></span>'+icon('chevron')+'</button>'+
   '<div class="readings"><small>'+safe(t('Checking…','Ověřuji…'))+'</small></div></article>';
 }
 let out='<div id="fleet" class="devices">';
 for(const row of machines){
  out+=tile('Home Assistant','chip','local-'+row.slug,machines.length===1?t('Local encoder','Místní kodér'):row.slug,'data-machine="'+safe(row.slug)+'"');
 }
 for(const [id,p] of devices){
  const ip=p.address.split('.'),vpn=ip[0]==='100'&&+ip[1]>=64&&+ip[1]<=127;
  out+=tile(p.name,'offload','peer-'+id,vpn?'Tailscale':t('Remote encoder','Vzdálený kodér'),'data-host="'+safe(id)+'"');
 }
 if(!devices.length&&!machines.length)out+='<div class="empty">'+safe(t('No encoders connected.','Zatím není připojený žádný kodér.'))+'</div>';
 return out+'</div>';
}
function occupiedSlots(current,max,label,ok){
 const capacity=Array.from({length:max},(_,i)=>'<i'+(i<current?' class="used"':'')+'></i>').join('');
 return '<div class="occupancy"><span class="status'+(ok?' good':'')+'">'+safe(label)+'</span><b>'+safe(current??'—')+' / '+safe(max)+'</b></div>'+
  '<div class="capacity" aria-hidden="true">'+capacity+'</div>';
}
function jobRows(snapshot){
 const {activity,stale,age}=snapshot;
 let html=stale?'<p class="activity-stale">'+safe(t('Waiting for an update','Čekám na aktualizaci')+(age==null?'':' · '+age+' s'))+'</p>':'';
 if(!activity)return html;
 if(!activity.videos.length&&!stale)return '<p class="muted idle">'+safe(t('No active video conversions.','Právě se nekóduje žádné video.'))+'</p>';
 for(const v of activity.videos){
  const known=v.duration>0,fraction=known?Math.min(1,Math.max(0,v.position/v.duration)):0;
  const device=v.peer==='@local'?'Home Assistant':hostLabel(v.peer);
  const position=clockTime(v.position)+(known?' / '+clockTime(v.duration):'');
  const elapsed=v.elapsed!=null?t('Elapsed ','Uplynulo ')+clockTime(v.elapsed):'';
  const eta=!stale&&v.eta!=null?t('About ','Zbývá asi ')+clockTime(Math.ceil(v.eta))+t(' left',''):'';
  const target=v.peer==='@local'?'local-'+snapshot.slug:'peer-'+v.peer;
  const link=selectedDevice(target)?jump('device',device,target,'job-device'):'<span>'+safe(device)+'</span>';
  html+='<article class="job"><div>'+icon('film')+'<b dir="auto">'+safe(v.name)+'</b>'+link+'</div>'+
   (known?'<progress max="1" value="'+fraction+'" aria-label="'+safe(v.name)+'"></progress>':'')+
   '<div class="job-meta"><small>'+safe((known?Math.floor(fraction*100)+' % · ':'')+position)+'</small><small>'+safe([elapsed,eta].filter(Boolean).join(' · '))+'</small>'+
   (!stale&&v.canSkip?btn('skipVideo',v.skipping?t('Skipping…','Přeskakuji…'):t('Skip video','Přeskočit video'),'secondary',idAttr(v.id)+(v.skipping?' disabled':'')):'')+'</div></article>';
 }
 return html;
}
function jobCount(sample,id){
 if(!sample||sample.stale)return null;
 if(sample.counts)return sample.counts[id]??0;
 if(Array.isArray(sample.videos))return sample.videos.filter(v=>v.peer===id).length;
 return null;
}
function paintOverview(fleet,values){
 const automations=$('#automations');
 if(automations){
  const html=automationSummary(values);
  if(automations._rendered!==html){
   const focused=automations.contains(document.activeElement)?document.activeElement.dataset:null;
   updateActivity(automations,html);
   if(focused)Array.from(automations.querySelectorAll('button')).find(b=>
    b.dataset.section===focused.section&&b.dataset.target===focused.target)?.focus({preventScroll:true});
  }
 }
 for(const container of document.querySelectorAll('[data-jobs]')){
  const slug=container.dataset.jobs,sample=progressSnapshot(container,values?.encoders?.[slug],!values);
  updateActivity(container,jobRows({...sample,slug}));
 }
 for(const tile of fleet.querySelectorAll('[data-machine]')){
  const row=model.encoders.find(v=>v.slug===tile.dataset.machine);
  const count=jobCount(values?.encoders?.[row.slug],'@local');
  const status=count===null?t('Waiting for data','Čekám na data'):count?t('Encoding','Kóduje'):row.localLimit?t('Idle','V klidu'):t('Disabled','Vypnuto');
  const actual=values?.limits?values.limits[row.slug]:values?row.queueSync?.actual:null;
  const queue=t('Immich queue limit','Limit fronty Immichu')+' · '+(actual??'—');
  const plan=t('Configured capacity','Nastavená kapacita')+' · '+row.totalLimit;
  updateActivity(tile.querySelector('.readings'),occupiedSlots(count,row.localLimit,status,count!==null&&row.localLimit>0)+
   '<span class="capacity-note">'+safe(plan)+'</span><small>'+safe(queue)+'</small>');
 }
 for(const tile of fleet.querySelectorAll('[data-host]')){
  const id=tile.dataset.host,p=model.peers[id],s=values?.peers?.[id]||{state:'stale'};
  const samples=Object.values(values?.encoders||{}).map(row=>jobCount(row,id));
  const jobs=samples.reduce((sum,n)=>sum+(n??0),0);
  const d=peerDisplay({...s,localJobs:jobs||null},p);
  const count=d.online?s.jobs??(jobs||null):jobs||null;
  const device=selectedDevice('peer-'+id),assigned=acceptsJobs(device);
  const label=!d.online?d.state:assigned?d.ready:count?t('Finishing jobs','Dokončuje převody'):devicePolicy(device);
  const detail=d.diagnostics||d.state;
  updateActivity(tile.querySelector('.readings'),occupiedSlots(count,p.limit,label,d.online&&assigned)+
   '<div class="throughput"><span title="'+safe(t('To computer','Odesílání do PC'))+'">'+icon('upload')+safe(d.send)+'</span>'+
   '<span title="'+safe(t('From computer','Příjem z PC'))+'">'+icon('download')+safe(d.receive)+'</span></div><small>'+safe(detail)+'</small>');
 }
}
async function refreshOverview(){
 const fleet=$('#fleet');
 if(!fleet)return;
 let values=null;
 try{
  const result=await fetch(section==='offload'?'api/overview':'api/summary',{cache:'no-store',signal:AbortSignal.timeout(6000)});
  if(result.ok)values=await result.json();
 }catch{} // Keep the last reading, labeled and bounded by progressSnapshot.
 if(fleet!==$('#fleet'))return;
 showOnline(!!values);
 paintOverview(fleet,values);
}
