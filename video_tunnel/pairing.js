'use strict';
let peerEditor=null;
const drafts=new Map();
const keyWizard=new Map();
function warningText(w){
 const current=w.actual??t('unknown','nezjištěn');
 return t('Expander may not change Immich. Configured slots: ','Expander nesmí měnit nastavení Immichu. Součet limitů zařízení: ')+w.desired+t('. Last verified queue limit: ','. Poslední ověřený limit fronty: ')+current+
  (w.actual==null||w.actual<w.desired?t('. The Immich queue can restrict parallel encoding.','. Fronta Immichu může omezit souběžné kódování.'):'');
}
function keyPanel(row){
 const id=row.slug, at=idAttr(id), linked=row.queueSync?.status!=='unlinked', mode=keyWizard.get(id);
 let html='<div class="key-panel"><div class="policy-switch"><b>'+safe(t('Allow Expander to change the Immich video queue','Povolit Expanderu měnit frontu videí v Immichu'))+'</b>'+sw('queueWrites',id,row.queueWrites,t('Allow changes to Immich','Povolit změny v Immichu'))+'</div>';
 if(!row.queueWrites)html+='<p class="queue-notice" role="status">'+safe(warningText({desired:row.totalLimit,actual:row.queueSync?.actual}))+'</p>';
 if(!mode)return html+'<div class="actions">'+btn('keyWizard',linked?t('Renew or replace API key','Obnovit nebo vyměnit API klíč'):t('API key setup wizard','Průvodce vytvořením API klíče'),'',at)+(linked?btn('disconnectQueue',t('Disconnect API','Odpojit API'),'',at):'')+'</div></div>';
 html+='<h3>'+safe(t('Immich API key wizard','Průvodce API klíčem Immichu'))+'</h3>';
 if(mode==='choose'){
  html+='<p>'+safe(t('Generate a restricted key with an Immich administrator account, or import a key created in Immich.','Vytvoř omezený klíč pomocí správcovského účtu Immichu nebo vlož klíč vytvořený přímo v Immichu.'))+'</p><div class="actions">'+btn('keyGenerate',t('Generate in wizard','Vytvořit v průvodci'),'primary',at)+btn('keyImport',t('Import existing key','Vložit existující klíč'),'',at);
 }else{
  html+='<p>'+safe(mode==='generate'?t('Sign in to the selected Immich installation. The wizard creates a key with adminConfig.read and adminConfig.update and signs out this temporary session. During renewal it verifies the new key before retiring the old one.','Přihlas se ke zvolené instalaci Immichu. Průvodce vytvoří klíč s právy adminConfig.read a adminConfig.update a dočasnou relaci odhlásí. Při obnově ověří nový klíč před zrušením původního.'):t('In Immich, open Account settings → API keys and create a key with exactly adminConfig.read and adminConfig.update. Paste it below. After replacement, revoke the previous key in Immich.','V Immichu otevři Nastavení účtu → API klíče a vytvoř klíč pouze s právy adminConfig.read a adminConfig.update. Vlož ho níže. Po úspěšné výměně můžeš původní klíč v Immichu zrušit.'))+'</p>';
  html+=field(t('Internal Immich HTTP port','Vnitřní HTTP port Immichu'),'<input class="api-port" type="number" value="'+(row.queuePort||8080)+'" min="1" max="65535">');
  if(mode==='generate'){
   html+=field(t('Immich administrator email','E-mail správce Immichu'),'<input class="api-email" type="email" autocomplete="off">')+field(t('Immich password','Heslo do Immichu'),'<input class="api-password" type="password" autocomplete="off">');
  }else html+=field(t('Immich API key','API klíč Immichu'),'<input class="api-key" type="password" autocomplete="off">');
  html+='<div class="actions">'+btn(mode==='generate'?'generateKey':'connectQueue',mode==='generate'?t('Generate and verify','Vytvořit a ověřit'):t('Verify and save','Ověřit a uložit'),'primary',at);
 }
 return html+btn('keyCancel',t('Cancel','Zrušit'),'',at)+'</div></div>';
}
const assignedTo=id=>model.encoders.filter(x=>x.order.includes(id)).map(x=>x.slug);
const hostLabel=id=>model.peers[id]?.name||id;
// The Windows launcher may translate an NVENC request to QSV, AMF or software.
// The pairing code describes the wire format, not a detected graphics card.
function peerEncoder(peer){
 if(peer.codec==='x264')return 'H.264 · CPU (x264)';
 if(peer.codec==='vaapi')return 'H.264 · VA-API';
 return t('H.264 · selected on computer','H.264 · výběr na počítači');
}
function pairing(){
 let out=head(names().pairing,t('Pair computers here, then assign them to tasks under Offloading.','Tady spáruješ počítače. Ke konkrétní úloze je pak přiřadíš v sekci Offloading.'),btn('newPeer',t('Pair computer','Spárovat počítač'),'primary'));
 if(peerEditor===null)out+=companionGuide();
 if(peerEditor!==null){
 const p=model.peers[peerEditor];
 out+='<article class="card editor"><div class="detail"><h3>'+safe(p?t('Edit computer','Upravit počítač'):t('Pair a computer','Spárovat počítač'))+'</h3><p>'+safe(t('Copy the pairing code from the Windows app. On Linux run sudo immich-expander pair. On macOS run python3 expander_macos.py pair.','Zkopíruj párovací kód z aplikace pro Windows. V Linuxu spusť sudo immich-expander pair. V macOS spusť python3 expander_macos.py pair.'))+'</p>'+
 field(t('Computer name','Název počítače'),'<input id="p-name" maxlength="64" autocomplete="off" value="'+safe(p?.name)+'">')+
 field(t('Maximum simultaneous videos','Maximum současných videí'),'<input id="p-limit" type="number" min="1" max="8" value="'+(p?.limit??1)+'">')+
 field(p?t('New pairing code (optional)','Nový párovací údaj (volitelné)'):t('Pairing code','Párovací údaj'),'<input id="p-code" type="password" autocomplete="off" spellcheck="false">')+
 field(t('Or load a pairing code from a file','Nebo načíst párovací údaj ze souboru'),'<input type="file" id="p-file" accept=".txt,text/plain">')+
 '<div class="actions">'+btn('savePeer',p?t('Save computer','Uložit počítač'):t('Pair computer','Spárovat počítač'),'primary')+btn('cancelPeer',t('Cancel','Zrušit'))+'</div></div></article>';
 }
 if(!Object.keys(model.peers).length&&peerEditor===null)return out+'<div class="empty"><span class="glyph">'+icon('offload')+'</span><h3>'+safe(t('No paired computers','Žádné spárované počítače'))+'</h3></div>';
 for(const [id,p] of Object.entries(model.peers)){
 const uses=assignedTo(id);
 const pause=btn('setDrain',p.drain?t('Resume this computer','Obnovit příjem z Home Assistantu'):t('Finish jobs and pause','Dokončit převody a pozastavit'),'secondary',idAttr(id));
 out+=card('peer-'+id,p.name,p.address,'offload','', pause,()=>stats([[t('Address','Adresa'),p.address],[t('Encoder','Kodér'),peerEncoder(p)],[t('Video encoding assignments','Přiřazení ke kódování videí'),uses.join(', ')||'—']])+'<div class="actions">'+btn('probePeer',t('Test connection','Ověřit spojení'),'primary',idAttr(id))+btn('samplePeer',t('Test video','Otestovat video'),'',idAttr(id))+btn('editPeer',t('Edit','Upravit'),'',idAttr(id))+btn('forgetPeer',t('Unpair','Zrušit párování'),'danger',idAttr(id))+'</div>',peerPanel(id));
 }
 return out;
}
function routeDetail(row){
 const slug=row.slug, at=idAttr(slug), order=drafts.get(slug)||row.order, last=row.last;
 const selected=last?.engine==='Notebook'?(last.peer_name||t('Notebook','Notebook')):last?.engine==='Raspberry'?'Raspberry Pi':'—';
 let body=stats([[t('Last selected encoder','Naposledy vybraný kodér'),selected],[t('Last routing decision','Poslední volba kodéru'),dt(last?.at)],[t('Local fallback','Místní záloha'),'Raspberry Pi']]);
 body+='<h3>'+safe(t('Parallel video encoding','Souběžné kódování videí'))+'</h3><p>'+safe(t('Each video goes to the first available encoder with a free slot. Computers can work at the same time. Change computer limits in Pairing.','Každé video dostane první dostupný kodér s volným místem. Počítače mohou pracovat současně. Jejich limity změníš v sekci Párování.'))+'</p>';
 const sync=row.queueSync||{}, syncText=sync.actual!=null?String(sync.actual):sync.status==='error'?t('Sync failed','Synchronizace selhala')+' · '+sync.error:sync.status==='pending'?t('Verifying','Ověřuje se'):t('API key required','Je potřeba API klíč');
 body+=stats([[t('Sum of configured limits','Součet nastavených limitů'),row.totalLimit],[t('Verified Immich queue limit','Ověřený limit fronty v Immichu'),syncText]]);
 body+='<div class="row">'+field(t('Raspberry Pi simultaneous videos','Současná videa na Raspberry Pi'),'<input class="local-limit" type="number" min="'+(row.enabled?0:1)+'" max="8" value="'+row.localLimit+'">')+btn('saveLocal',t('Save Pi limit','Uložit limit Raspberry Pi'),'',at)+btn('reloadLimits',t('Refresh status','Obnovit stav'),'',at)+'</div>';
 if(row.installed)body+=keyPanel(row);
 body+='<h3>'+safe(t('Computer priority','Pořadí počítačů'))+'</h3>';
 for(const [i,id] of order.entries()){
 const args=at+' data-peer="'+safe(id)+'"';
 body+='<div class="priority"><span class="rank">'+(i+1)+'</span><span class="hostname"><b>'+safe(hostLabel(id))+'</b><small>'+safe(model.peers[id]?.address)+' · '+safe(t('Max videos','Max. videí'))+' '+(model.peers[id]?.limit??1)+'</small></span><div class="orderbuttons">'+btn('routeUp','↑','',args+' aria-label="'+safe(t('Move up','Posunout nahoru')+' '+hostLabel(id))+'"'+(i===0?' disabled':''))+btn('routeDown','↓','',args+' aria-label="'+safe(t('Move down','Posunout dolů')+' '+hostLabel(id))+'"'+(i===order.length-1?' disabled':''))+btn('routeDrop','×','',args+' aria-label="'+safe(t('Remove from task','Odebrat z úlohy')+' '+hostLabel(id))+'"')+'</div></div>';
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
 out+=card(r.slug,title,status+' · '+r.slug,'video','',sw('routeSwitch',r.slug,r.enabled,title),()=>'<section class="video-activity" data-global="'+safe(r.slug)+'"></section>'+routeDetail(r));
 }return out;
}
function pairError(code){
 if(code==='queuePermissions')return t('Select exactly adminConfig.read and adminConfig.update.','Vyber přesně adminConfig.read a adminConfig.update.');
 return ({queueConnectFailed:t('Could not read the Immich configuration. Check the internal port and API permissions.','Konfiguraci Immichu se nepodařilo načíst. Ověř vnitřní port a oprávnění klíče.'),queueRestoreFailed:t('Could not restore the queue limit. Check the connection and try again.','Původní limit fronty se nepodařilo obnovit. Ověř spojení a opakuj akci.'),peerName:t('Enter a computer name (1–64 characters).','Zadej název počítače (1–64 znaků).'),peerDuplicate:t('This address is already paired. Edit the existing computer to update its key.','Adresa už je spárovaná. Nový klíč ulož úpravou existujícího počítače.'),peerInUse:t('Remove this computer from its assigned tasks and save before unpairing.','Nejdřív počítač odeber z přiřazených úloh a ulož pořadí.'),routingInvalid:t('Assign at least one computer and save its priority before enabling offloading.','Před zapnutím offloadingu přiřaď alespoň jeden počítač a ulož pořadí.')})[code]||message(code);
}
async function pairingClick(b,a,id,article){
 if(['keyWizard','keyGenerate','keyImport','keyCancel'].includes(a)){
  if(a==='keyCancel')keyWizard.delete(id);
  else keyWizard.set(id,{keyWizard:'choose',keyGenerate:'generate',keyImport:'import'}[a]);
  render();return true;
 }
 if(a==='queueWrites'||a==='generateKey'){
  b.disabled=true;
  try{
   const row=model.encoders.find(v=>v.slug===id);
   const data=a==='queueWrites'?{action:a,slug:id,enabled:!row.queueWrites}:{
    action:a,slug:id,port:article.querySelector('.api-port').valueAsNumber,email:article.querySelector('.api-email').value.trim(),password:article.querySelector('.api-password').value};
   const result=await post(data);
   if(a==='generateKey')keyWizard.delete(id);
   await load(); render();
   toast(result.message==='queueOldKey'?t('New key verified. Revoke the old key in Immich.','Nový klíč ověřen. Starý klíč zruš v Immichu.'):a==='generateKey'?t('Restricted key verified and saved.','Omezený klíč ověřen a uložen.'):message('saved'));
  }catch(err){toast(err.message==='queueLoginFailed'?t('Immich sign-in failed. Check the port and administrator credentials, or import a key.','Přihlášení do Immichu selhalo. Zkontroluj port a údaje správce nebo vlož klíč.'):pairError(err.message));}
  finally{b.disabled=false;const password=article.querySelector('.api-password');if(password)password.value='';}
  return true;
 }
 if(a==='copyPath'){
  const code=b.parentElement.querySelector('code'), value=code.textContent;
  try{
   if(!navigator.clipboard)throw Error();
   await navigator.clipboard.writeText(value);
  }catch{
   const range=document.createRange(),selection=window.getSelection();
   range.selectNodeContents(code);selection.removeAllRanges();selection.addRange(range);
   if(!document.execCommand('copy')){toast(t('Press Ctrl+C to copy the selected path.','Stiskni Ctrl+C pro zkopírování označené cesty.'));return true;}
  }
  toast(t('Path copied','Cesta zkopírována'));return true;
 }
 if(a==='skipVideo'){
  b.disabled=true;
  try{await post({action:a,id});toast(t('Skip requested','Přeskočení vyžádáno'));}
  catch(err){toast(err.message==='videoFinished'?t('This transfer has already ended.','Tento převod už skončil.'):pairError(err.message));b.disabled=false;}
  return true;
 }
 if(a==='reloadLimits'){await load();render();return true;}
 if(!['goPair','newPeer','editPeer','cancelPeer','savePeer','forgetPeer','probePeer','samplePeer','setDrain','routeSwitch','routeUp','routeDown','routeDrop','routeAdd','routeSave','saveLocal','connectQueue','disconnectQueue'].includes(a))return false;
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
 const name=$('#p-name').value.trim(), file=$('#p-file').files[0];
 if(file && (file.size>512 || $('#p-code').value.trim()))throw Error('invalid');
 const code=file?(await file.text()).trim():$('#p-code').value.trim();
 data=peerEditor&&!code?{action:'renamePeer',id:peerEditor,name}:{action:'pair',id:peerEditor,name,code};
 data.limit=$('#p-limit').valueAsNumber;
 }else if(a==='connectQueue'||a==='disconnectQueue'){
 data={action:a,slug:id};
 if(a==='connectQueue'){
 data.port=article.querySelector('.api-port').valueAsNumber;
 data.key=article.querySelector('.api-key').value.trim();
 }
 }else if(a==='setDrain'){
 data={action:a,id,drain:!model.peers[id].drain};
 }else if(a==='forgetPeer'||a==='probePeer'||a==='samplePeer'){
 if(a==='forgetPeer'){if(assignedTo(id).length)throw Error('peerInUse');if(!confirm(t('Unpair this computer?','Zrušit párování počítače?')))return true;}
 data={action:a,id};
 }else{
 const row=model.encoders.find(x=>x.slug===id), order=a==='routeSave'?(drafts.get(id)||row.order):row.order;
 data={action:'routing',slug:id,order,enabled:a==='routeSwitch'?!row.enabled:row.enabled&&!!order.length};
 if(a==='saveLocal')data.localLimit=article.querySelector('.local-limit').valueAsNumber;
 }
 const result=await post(data);
 if(a==='connectQueue')keyWizard.delete(id);
 if(a==='savePeer')peerEditor=null;
 if(a==='routeSave')drafts.delete(id);
 const check={sampleOK:t('Test video returned and all 12 frames decoded.','Testovací video se vrátilo a všech 12 snímků se podařilo dekódovat.'),sampleEncodeFailed:t('Test video encoding failed.','Převod testovacího videa selhal.'),sampleDecodeFailed:t('Could not decode the returned test video.','Vrácené testovací video se nepodařilo dekódovat.')};
 await load();render();
 const warnings=result.warnings||[];
 toast(warnings.length?warnings.map(w=>w.slug+' · '+warningText(w)).join(' / '):check[result.message]||message(result.message||'saved'));
 }catch(err){toast(pairError(err.message));}finally{pending=false;b.disabled=false;}
 return true;
}
let refreshGeneration=0,peerRefreshPending=null;
const connectionLabel=state=>({
 connected:t('Connected','Připojeno'),offline:t('Unreachable','Nedostupný'),
 checking:t('Checking…','Ověřuji…'),unsupported:t('Incompatible client','Nekompatibilní klient'),
 unverified:t('Verification failed','Ověření selhalo'),stale:t('No recent data','Bez aktuálních dat')
})[state]||t('No recent data','Bez aktuálních dat');

