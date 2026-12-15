'use strict';
let peerEditor=null;
const drafts=new Map();
const assignedTo=id=>model.encoders.filter(x=>x.order.includes(id)).map(x=>x.slug);
const hostLabel=id=>model.peers[id]?.name||id;
function pairing(){
 let out=head(names().pairing,t('Pair computers here, then assign them to tasks under Offloading.','Tady spáruješ počítače. Ke konkrétní úloze je pak přiřadíš v sekci Offloading.'),btn('newPeer',t('Pair computer','Spárovat počítač'),'primary'));
 if(peerEditor!==null){
 const p=model.peers[peerEditor];
 out+='<article class="card editor"><div class="detail"><h3>'+safe(p?t('Edit computer','Upravit počítač'):t('Pair a computer','Spárovat počítač'))+'</h3><p>'+safe(t('On the computer, open the Immich Expander desktop client, choose its network, save and copy its pairing code.','Na počítači otevři Immich Expander v oznamovací oblasti, vyber síť, ulož nastavení a zkopíruj párovací údaj.'))+'</p>'+field(t('Computer name','Název počítače'),'<input id="p-name" maxlength="64" autocomplete="off" value="'+safe(p?.name)+'">')+field(p?t('New pairing code (optional)','Nový párovací údaj (volitelné)'):t('Pairing code','Párovací údaj'),'<input id="p-code" type="password" autocomplete="off" spellcheck="false">')+'<div class="actions">'+btn('savePeer',p?t('Save computer','Uložit počítač'):t('Pair computer','Spárovat počítač'),'primary')+btn('cancelPeer',t('Cancel','Zrušit'))+'</div></div></article>';
 }
 if(!Object.keys(model.peers).length&&peerEditor===null)return out+'<div class="empty"><span class="glyph">'+icon('offload')+'</span><h3>'+safe(t('No paired computers','Žádné spárované počítače'))+'</h3></div>';
 for(const [id,p] of Object.entries(model.peers)){
 const uses=assignedTo(id);
 out+=card('peer-'+id,p.name,p.address,'offload','', '',()=>stats([[t('Address','Adresa'),p.address],[t('Video encoding assignments','Přiřazení ke kódování videí'),uses.join(', ')||'—']])+'<div class="actions">'+btn('probePeer',t('Test connection','Ověřit spojení'),'primary',idAttr(id))+btn('editPeer',t('Edit','Upravit'),'',idAttr(id))+btn('forgetPeer',t('Unpair','Zrušit párování'),'danger',idAttr(id))+'</div>',peerPanel(id));
 }
 return out;
}
function routeDetail(row){
 const slug=row.slug, at=idAttr(slug), order=drafts.get(slug)||row.order, last=row.last;
 const selected=last?.engine==='Notebook'?(last.peer_name||t('Notebook','Notebook')):last?.engine==='Raspberry'?'Raspberry Pi':'—';
 let body=stats([[t('Last selected encoder','Naposledy vybraný kodér'),selected],[t('Last routing decision','Poslední volba kodéru'),dt(last?.at)],[t('Local fallback','Místní záloha'),'Raspberry Pi']]);
 body+='<h3>'+safe(t('Computer priority','Pořadí počítačů'))+'</h3><p>'+safe(t('For each new video, Immich tries these computers from top to bottom. If no computer completes the encode, the Raspberry Pi encodes the original locally.','U každého nového videa zkouší Immich počítače shora dolů. Pokud převod nedokončí žádný, Raspberry Pi zakóduje originál místně.'))+'</p>';
 for(const [i,id] of order.entries()){
 const args=at+' data-peer="'+safe(id)+'"';
 body+='<div class="priority"><span class="rank">'+(i+1)+'</span><span class="hostname"><b>'+safe(hostLabel(id))+'</b><small>'+safe(model.peers[id]?.address)+'</small></span><div class="orderbuttons">'+btn('routeUp','↑','',args+' aria-label="'+safe(t('Move up','Posunout nahoru')+' '+hostLabel(id))+'"'+(i===0?' disabled':''))+btn('routeDown','↓','',args+' aria-label="'+safe(t('Move down','Posunout dolů')+' '+hostLabel(id))+'"'+(i===order.length-1?' disabled':''))+btn('routeDrop','×','',args+' aria-label="'+safe(t('Remove from task','Odebrat z úlohy')+' '+hostLabel(id))+'"')+'</div></div>';
 }
 body+='<div class="priority fallback"><span class="rank">'+(order.length+1)+'</span><span class="hostname"><b>Raspberry Pi</b><small>'+safe(t('Local FFmpeg','Místní FFmpeg'))+'</small></span></div>';
 const available=Object.keys(model.peers).filter(id=>!order.includes(id));
 if(available.length)body+='<div class="row assign">'+field(t('Available computers','Dostupné počítače'),'<select class="routePeer">'+available.map(k=>'<option value="'+safe(k)+'">'+safe(hostLabel(k)+' · '+model.peers[k].address)+'</option>').join('')+'</select>')+btn('routeAdd',t('Add to task','Přiřadit k úloze'),'',at)+'</div>';
 body+='<div class="actions">'+btn('routeSave',t('Save priority','Uložit pořadí'),'primary',at+(drafts.has(slug)?'':' disabled'))+btn('goPair',t('Manage computers','Spravovat počítače'))+'</div>';
 if(last?.attempts?.length)body+='<details><summary>'+safe(t('Last fallback attempts','Poslední náhradní pokusy'))+'</summary>'+last.attempts.map(x=>'<div class="event"><span>'+safe(x.name)+'</span><span>'+safe(x.reason)+'</span></div>').join('')+'</details>';
 body+='<details><summary>'+safe(t('Connect Immich','Připojit Immich'))+'</summary><ol><li>'+safe(t('Pair a computer, assign it to this task and save the priority.','Spáruj počítač, přiřaď ho k této úloze a ulož pořadí.'))+'</li><li>'+safe(t('In the Immich add-on, record the previous FFMPEG_PATH and set env_vars → FFMPEG_PATH to /config/video-tunnel/route.py. Save and restart only Immich after active encodes finish.','V doplňku Immich si poznamenej původní FFMPEG_PATH a pod env_vars nastav FFMPEG_PATH na /config/video-tunnel/route.py. Po dokončení rozběhnutých převodů ulož konfiguraci a restartuj Immich.'))+'</li><li>'+safe(t('Enable video offloading using the switch on this card.','Zapni offloading přepínačem na této kartě.'))+'</li></ol></details>';
 if(row.installed)body+='<details><summary>'+safe(t('Remove tunnel from this installation','Odebrat tunel z této instalace'))+'</summary><p>'+safe(t('Disable this task, wait for the encode to finish, restore the original FFMPEG_PATH, then restart Immich. Your paired computers stay available for other tasks.','Vypni úlohu, počkej na dokončení převodu, obnov původní FFMPEG_PATH a pak restartuj Immich. Spárované počítače zůstanou dostupné pro další úlohy.'))+'</p><label><input type="checkbox" class="restored"> '+safe(t('I restored the configuration and restarted Immich.','Obnovil jsem konfiguraci a restartoval Immich.'))+'</label><div class="actions">'+btn('remove',t('Remove tunnel files','Odebrat soubory tunelu'),'danger',at+(row.enabled?' disabled':''))+'</div></details>';
 return body;
}
function offload(){
 let out=head('Offloading',t('Assign paired computers to each Immich processing task.','Vyber spárované počítače a jejich pořadí pro každou úlohu Immichu.'));
 if(!model.encoders.length)return out+'<div class="empty">'+safe(t('No Immich add-on configuration found.','Konfigurace doplňku Immich nebyla nalezena.'))+'</div>';
 for(const r of model.encoders){
 const title=t('Video encoding','Kódování videí'), status=r.issue?t('Configuration needs attention','Zkontroluj konfiguraci'):r.enabled?t('Enabled','Zapnuto'):t('Off','Vypnuto');
 out+=card(r.slug,title,status+' · '+r.slug,'video','',sw('routeSwitch',r.slug,r.enabled,title),()=>routeDetail(r));
 }return out;
}
function pairError(code){
 return ({peerName:t('Enter a computer name (1–64 characters).','Zadej název počítače (1–64 znaků).'),peerDuplicate:t('This address is already paired. Edit the existing computer to update its key.','Adresa už je spárovaná. Nový klíč ulož úpravou existujícího počítače.'),peerInUse:t('Remove this computer from its assigned tasks and save before unpairing.','Nejdřív počítač odeber z přiřazených úloh a ulož pořadí.'),routingInvalid:t('Assign at least one computer and save its priority before enabling offloading.','Před zapnutím offloadingu přiřaď alespoň jeden počítač a ulož pořadí.')})[code]||message(code);
}
async function pairingClick(b,a,id,article){
 if(!['goPair','newPeer','editPeer','cancelPeer','savePeer','forgetPeer','probePeer','routeSwitch','routeUp','routeDown','routeDrop','routeAdd','routeSave'].includes(a))return false;
 if(a==='goPair'){section='pairing';history.replaceState(null,'','#pairing');render();return true;}
 if(['newPeer','editPeer','cancelPeer'].includes(a)){peerEditor=a==='cancelPeer'?null:a==='editPeer'?id:'';render();$('#p-name')?.focus();return true;}
 if(['routeUp','routeDown','routeDrop','routeAdd'].includes(a)){
 const row=model.encoders.find(v=>v.slug===id), order=[...(drafts.get(id)||row.order)], i=order.indexOf(b.dataset.peer);
 if(a==='routeAdd')order.push(article.querySelector('.routePeer').value);
 else if(a==='routeDrop'&&i>=0)order.splice(i,1);
 else if(a==='routeUp'&&i>0)[order[i-1],order[i]]=[order[i],order[i-1]];
 else if(a==='routeDown'&&i>=0&&i<order.length-1)[order[i],order[i+1]]=[order[i+1],order[i]];
 drafts.set(id,order);render();return true;
 }
 pending=true;b.disabled=true;
 try{
 let data;
 if(a==='savePeer'){
 const name=$('#p-name').value.trim(),code=$('#p-code').value.trim();
 data=peerEditor&&!code?{action:'renamePeer',id:peerEditor,name}:{action:'pair',id:peerEditor,name,code};
 }else if(a==='forgetPeer'||a==='probePeer'){
 if(a==='forgetPeer'){if(assignedTo(id).length)throw Error('peerInUse');if(!confirm(t('Unpair this computer?','Zrušit párování počítače?')))return true;}
 data={action:a,id};
 }else{
 const row=model.encoders.find(x=>x.slug===id), order=a==='routeSave'?(drafts.get(id)||row.order):row.order;
 data={action:'routing',slug:id,order,enabled:a==='routeSwitch'?!row.enabled:row.enabled&&!!order.length};
 }
 const result=await post(data);
 if(a==='savePeer')peerEditor=null;
 if(a==='routeSave')drafts.delete(id);
 await load();render();toast(message(result.message||'saved'));
 }catch(err){toast(pairError(err.message));}finally{pending=false;b.disabled=false;}
 return true;
}
let peerRefreshPending=false;
const connectionLabel=state=>({
 connected:t('Connected','Připojeno'),offline:t('Offline','Nedostupný'),
 checking:t('Checking…','Ověřuji…'),unsupported:t('Update desktop client','Aktualizuj PC aplikaci'),
 unverified:t('Unverified','Neověřeno'),stale:t('No recent data','Bez aktuálních dat')
})[state]||t('No recent data','Bez aktuálních dat');

