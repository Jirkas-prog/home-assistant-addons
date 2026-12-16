'use strict';
function overview(){
 const devices=Object.entries(model.peers);
 let out=head(names().overview,t('Video encoding across Home Assistant and paired computers.','Kódování videí na Home Assistantu a spárovaných počítačích.'),
  jump('pairing',t('Manage computers','Správa počítačů'),'','primary'));
 const machines=model.encoders.filter(row=>row.installed);
 function tile(label,iconId,section,target,network,attr){
  return '<article class="device" '+attr+'><button data-section="'+section+'" data-target="'+safe(target)+'">'+icon(iconId)+
   '<span><strong>'+safe(label)+'</strong><small>'+safe(network)+'</small></span>'+icon('chevron')+'</button>'+
   '<div class="readings"><small>'+safe(t('Checking…','Ověřuji…'))+'</small></div></article>';
 }
 out+='<div id="fleet"><div class="devices">';
 for(const row of machines){
  out+=tile('Home Assistant','chip','offload',row.slug,machines.length===1?t('Local encoder','Místní kodér'):row.slug,'data-machine="'+safe(row.slug)+'"');
 }
 for(const [id,p] of devices){
  const ip=p.address.split('.'),vpn=ip[0]==='100'&&+ip[1]>=64&&+ip[1]<=127;
  out+=tile(p.name,'offload','pairing','peer-'+id,vpn?'Tailscale':t('Remote encoder','Vzdálený kodér'),'data-host="'+safe(id)+'"');
 }
 out+='</div>';
 if(!devices.length)out+='<div class="empty"><h3>'+safe(t('Add a computer','Připoj počítač'))+'</h3><p>'+
  safe(t('Download the encoder and follow the pairing guide.','Stáhni si kodér a postupuj podle průvodce párováním.'))+'</p>'+jump('pairing',names().pairing)+'</div>';
 if(!machines.length)return out+'<p class="muted">'+safe(t('Connect Immich in Offloading to see active conversions.','Pro zobrazení převodů připoj Immich v sekci Offloading.'))+'</p>'+jump('offload','Offloading')+'</div>';
 out+='<div class="subheading"><h3>'+safe(t('Video progress','Průběh převodů'))+'</h3>'+jump('offload',t('History and limits','Historie a limity'))+'</div>';
 for(const row of machines){
  if(machines.length>1)out+='<h4>'+safe(row.slug)+'</h4>';
  out+='<section data-jobs="'+safe(row.slug)+'"><p class="muted">'+safe(t('Reading progress…','Načítám průběh…'))+'</p></section>';
 }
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
  html+='<article class="job"><div>'+icon('film')+'<b dir="auto">'+safe(v.name)+'</b><span>'+safe(v.skipping?t('Skipping…','Přeskakuji…'):device)+'</span></div>'+
   (known?'<progress max="1" value="'+fraction+'" aria-label="'+safe(v.name)+'"></progress>':'')+
   '<div><small>'+safe((known?Math.floor(fraction*100)+' % · ':'')+position)+'</small><small>'+safe([elapsed,eta].filter(Boolean).join(' · '))+'</small></div></article>';
 }
 return html;
}
function paintOverview(fleet,values){
 const liveVideos=[],gaps=new Set();
 for(const container of fleet.querySelectorAll('[data-jobs]')){
  const slug=container.dataset.jobs,sample=progressSnapshot(container,values?.encoders?.[slug],!values);
  if(!sample.stale)liveVideos.push(...sample.activity.videos);
  else gaps.add(slug);
  updateActivity(container,jobRows(sample));
 }
 for(const tile of fleet.querySelectorAll('[data-machine]')){
  const row=model.encoders.find(v=>v.slug===tile.dataset.machine);
  const videos=values?.encoders?.[row.slug]?.videos;
  const count=videos?videos.filter(v=>v.peer==='@local').length:null;
  const status=count===null?t('Waiting for data','Čekám na data'):count?t('Encoding','Kóduje'):row.localLimit?t('Idle','V klidu'):t('Disabled','Vypnuto');
  const actual=values?.limits?values.limits[row.slug]:values?row.queueSync?.actual:null;
  const queue=t('Immich queue limit','Limit fronty Immichu')+' · '+(actual??'—');
  const plan=t('Configured capacity','Nastavená kapacita')+' · '+row.totalLimit;
  updateActivity(tile.querySelector('.readings'),occupiedSlots(count,row.localLimit,status,count!==null&&row.localLimit>0)+
   '<span class="capacity-note">'+safe(plan)+'</span><small>'+safe(queue)+'</small>');
 }
 for(const tile of fleet.querySelectorAll('[data-host]')){
  const id=tile.dataset.host,p=model.peers[id],s=values?.peers?.[id]||{state:'stale'};
  const jobs=liveVideos.filter(v=>v.peer===id);
  const unknown=assignedTo(id).some(slug=>gaps.has(slug));
  const d=peerDisplay({...s,activity:unknown&&!jobs.length?null:{videos:jobs}},p);
  const count=d.online?s.jobs:jobs.length||null;
  const label=d.online?d.ready:d.state;
  const detail=d.diagnostics||d.state;
  updateActivity(tile.querySelector('.readings'),occupiedSlots(count,p.limit,label,d.online)+
   '<div class="throughput"><span title="'+safe(t('To computer','Odesílání do PC'))+'">'+icon('upload')+safe(d.send)+'</span>'+
   '<span title="'+safe(t('From computer','Příjem z PC'))+'">'+icon('download')+safe(d.receive)+'</span></div><small>'+safe(detail)+'</small>');
 }
}
async function refreshOverview(){
 const fleet=$('#fleet');
 if(!fleet)return;
 let values=null;
 try{
  const result=await fetch('api/overview',{cache:'no-store',signal:AbortSignal.timeout(6000)});
  if(result.ok)values=await result.json();
 }catch{} // Keep the last reading, labeled and bounded by progressSnapshot.
 if(fleet!==$('#fleet'))return;
 showOnline(!!values);
 paintOverview(fleet,values);
}