function peerPanel(id){
 const metrics=[
  ['state','link',t('Connection','Spojení')],['ready','chip',t('Encoder','Kodér')],
  ['jobs','film',t('Encoding now','Aktivní převody')],['send','upload',t('To computer','Odesílání do PC')],
  ['receive','download',t('From computer','Příjem z PC')]
 ];
 return '<dl class="live" data-live="'+safe(id)+'">'+metrics.map(([key,glyph,label])=>
  '<div class="live-item '+key+'"><dt><span class="live-icon">'+icon(glyph)+'</span>'+safe(label)+'</dt><dd data-metric="'+key+'">'+(key==='state'?safe(connectionLabel('checking')):'—')+'</dd></div>'
 ).join('')+'</dl><div class="video-activity" data-activity="'+safe(id)+'"><small class="peer-diagnostics" data-diagnostics></small><div data-progress></div></div>';
}
function peerDisplay(s={},peer={}){
 const online=s.state==='connected'&&s.healthy!==false;
 const limit=peer.limit??1;
 const full=online&&Math.max(s.streams??0,s.jobs??0)>=limit;
 const available=online&&!!s.ready&&!full&&!s.localDrain&&!s.remoteDrain&&!peer.drain;
 const current=Number.isFinite(s.jobs)?s.jobs:null;
 const local=!s.activityStale&&Array.isArray(s.activity?.videos)?s.activity.videos.length:null;
 const count=online&&current!==null?current:local;
 let ready='—';
 if(online&&(s.localDrain||s.remoteDrain)){
  ready=(s.streams||current||local)?t('Finishing jobs','Dokončuje převody'):t('Paused','Pozastaveno');
 }else if(peer.drain)ready=t('Pause requested','Vyžádáno pozastavení');
 else if(full)ready=t('At capacity','Plně vytížen');
 else if(available)ready=t('Ready','Připraven');
 else if(online)ready=t('Not accepting jobs','Nepřijímá úlohy');
 const details=[];
 if(Number.isFinite(s.verifiedAgeSec))details.push(t('Verified ','Ověřeno před ')+s.verifiedAgeSec+t(' s ago',' s'));
 if(online&&Number.isFinite(s.rttMs))details.push('RTT '+s.rttMs+' ms');
 if(s.activityStale)details.push(t('Waiting for Immich progress','Čekám na průběh z Immichu'));
 else if(online&&s.activitySynced===false)details.push(t('Computer has not confirmed the update','Počítač zatím nepotvrdil aktualizaci'));
 else if(!online&&local>0)details.push(t('Progress from Immich','Průběh z Immichu'));
 const rate=v=>online&&Number.isFinite(v)?rateText(v):'—';
 return {state:s.retrying?t('Retrying…','Zkouším znovu…'):connectionLabel(s.state),ready,
  jobs:count===null?'—':count+' / '+limit,send:rate(s.send),receive:rate(s.receive),
  diagnostics:details.join(' · '),online,available};
}
function rateText(bytes){
 const divisor=bytes>=1048576?1048576:bytes>=1024?1024:1;
 return new Intl.NumberFormat(lang(),{maximumFractionDigits:divisor===1?0:1}).format(bytes/divisor)+' '+({1:'B/s',1024:'KiB/s',1048576:'MiB/s'})[divisor];
}
function clockTime(seconds){
 return Math.floor(seconds/60)+':'+String(Math.floor(seconds%60)).padStart(2,'0');
}
function reasonText(value){
 if(value==='Skipped')return t('Skipped','Přeskočeno');
 const labels={Done:['Completed','Dokončeno'],Offline:['Computer offline','Počítač je nedostupný'],Draining:['New jobs paused','Příjem úloh je pozastaven'],NotAccepting:['Encoder not accepting work','Kodér nepřijímá úlohy'],LocalCodec:['Local codec or options','Místní kodek nebo parametry'],Disabled:['Offloading disabled','Offloading je vypnutý'],ConnectionLost:['Connection lost','Ztráta spojení'],AuthenticationFailed:['Pairing could not be verified','Párování se nepodařilo ověřit'],Cancelled:['Cancelled','Zrušeno'],InvalidOutput:['Invalid output','Neplatný výstup']};
 return labels[value]?t(...labels[value]):value;
}
function originalPath(item){
 const path=item.windows_path||item.source_path;
 if(!path)return '<small>'+safe(t('Original path unavailable','Cesta k originálu není dostupná'))+'</small>';
 const label=item.windows_path?t('Original in Windows','Originál ve Windows'):t('Original in Immich','Originál v Immichu');
 return '<div class="original-path"><small>'+safe(label)+'</small><code dir="auto">'+safe(path)+'</code>'+
  btn('copyPath',t('Copy path','Kopírovat cestu'),'secondary')+'</div>';
}
function conversionHistory(rows){
 let out='<details class="conversions"><summary>'+safe(t('Conversion history','Historie převodů'))+' ('+rows.length+')</summary>';
 if(!rows.length)out+='<p>'+safe(t('No recorded conversions yet.','Zatím žádné zaznamenané převody.'))+'</p>';
 const size=v=>new Intl.NumberFormat(lang(),{maximumFractionDigits:2}).format(v/1048576)+' MiB';
 for(const item of rows){
  out+='<section><b>'+safe(item.name)+'</b><small>'+safe([dt(item.ended),item.engine,reasonText(item.result),clockTime(item.elapsed)].join(' · '))+'</small>';
  out+=originalPath(item);
  if(item.input_bytes!=null){let sizes=size(item.input_bytes);
   if(item.output_bytes!=null){sizes+=' → '+size(item.output_bytes);if(item.input_bytes>0)sizes+=' · '+size(Math.abs(item.output_bytes-item.input_bytes))+' '+(item.output_bytes<=item.input_bytes?t('smaller','méně'):t('larger','více'))+' ('+new Intl.NumberFormat(lang(),{style:'percent',maximumFractionDigits:1,signDisplay:'exceptZero'}).format(item.output_bytes/item.input_bytes-1)+')';}
   out+='<small>'+safe(sizes)+'</small>';}
  for(const a of item.attempts)out+='<small>'+safe(a.name+' · '+reasonText(a.reason))+'</small>';
  out+='</section>';
 }return out+'</details>';
}
function activityPanel(activity,online,global=false,stale=false,ageSeconds=null){
 if(!activity)return '<p>'+safe(stale?t('Progress unavailable. Retrying…','Průběh není dostupný. Zkouším znovu…'):t('Waiting for processing data.','Čekám na údaje o zpracování.'))+'</p>';
 const n=new Intl.NumberFormat(lang(),{minimumFractionDigits:2,maximumFractionDigits:2});
 let html='<h4>'+safe(t('Video progress','Průběh převodu'))+'</h4>';
 const videos=activity.videos||[];
 if(stale){
  const age=ageSeconds===null?'':t(' · '+ageSeconds+' s ago',' · před '+ageSeconds+' s');
  html+='<p class="activity-stale">'+safe(t('Last known progress · read only','Poslední známý průběh · pouze pro čtení')+age)+'</p>';
 }else if(!videos.length)html+='<p>'+safe(online?t('No video currently reporting progress.','Právě žádné video nehlásí průběh.'):t('Immich reports no active videos for this computer.','Immich pro tento počítač nehlásí žádné aktivní převody.'))+'</p>';
 for(const v of videos){
  html+='<div class="video-progress"><b>'+safe(v.name)+'</b>';
  if(v.duration>0){
   const ratio=Math.min(1,Math.max(0,v.position/v.duration));
   html+='<span>'+Math.floor(100*ratio)+' % · '+clockTime(v.position)+' / '+clockTime(v.duration)+'</span><progress aria-label="'+safe(v.name)+'" max="1" value="'+ratio+'"></progress>';
  }else html+='<span>'+clockTime(v.position)+' · '+safe(t('Duration unknown','Délka neznámá'))+'</span>';
  const passed=v.elapsed==null?'—':clockTime(v.elapsed),left=v.eta==null?'—':clockTime(Math.ceil(v.eta));
  html+='<small>'+safe(t('Elapsed','Uplynulo')+' '+passed+(stale?'':' · '+t('Est. remaining','Zbývá asi')+' '+left))+'</small>';
  if(global)html+='<small>'+safe(v.peer==='@local'?'Raspberry Pi':hostLabel(v.peer))+'</small>';
  html+=originalPath(v);
  if(!stale&&v.canSkip)html+=btn('skipVideo',v.skipping?t('Skipping…','Přeskakuji…'):t('Skip video','Přeskočit video'),'secondary',idAttr(v.id)+(v.skipping?' disabled':''));
  html+='</div>';
 }
 if(global)return html+conversionHistory(activity.history||[]);
 html+='<table><caption>'+safe(t('Processing averages','Průměrná rychlost zpracování'))+'</caption><thead><tr>'+
 [t('Window','Období'),t('Videos/min','Videa/min'),t('Realtime speed','Rychlost vůči přehrávání')].map(v=>'<th scope="col">'+safe(v)+'</th>').join('')+'</tr></thead><tbody>';
 for(const m of [1,5,10,30,60]){
  const r=activity.averages?.find(item=>item.minutes===m);
  html+='<tr><th scope="row">'+m+' min</th><td>'+(r?n.format(r.per_min):'—')+'</td><td>'+(r?n.format(r.realtime)+'×':'—')+'</td></tr>';
 }
 html+='</tbody></table>';
 if(!activity.averages?.length)html+='<p>'+safe(t('History starts with the first remote conversion.','Historie začíná prvním vzdáleným převodem.'))+'</p>';
 else if(activity.coverage<3600)html+='<p>'+safe(t('Available history','Dostupná historie'))+' '+clockTime(activity.coverage)+'</p>';
 return html+conversionHistory(activity.history||[]);
}
function updateActivity(panel,html){
 if(panel._rendered===html)return;
 const opened=panel.querySelector('.conversions')?.open;
 panel.innerHTML=html;panel._rendered=html;
 if(opened&&panel.querySelector('.conversions'))panel.querySelector('.conversions').open=true;
}
// Cache only within this rendered card. Unpairing, editing or switching pages
// cannot make progress from a previous computer appear under a different name.
function progressSnapshot(panel,activity,stale,now=Date.now()){
 const hasList=Array.isArray(activity?.videos);
 if(hasList&&!stale&&!activity.stale){
  panel._snapshot={activity,at:now};
  return {activity,stale:false,age:null};
 }
 // A server-side fallback is already old. Never extend its lifetime on refresh.
 if(!panel._snapshot&&hasList)panel._snapshot={activity,at:now,unknownAge:true};
 const previous=panel._snapshot;
 if(!previous||now-previous.at>=45000)return {activity:null,stale:true,age:null};
 return {activity:previous.activity,stale:true,age:previous.unknownAge?null:Math.max(0,Math.floor((now-previous.at)/1000))};
}
function paintProgress(panel,activity,online,global,stale){
 const result=progressSnapshot(panel,activity,stale);
 updateActivity(panel,activityPanel(result.activity,online,global,result.stale,result.age));
}
function paintPeers(values,missing){
 for(const panel of document.querySelectorAll('[data-live]')){
  const s=values[panel.dataset.live]||{state:missing};
  const display=peerDisplay(s,model.peers[panel.dataset.live]);
  panel.dataset.connection=s.state;
  panel.dataset.ready=display.available?'yes':'no';
  const detail=panel.nextElementSibling;
  if(detail?.hasAttribute("data-activity")){
   const note=detail.querySelector('[data-diagnostics]');
   if(note.textContent!==display.diagnostics)note.textContent=display.diagnostics;
   paintProgress(detail.querySelector('[data-progress]'),s.activity,display.online,false,s.activityStale);
  }
  for(const field of panel.querySelectorAll('[data-metric]')){
   const text=display[field.dataset.metric];if(field.textContent!==text)field.textContent=text;
  }
 }
}
async function refreshPeers(){
 const generation=refreshGeneration;
 if(peerRefreshPending===generation||document.hidden||!model)return;
 const page=section, config=model;
 const current=()=>section===page&&model===config&&refreshGeneration===generation;
 if(section==='overview'){
  peerRefreshPending=generation;
  try{await refreshOverview();}finally{if(peerRefreshPending===generation)peerRefreshPending=null;}
  return;
 }
 const globals=[...document.querySelectorAll('[data-global]')];
 if(section!=='pairing'&&!globals.length)return;
 peerRefreshPending=generation;
 try{
  const response=await fetch(globals.length?'api/conversions':'api/live',{cache:'no-store',signal:AbortSignal.timeout(5000)});
  if(!response.ok)throw Error('network');
  const readings=await response.json();
  if(!current())return;
  showOnline(true);
  if(globals.length){for(const p of globals)paintProgress(p,readings[p.dataset.global],true,true,false);}
  else paintPeers(readings,'checking');
 }catch{
  if(!current())return;
  showOnline(false);
  if(globals.length){for(const p of globals)paintProgress(p,null,false,true,true);}
  else paintPeers({},'stale');
 }finally{if(peerRefreshPending===generation)peerRefreshPending=null;}
}
let peerRefreshTimer;
function startRefresh(seconds=3){
 // A late response from a previous page must not overwrite newly paired devices.
 refreshGeneration++;
 clearInterval(peerRefreshTimer);
 const interval=Number(seconds);
 peerRefreshTimer=setInterval(refreshPeers,([3,5,10,15,30].includes(interval)?interval:3)*1000);
}
startRefresh();
document.addEventListener('visibilitychange',refreshPeers);
