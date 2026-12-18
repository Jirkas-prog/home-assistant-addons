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
 let html='<div class="key-panel"><div class="policy-switch"><b>'+safe(t('Allow changes to the video queue and machine learning URLs','Povolit změny fronty videí a adres strojového učení'))+'</b>'+sw('queueWrites',id,row.queueWrites,t('Allow changes to Immich','Povolit změny v Immichu'))+'</div>';
 html+='<p>'+safe(t('AI routing also requires confirmation in AI tasks. Restore the original URLs there before disconnecting the key.','Směrování AI vyžaduje samostatné potvrzení v sekci AI úlohy. Před odpojením klíče tam obnov původní adresy.'))+'</p>';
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
 let out=head(names().pairing,t('Select a device to check its status, adjust capacity or see active jobs.','Vyber zařízení pro kontrolu stavu, nastavení limitu a zobrazení úloh.'),
  peerEditor===null?btn('newPeer',t('Pair computer','Spárovat počítač'),'primary'):'');
 if(peerEditor===null)return out+fleetCards()+companionGuide();
 if(peerEditor!==null){
 const p=model.peers[peerEditor];
 out+='<article class="card editor"><div class="detail"><h3>'+safe(p?t('Edit computer','Upravit počítač'):t('Pair a computer','Spárovat počítač'))+'</h3><p>'+safe(t('Copy the pairing code from the Windows app. On Linux run sudo immich-expander pair. On macOS run python3 expander_macos.py pair.','Zkopíruj párovací kód z aplikace pro Windows. V Linuxu spusť sudo immich-expander pair. V macOS spusť python3 expander_macos.py pair.'))+'</p>'+
 field(t('Computer name','Název počítače'),'<input id="p-name" maxlength="64" autocomplete="off" value="'+safe(p?.name)+'">')+
 field(t('Maximum simultaneous videos','Maximum současných videí'),'<input id="p-limit" type="number" min="1" max="8" value="'+(p?.limit??1)+'">')+
 field(p?t('New pairing code (optional)','Nový párovací údaj (volitelné)'):t('Pairing code','Párovací údaj'),'<input id="p-code" maxlength="512" type="password" autocomplete="off" spellcheck="false">')+
 field(t('Or load a pairing code from a file','Nebo načíst párovací údaj ze souboru'),'<input type="file" id="p-file" accept=".txt,text/plain">')+
 '<div class="actions">'+btn('savePeer',p?t('Save computer','Uložit počítač'):t('Pair computer','Spárovat počítač'),'primary')+btn('cancelPeer',t('Cancel','Zrušit'))+'</div></div></article>';
 }
 return out;
}
function routeDetail(row){
 const slug=row.slug,at=idAttr(slug),last=row.last;
 const selected=last?.engine==='Notebook'?(last.peer_name||t('Computer','Počítač')):last?.engine==='Raspberry'?'Raspberry Pi':'—';
 let body='<section class="work-rules" data-rules="'+safe(slug)+'">'+ruleEditor(row)+'</section>';
 if(row.installed){
  body+='<h3>'+safe(t('Immich queue and API access','Fronta Immichu a přístup přes API'))+'</h3>';
  const sync=row.queueSync||{};
  if(sync.status==='error')body+='<p class="queue-notice">'+safe(t('Sync failed','Synchronizace selhala')+' · '+sync.error)+'</p>';
  if(sync.status==='pending')body+='<p>'+safe(t('Checking the queue limit…','Ověřuji limit fronty…'))+'</p>';
  body+=keyPanel(row);
  body+='<div class="actions">'+btn('reloadLimits',t('Refresh status','Obnovit stav'),'',at)+'</div>';
 }
 body+=stats([[t('Last reported encoder','Poslední hlášení kodéru'),selected],[t('Report time','Čas hlášení'),dt(last?.at)]]);
 if(last?.attempts?.length)body+='<details><summary>'+safe(t('Last fallback attempts','Poslední náhradní pokusy'))+'</summary>'+last.attempts.map(x=>'<div class="event"><span>'+safe(x.name)+'</span><span>'+safe(attemptText(x))+'</span></div>').join('')+'</details>';
 body+='<details><summary>'+safe(t('Connect Immich','Připojit Immich'))+'</summary><ol><li>'+safe(t('Pair a computer, add it to the order and save the rules.','Spáruj počítač, přidej ho do pořadí a ulož pravidla.'))+'</li><li>'+safe(t('In the Immich add-on, record the previous FFMPEG_PATH and set env_vars → FFMPEG_PATH to /config/video-tunnel/route.py. Save and restart only Immich after active encodes finish.','V doplňku Immich si poznamenej původní FFMPEG_PATH a pod env_vars nastav FFMPEG_PATH na /config/video-tunnel/route.py. Po dokončení rozběhnutých převodů ulož konfiguraci a restartuj Immich.'))+'</li><li>'+safe(t('Enable the computer in Load distribution and save the rules.','V Rozdělení zátěže zapni počítač a ulož pravidla.'))+'</li></ol></details>';
 if(row.installed)body+='<details><summary>'+safe(t('Remove tunnel from this installation','Odebrat tunel z této instalace'))+'</summary><p>'+safe(t('Leave only Raspberry Pi enabled, save the rules and wait for active conversions to finish. Restore the original FFMPEG_PATH, then restart Immich. Your paired computers stay available for other tasks.','Nech zapnuté jen Raspberry Pi, ulož pravidla a počkej na dokončení převodů. Obnov původní FFMPEG_PATH a pak restartuj Immich. Spárované počítače zůstanou dostupné pro další úlohy.'))+'</p><label><input type="checkbox" class="restored"> '+safe(t('I restored the configuration and restarted Immich.','Obnovil jsem konfiguraci a restartoval Immich.'))+'</label><div class="actions">'+btn('remove',t('Remove tunnel files','Odebrat soubory tunelu'),'danger',at+(row.enabled?' disabled':''))+'</div></details>';
 return body;
}
function routing(){
 let out=head(names().routing,t('Choose which devices can encode videos and in what order.','Vyber, která zařízení smějí kódovat videa a v jakém pořadí.'));
 if(!model.encoders.length)return out+'<div class="empty">'+safe(t('No Immich add-on configuration found.','Konfigurace doplňku Immich nebyla nalezena.'))+'</div>';
 for(const r of model.encoders){
 const status=r.issue?t('Configuration needs attention','Zkontroluj konfiguraci'):modeName(rulePlan(r).mode);
 out+=card(r.slug,t('Video encoding','Kódování videí'),status+' · '+r.slug,'video','','',()=>routeDetail(r));
 }return out;
}
function pairError(code){
 if(code==='queuePermissions')return t('Select exactly adminConfig.read and adminConfig.update.','Vyber přesně adminConfig.read a adminConfig.update.');
 return ({queueConnectFailed:t('Could not read the Immich configuration. Check the internal port and API permissions.','Konfiguraci Immichu se nepodařilo načíst. Ověř vnitřní port a oprávnění klíče.'),queueRestoreFailed:t('Could not restore the queue limit. Check the connection and try again.','Původní limit fronty se nepodařilo obnovit. Ověř spojení a opakuj akci.'),peerName:t('Enter a computer name (1–64 characters).','Zadej název počítače (1–64 znaků).'),peerDuplicate:t('This address is already paired. Edit the existing computer to update its key.','Adresa už je spárovaná. Nový klíč ulož úpravou existujícího počítače.'),peerInUse:t('Remove this computer from its assigned tasks and save before unpairing.','Nejdřív počítač odeber z přiřazených úloh a ulož pořadí.'),routingInvalid:t('Check device assignments and limits. Enable at least one encoder.','Zkontroluj přiřazení a limity zařízení. Zapni alespoň jeden kodér.')})[code]||message(code);
}
async function pairingClick(b,a,id,article){
 if(['keyWizard','keyGenerate','keyImport','keyCancel'].includes(a)){
  if(a==='keyCancel')keyWizard.delete(id);
  else keyWizard.set(id,{keyWizard:'choose',keyGenerate:'generate',keyImport:'import'}[a]);
  render();return true;
 }
 if(a==='queueWrites'||a==='generateKey'){
  pending=true;b.disabled=true;
  try{
   const row=model.encoders.find(v=>v.slug===id);
   const data=a==='queueWrites'?{action:a,slug:id,enabled:!row.queueWrites}:{
    action:a,slug:id,port:article.querySelector('.api-port').valueAsNumber,email:article.querySelector('.api-email').value.trim(),password:article.querySelector('.api-password').value};
   const result=await post(data);
   if(a==='generateKey')keyWizard.delete(id);
   await load(); render();
   toast(result.message==='queueOldKey'?t('New key verified. Revoke the old key in Immich.','Nový klíč ověřen. Starý klíč zruš v Immichu.'):a==='generateKey'?t('Restricted key verified and saved.','Omezený klíč ověřen a uložen.'):message('saved'));
  }catch(err){toast(err.message==='queueLoginFailed'?t('Immich sign-in failed. Check the port and administrator credentials, or import a key.','Přihlášení do Immichu selhalo. Zkontroluj port a údaje správce nebo vlož klíč.'):pairError(err.message));}
  finally{pending=false;b.disabled=false;const password=article.querySelector('.api-password');if(password)password.value='';}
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
 if(['resetRule','routeUp','routeDown','routeDrop','routeAdd','ruleMove','ruleToggle',
     'ruleEdit','ruleApply','ruleClose','ruleHelp'].includes(a)){editRule(b,a);return true;}
 if(a==='reloadLimits'){await load();render();return true;}
 if(!['newPeer','editPeer','cancelPeer','savePeer','forgetPeer','probePeer','samplePeer','setDrain','routeSave','saveLocal','savePeerLimit','setLocalAdmission','connectQueue','disconnectQueue'].includes(a))return false;
 if((a==='editPeer'&&section==='device')||(a==='newPeer'&&section==='guide'))navigate('pairing');
 if(['newPeer','editPeer','cancelPeer'].includes(a)){peerEditor=a==='cancelPeer'?null:a==='editPeer'?id:'';render();$('#p-name')?.focus();return true;}
 pending=true;b.disabled=true;
 try{
 let data;
 if(a==='savePeer'){
 const name=$('#p-name').value.trim(), file=$('#p-file').files[0];
 if(file && file.size>512)throw Error('pairCode');
 if(file && $('#p-code').value.trim())throw Error('invalid');
 const code=file?(await file.text()).trim():$('#p-code').value.trim();
 data=peerEditor&&!code?{action:'renamePeer',id:peerEditor,name}:{action:'pair',id:peerEditor,name,code};
 data.limit=$('#p-limit').valueAsNumber;
 }else if(a==='connectQueue'||a==='disconnectQueue'){
 data={action:a,slug:id};
 if(a==='connectQueue'){
 data.port=article.querySelector('.api-port').valueAsNumber;
 data.key=article.querySelector('.api-key').value.trim();
 }
 }else if(a==='savePeerLimit'){
 const input=article.querySelector('.peer-limit');
 if(!input.reportValidity()||!Number.isInteger(input.valueAsNumber))throw Error('invalid');
 data={action:'renamePeer',id,name:model.peers[id].name,limit:input.valueAsNumber};
 }else if(a==='setDrain'){
 data={action:a,id,drain:!model.peers[id].drain};
 }else if(a==='forgetPeer'||a==='probePeer'||a==='samplePeer'){
 if(a==='forgetPeer'){if(assignedTo(id).length)throw Error('peerInUse');if(!confirm(t('Unpair this computer?','Zrušit párování počítače?')))return true;}
 data={action:a,id};
 }else{
 const row=model.encoders.find(x=>x.slug===id);
 data=a==='routeSave'?routingRequest(row,drafts.get(id)||rulePlan(row)):
  {action:'routing',slug:id,order:row.order,enabled:row.enabled};
 if(a==='saveLocal'){
  const input=article.querySelector('.local-limit');
  if(!input.reportValidity()||!Number.isInteger(input.valueAsNumber))throw Error('invalid');
  data.localLimit=input.valueAsNumber;
 }
 if(a==='setLocalAdmission')data.localLimit=Number(b.dataset.limit);
 }
 const result=await post(data);
 if(data.localLimit===0)rememberLocalLimit(id,model.encoders.find(row=>row.slug===id).localLimit);
 if(a==='connectQueue')keyWizard.delete(id);
 if(a==='savePeer')peerEditor=null;
 if(a==='routeSave')drafts.delete(id);
 const check={sampleOK:t('Test video returned and all 12 frames decoded.','Testovací video se vrátilo a všech 12 snímků se podařilo dekódovat.'),sampleEncodeFailed:t('Test video encoding failed.','Převod testovacího videa selhal.'),sampleDecodeFailed:t('Could not decode the returned test video.','Vrácené testovací video se nepodařilo dekódovat.')};
 await load();
 if(a==='forgetPeer')navigate('pairing');else render();
 const warnings=result.warnings||[];
 toast(warnings.length?warnings.map(w=>w.slug+' · '+warningText(w)).join(' / '):check[result.message]||message(result.message||'saved',result));
 }catch(err){
  if(a==='savePeer'&&err.message==='pairCode'){
   $('#p-code').value='';$('#p-file').value='';$('#p-code').focus();
  }
  toast(pairError(err.message));
 }finally{
  const key=a==='connectQueue'&&article.querySelector('.api-key');
  if(key)key.value='';
  pending=false;b.disabled=false;
 }
 return true;
}
let refreshGeneration=0,peerRefreshPending=null;
const connectionLabel=state=>({
 connected:t('Connected','Připojeno'),offline:t('Unreachable','Nedostupný'),
 checking:t('Checking…','Ověřuji…'),unsupported:t('Incompatible client','Nekompatibilní klient'),
 unverified:t('Verification failed','Ověření selhalo'),stale:t('No recent data','Bez aktuálních dat')
})[state]||t('No recent data','Bez aktuálních dat');

// The signed stream count and the client job count describe the same slots.
// Either can arrive first, including when a full client reports ready=false.
function peerOccupancy(s){
 if(s?.state!=='connected'||s.healthy===false)return null;
 const counters=[s.jobs,s.streams].filter(n=>Number.isSafeInteger(n)&&n>=0);
 return counters.length?Math.max(...counters):null;
}
function peerDisplay(s={},peer={}){
 const online=s.state==='connected'&&s.healthy!==false;
 const limit=peer.limit??1;
 const current=peerOccupancy(s);
 const local=Number.isInteger(s.localJobs)?s.localJobs:!s.activityStale&&Array.isArray(s.activity?.videos)?s.activity.videos.length:null;
 const count=current??local;
 const full=online&&count!=null&&count>=limit;
 const available=online&&!!s.ready&&!full&&!s.localDrain&&!s.remoteDrain&&!peer.drain;
 let ready='—';
 if(online&&(s.localDrain||s.remoteDrain)){
  ready=count?t('Finishing jobs','Dokončuje převody'):t('Paused','Pozastaveno');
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
  count,direct:current!==null,jobs:count===null?'—':count+' / '+limit,send:rate(s.send),receive:rate(s.receive),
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
 const labels={
  Done:['Completed','Dokončeno'],Skipped:['Skipped','Přeskočeno'],Cancelled:['Cancelled','Zrušeno'],
  LocalCodec:['Local codec or options','Místní kodek nebo parametry'],
  WaitTimeout:['Timed out waiting for an encoder','Vypršela doba čekání na kodér'],
  SourceMissing:['Original video missing from its folder','Ve složce chybí původní video'],
  SourceUnavailable:['Cannot access the original video or its folder','Původní video nebo jeho složka nejsou dostupné'],
  DestinationUnavailable:['Cannot access the output folder','Cílová složka není dostupná'],
  ClientMissing:['Transfer client missing in Immich','V Immichu chybí klient pro přenos videa'],
  LocalEncoderMissing:['Local FFmpeg missing in Immich','V Immichu chybí místní FFmpeg'],
  FileNotFoundError:['A required file was not found','Požadovaný soubor nebyl nalezen'],
  AtCapacity:['All slots are busy','Všechna místa jsou obsazená'],
  SoloBusy:['Another encoder is working in the lower group','Ve spodní skupině pracuje jiný kodér'],
  OutageOnly:['Standby starts only when all parallel encoders are unavailable','Záloha se zapojí až při nedostupnosti celé horní skupiny'],
  Offline:['Computer unreachable','Počítač je nedostupný'],
  Draining:['New jobs are paused','Příjem nových úloh je pozastavený'],
  Retrying:['Waiting to retry the connection','Čeká na další pokus o spojení'],
  NotAccepting:['Encoder is not accepting new jobs','Kodér nepřijímá nové úlohy'],
  Unsupported:['Unsupported format or encoding options','Nepodporovaný formát nebo parametry kódování'],
  AuthenticationFailed:['Pairing could not be verified','Párování se nepodařilo ověřit'],
  ConnectionLost:['Connection interrupted','Spojení bylo přerušeno'],
  TransferStalled:['Video encoding stalled','Kódování videa se zastavilo'],
  RecoveryPriority:['Waiting up to 20 seconds for a stalled video to switch encoders','Až 20 sekund má přednost předání zaseknutého videa'],
  VerifyEncoder:['No progress. Checking whether the encoder is paused.','Bez posunu. Hlídač ověřuje, zda kodér nemá pauzu.'],
  NeedAlternative:['No progress. Waiting for another compatible encoder.','Bez posunu. Hlídač čeká na jiný kompatibilní kodér.'],
  InvalidOutput:['The returned video failed validation','Výsledné video neprošlo kontrolou'],
  Disabled:['Offloading disabled','Offloading je vypnutý']
 };
 return Object.hasOwn(labels,value)?t(...labels[value]):value;
}
function attemptText(attempt){
 const diagnostics={
  ConnectionLost:['The transfer was interrupted','Přenos se přerušil'],
  TransferStalled:['No change in frames, video time or file activity','Snímky, čas videa ani čtení a zápis se neposouvaly'],
  Timeout:['The computer did not respond in time','Počítač neodpověděl včas'],
  Refused:['The computer refused the connection','Počítač odmítl spojení'],
  Authentication:['The computer rejected the pairing key','Počítač odmítl párovací klíč'],
  Capacity:['The encoder is at its limit','Kodér dosáhl svého limitu'],
  VaapiDevice:['FFmpeg could not access the VA-API device','FFmpeg nemá přístup k zařízení VA-API'],
  UnsupportedFormat:['Unsupported media format','Nepodporovaný formát média'],
  FilterFailed:['The FFmpeg filter failed','Selhal filtr FFmpegu'],
  InvalidInput:['FFmpeg could not decode the input','FFmpeg nedokázal přečíst vstupní video'],
  InputOutput:['Read or write error','Chyba při čtení nebo zápisu'],
  OutOfMemory:['Not enough memory','Nedostatek paměti'],
  EncoderInit:['Encoder initialization failed','Kodér se nepodařilo spustit'],
  EncoderFailed:['The encoder failed during conversion','Kodér během převodu selhal'],
  InvalidOutput:['The resulting video is invalid','Výsledné video je neplatné'],
  NoDiagnostic:['No detailed cause was reported','Přesná příčina není v hlášení']
 };
 const {reason,detail,tries}=attempt;
 const known=Object.hasOwn(diagnostics,detail)&&detail!==reason;
 const description=known?t(...diagnostics[detail]):!detail&&/^EncoderExit:-?\d+$/.test(reason)?t(...diagnostics.NoDiagnostic):'';
 return [reasonText(reason),description,tries===2?t('2 attempts','2 pokusy'):''].filter(Boolean).join(' · ');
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
  for(const a of item.attempts||[])out+='<small>'+safe([a.name,attemptText(a)].filter(Boolean).join(' · '))+'</small>';
  out+='</section>';
 }return out+'</details>';
}
function videoRows(activity,online,stale=false,ageSeconds=null){
 if(!activity)return '<p>'+safe(stale?t('Progress unavailable. Retrying…','Průběh není dostupný. Zkouším znovu…'):t('Waiting for processing data.','Čekám na údaje o zpracování.'))+'</p>';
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
  html+=originalPath(v);
  if(!stale&&v.canSkip)html+=btn('skipVideo',v.skipping?t('Skipping…','Přeskakuji…'):t('Skip video','Přeskočit video'),'secondary',idAttr(v.id)+(v.skipping?' disabled':''));
  html+='</div>';
 }
 return html;
}
function processingAverages(activity){
 if(!activity)return '';
 const n=new Intl.NumberFormat(lang(),{minimumFractionDigits:2,maximumFractionDigits:2});
 let html='<table><caption>'+safe(t('Processing averages','Průměrná rychlost zpracování'))+'</caption><thead><tr>'+
 [t('Window','Období'),t('Videos/min','Videa/min'),t('Realtime speed','Rychlost vůči přehrávání')].map(v=>'<th scope="col">'+safe(v)+'</th>').join('')+'</tr></thead><tbody>';
 for(const m of [1,5,10,30,60]){
  const r=activity.averages?.find(item=>item.minutes===m);
  html+='<tr><th scope="row">'+m+' min</th><td>'+(r?n.format(r.per_min):'—')+'</td><td>'+(r?n.format(r.realtime)+'×':'—')+'</td></tr>';
 }
 html+='</tbody></table>';
 if(!activity.averages?.length)html+='<p>'+safe(t('History starts with the first conversion.','Historie začíná prvním převodem.'))+'</p>';
 else if(activity.coverage<3600)html+='<p>'+safe(t('Available history','Dostupná historie'))+' '+clockTime(activity.coverage)+'</p>';
 return html;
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
function historyView(){
 let out=head(names().history,t('Recent conversions on all devices.','Poslední převody na všech zařízeních.'));
 const rows=model.encoders.filter(row=>row.installed);
 if(!rows.length)return out+jump('routing',t('Connect Immich','Připojit Immich'));
 for(const row of rows){
  if(rows.length>1)out+='<h3>'+safe(row.slug)+'</h3>';
  out+='<section class="video-activity" data-global="'+safe(row.slug)+'">'+safe(t('Loading…','Načítám…'))+'</section>';
 }
 return out;
}
function paintHistory(panel,reading){
 const rows=reading?.history;
 const stale=reading?.stale||!Array.isArray(rows);
 const first=!panel._rendered;
 if(stale){
  if(!panel.querySelector('.activity-stale'))panel.insertAdjacentHTML('afterbegin','<p class="activity-stale">'+safe(t('Waiting for current history…','Čekám na aktuální historii…'))+'</p>');
  return;
 }
 panel.querySelector('.activity-stale')?.remove();
 updateActivity(panel,conversionHistory(rows));
 if(first)panel.querySelector('details').open=true;
}
async function refreshPeers(){
 const generation=refreshGeneration;
 if(peerRefreshPending===generation||document.hidden||!model)return;
 const page=section, config=model;
 const current=()=>section===page&&model===config&&refreshGeneration===generation;
 peerRefreshPending=generation;
 try{
  if(['overview','offload','pairing'].includes(page))return await refreshOverview();
  if(page==='device')return await refreshDevice();
  if(page==='routing')return await refreshRules();
  if(page==='ai')return await refreshAi(current);
  if(page!=='history')return;
  const panels=[...document.querySelectorAll('[data-global]')];
  if(!panels.length)return;
  let readings=null;
  try{
   const response=await fetch('api/conversions',{cache:'no-store',signal:AbortSignal.timeout(6000)});
   if(response.ok)readings=await response.json();
  }catch{} // Keep the last history visible while reconnecting.
  if(!current())return;
  showOnline(!!readings);
  for(const panel of panels)paintHistory(panel,readings?.[panel.dataset.global]);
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