function peerPanel(id){
 const metrics=[
  ['state','link',t('Connection','Spojení')],['ready','chip',t('Encoder','Kodér')],
  ['jobs','film',t('Encoding now','Aktivní převody')],['send','upload',t('To computer','Odesílání do PC')],
  ['receive','download',t('From computer','Příjem z PC')]
 ];
 return '<dl class="live" data-live="'+safe(id)+'">'+metrics.map(([key,glyph,label])=>
  '<div class="live-item '+key+'"><dt><span class="live-icon">'+icon(glyph)+'</span>'+safe(label)+'</dt><dd data-metric="'+key+'">'+(key==='state'?safe(connectionLabel('checking')):'—')+'</dd></div>'
 ).join('')+'</dl><div class="video-activity" data-activity="'+safe(id)+'"></div>';
}
function rateText(bytes){
 const divisor=bytes>=1048576?1048576:bytes>=1024?1024:1;
 return new Intl.NumberFormat(lang(),{maximumFractionDigits:divisor===1?0:1}).format(bytes/divisor)+' '+({1:'B/s',1024:'KiB/s',1048576:'MiB/s'})[divisor];
}
function clockTime(seconds){
 return Math.floor(seconds/60)+':'+String(Math.floor(seconds%60)).padStart(2,'0');
}
function activityPanel(activity,online){
 if(!activity)return '<p>'+safe(t('Waiting for processing data.','Čeká na údaje o zpracování.'))+'</p>';
 const n=new Intl.NumberFormat(lang(),{minimumFractionDigits:2,maximumFractionDigits:2});
 let html='<h4>'+safe(t('Video progress','Průběh převodu'))+'</h4>';
 const videos=online?activity.videos:[];
 if(!videos.length)html+='<p>'+safe(online?t('No video currently reporting progress.','Právě žádné video nehlásí průběh.'):t('Computer offline.','Počítač je odpojený.'))+'</p>';
 for(const v of videos){
  html+='<div class="video-progress"><b>'+safe(v.name)+'</b>';
  if(v.duration>0){
   const ratio=Math.min(1,Math.max(0,v.position/v.duration));
   html+='<span>'+Math.floor(100*ratio)+' % · '+clockTime(v.position)+' / '+clockTime(v.duration)+'</span><progress aria-label="'+safe(v.name)+'" max="1" value="'+ratio+'"></progress>';
  }else html+='<span>'+clockTime(v.position)+' · '+safe(t('Duration unknown','Délka neznámá'))+'</span>';
  html+='</div>';
 }
 html+='<table><caption>'+safe(t('Processing averages','Průměrná rychlost zpracování'))+'</caption><thead><tr>'+
 [t('Window','Období'),t('Videos/min','Videa/min'),t('Realtime speed','Rychlost vůči přehrávání')].map(v=>'<th scope="col">'+safe(v)+'</th>').join('')+'</tr></thead><tbody>';
 for(const m of [1,5,10,30,60]){
  const r=activity.averages.find(item=>item.minutes===m);
  html+='<tr><th scope="row">'+m+' min</th><td>'+(r?n.format(r.per_min):'—')+'</td><td>'+(r?n.format(r.realtime)+'×':'—')+'</td></tr>';
 }
 html+='</tbody></table>';
 if(!activity.averages.length)html+='<p>'+safe(t('History starts with the first remote conversion.','Historie začíná prvním vzdáleným převodem.'))+'</p>';
 else if(activity.coverage<3600)html+='<p>'+safe(t('Available history','Dostupná historie'))+' '+clockTime(activity.coverage)+'</p>';
 return html;
}
function paintPeers(values,missing){
 for(const panel of document.querySelectorAll('[data-live]')){
  const s=values[panel.dataset.live]||{state:missing};
  const online=s.state==='connected';
  panel.dataset.connection=s.state;
  panel.dataset.ready=online&&s.ready?'yes':'no';
  const detail=panel.nextElementSibling;
  if(detail?.hasAttribute("data-activity")){
   const html=activityPanel(s.activity,online);
   if(detail._rendered!==html){detail.innerHTML=html;detail._rendered=html;}
  }
  const display={state:connectionLabel(s.state),ready:online?(s.ready?t('Ready','Připraven'):t('Not ready','Nepřipraven')):'—',
   jobs:online?String(s.jobs):'—',send:online?rateText(s.send):'—',receive:online?rateText(s.receive):'—'};
  for(const field of panel.querySelectorAll('[data-metric]')){
   const text=display[field.dataset.metric];if(field.textContent!==text)field.textContent=text;
  }
 }
}
async function refreshPeers(){
 if(peerRefreshPending||document.hidden||section!=='pairing'||!model)return;
 peerRefreshPending=true;
 try{
  const response=await fetch('api/live',{cache:'no-store',signal:AbortSignal.timeout(5000)});
  if(!response.ok)throw Error('network');
  paintPeers(await response.json(),'checking');
 }catch{paintPeers({},'stale');}finally{peerRefreshPending=false;}
}
setInterval(refreshPeers,3000);
document.addEventListener('visibilitychange',refreshPeers);
