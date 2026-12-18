'use strict';
const aiKeys=['clip','face','ocr'];
const aiName=key=>({
 clip:t('Smart search','Chytré vyhledávání'),
 face:t('Face detection','Detekce obličejů'),
 ocr:'OCR'
})[key];
const aiDescription=key=>({
 clip:t('CLIP analyzes image previews and search queries.','CLIP analyzuje náhledy snímků a vyhledávací dotazy.'),
 face:t('Detect faces on computers. Immich groups them into people on the server.','Počítače vyhledají tváře. Immich je na serveru seskupí do osob.'),
 ocr:t('Read text from image previews for full-text search.','Přečte text z náhledů pro vyhledávání ve snímcích.')
})[key];
Object.assign(icons,{
 clip:'M14 3a8 8 0 1 0 5 10M16 16l5.5 5.5M17 1l1.5 4.5L23 7l-4.5 1.5L17 13l-1.5-4.5L11 7l4.5-1.5Z',
 face:'M3 8V5a2 2 0 0 1 2-2h3m8 0h3a2 2 0 0 1 2 2v3M3 16v3a2 2 0 0 0 2 2h3m8 0h3a2 2 0 0 0 2-2v-3M8 9v1m8-1v1m-4-1v4h-1m-3 2q4 4 8 0',
 ocr:'M3 7V5a2 2 0 0 1 2-2h3m8 0h3a2 2 0 0 1 2 2v2M3 17v2a2 2 0 0 0 2 2h3m8 0h3a2 2 0 0 0 2-2v-2M7 10V8h10v2m-5-2v9m-3 0h6',
 aiNext:'M3 12h17m-6-6 6 6-6 6', aiBack:'M21 12H3l6-6 M3 12l6 6',
 aiUp:'m6 15 6-6 6 6',aiGrip:'M9 5h.2M9 12h.2M9 19h.2M15 5h.2M15 12h.2M15 19h.2',
 aiScreen:'M3 4h18v13H3z M12 17v4 M7 21h10',
 aiRemove:'M6 6l12 12M6 18 18 6',aiMinus:'M5 12h14',aiPlus:'M4 12h16M12 4v16'
});
const aiFmt=n=>Number.isFinite(n)?n.toLocaleString(lang(),{maximumFractionDigits:1}):'—';
const aiBadge=k=>`<span class="ai-badge ai-${k}">${icon(k)}</span>`;
const aiState={slug:'',key:'',value:null,stale:false,draft:null,original:null,drag:null,quick:null};
function aiMessage(code){
 const messages={
  aiSaved:t('AI rules saved.','Pravidla AI uložena.'),
  aiConnected:t('Immich is connected to AI offloading.','Immich je připojený k offloadingu AI.'),
  aiRestored:t('Original machine learning URLs restored.','Původní adresy strojového učení byly obnoveny.'),
  aiInvalid:t('Check the task limits and paired computers.','Zkontroluj limity úloh a spárované počítače.'),
  aiUnlinked:t('Connect an Immich API key in Encoding rules.','Připoj klíč API Immichu v Pravidlech kódování.'),
  aiConflict:t('Settings changed. Reload and verify the current settings before continuing.','Nastavení se změnilo. Obnov stránku a před pokračováním ověř aktuální stav.'),
  aiNoWorker:t('Enable at least one ready computer for AI processing.','Povol pro AI alespoň jeden připravený počítač.'),
  aiFailed:t('Could not verify the connection. Check Immich and its machine learning URLs.','Spojení se nepodařilo ověřit. Zkontroluj Immich a adresy strojového učení.'),
  aiReadOnly:t('Allow changes to Immich before linking or restoring its machine learning routes.','Před připojením nebo obnovením původních adres povol změny v Immichu.')
 };
 return Object.hasOwn(messages,code)?messages[code]:message(code);
}
function aiNavigate(key){
 aiState.drag=null;aiState.key=aiKeys.includes(key)?key:'';
 if(!model.encoders.some(row=>row.slug===aiState.slug)){
  aiState.slug=(model.encoders.find(row=>row.installed)||model.encoders[0])?.slug||'';
  aiState.value=null;aiState.stale=false;
 }
}
function aiCanLeave(){
 if(aiDirty()&&!confirm(t('Discard unsaved AI rules?','Zahodit neuložené změny pravidel AI?')))return false;
 aiClearDraft();return true;
}
function aiDirty(){
 return aiState.draft&&JSON.stringify(aiState.draft)!==aiState.original;
}
function aiClearDraft(){
 if(aiState.quick)$('#ai-quick')?.close();
 aiState.quick=null;aiState.draft=null;aiState.original=null;
}
function aiPlan(data){
 // Only allow user-editable fields to cross the write boundary.
 return Object.fromEntries(aiKeys.map(key=>{
  const task=data.tasks[key],parallel=[...task.parallel],backup=[...task.backup];
  const limits=Object.fromEntries([...parallel,...backup].map(id=>[id,task.limits[id]??1]));
  return [key,{enabled:task.enabled,parallel,backup,limits}];
 }));
}
function aiGraph(key,task){
 const points=task.series?.slice(-10);
 if(!points?.length||!points.every(n=>Number.isFinite(n)&&n>=0))
  return '<small class="ai-sampling">'+t('Waiting for measurements…','Čekám na měření…')+'</small>';
 const max=Math.max(1,...points),xy=points.map((n,i)=>[336-(points.length-1-i)*336/9,73-n/max*63]);
 let path='M'+xy[0].join(' ');
 for(let i=1;i<xy.length;i++){
  const [x,y]=xy[i-1],[u,v]=xy[i];
  path+=` C${x+12} ${y},${u-12} ${v},${u} ${v}`;
 }
 const label=t('Completed AI requests by minute','Dokončené AI požadavky po minutách')+' · '+points.map(aiFmt).join(' · ');
 return `<svg class="ai-trend" role="img" aria-label="${safe(label)}" viewBox="0 0 346 84" preserveAspectRatio="none">
 <title>${safe(label)}</title><defs><linearGradient id="ai-${key}-gradient" x1="0" x2="0" y1="0" y2="1"><stop stop-color="currentColor" stop-opacity=".21"/><stop offset="1" stop-color="currentColor" stop-opacity=".005"/></linearGradient></defs>
 <path d="M0 22H346M0 48H346M0 74H346" stroke="#fff" stroke-opacity=".065" stroke-width="1" stroke-dasharray="3 5"/>
 <path d="${path}L336 84H${xy[0][0]}Z" fill="url(#ai-${key}-gradient)" stroke="none"/>
 <path d="${path}" stroke-width="2.2" vector-effect="non-scaling-stroke"/>
 <circle cx="336" cy="${xy.at(-1)[1]}" r="6" stroke="none" fill="currentColor" opacity=".18"/><circle cx="336" cy="${xy.at(-1)[1]}" r="3" stroke="none" fill="currentColor"/></svg>`;
}
function aiBtn(action,label,cls='',attrs=''){
 return `<button type="button" class="${cls}" data-ai="${action}" ${attrs}>${label}</button>`;
}
function aiToggle(key,task){
 const label=t('Offload','Zpracovat na počítačích')+' · '+aiName(key);
 return aiBtn('toggle','','toggle',`data-key="${key}" role="switch" aria-label="${safe(label)}" aria-checked="${task.enabled}" ${aiState.stale?'disabled':''}`);
}
function aiMetric(key,task,connected){
 const label=!task.enabled?t('Local','Místně'):!connected?t('Saved rule','Uložené pravidlo'):
 !(task.parallel.length||task.backup.length)?t('Local','Místně'):t('Active','Aktivní')+' <b>'+aiFmt(task.active)+'</b>';
 const title=t('AI requests per minute','AI požadavky za minutu');
 return `<div class="ai-reading" title="${safe(title)}">${aiFmt(task.perMinute)} <span>${t('requests/min','požadavků/min')}</span></div>
 ${aiGraph(key,task)}<div class="ai-statline"><span><i></i>${label}</span><span>${t('Completed','Hotovo')} <b>${aiFmt(task.completed)}</b></span></div>`;
}
function aiCard(key,data){
 const task=data.tasks[key];
 return `<article class="ai-box ai-card ai-${key} ${task.enabled?'':'ai-muted'}">
 <div class="ai-top">${aiBtn('detail',aiBadge(key)+safe(aiName(key)),'ai-name',`data-key="${key}"`)}${aiToggle(key,task)}</div>
 <div data-ai-live="${key}">${aiMetric(key,task,data.enabled&&data.installed)}</div>
 ${aiBtn('detail',t('Task settings','Nastavit úlohu')+icon('aiNext'),'ai-foot',`data-key="${key}"`)}</article>`;
}
function aiStatus(peer,key,usage=peer){
 if(key&&peer.ready&&!peer.tasks?.includes(key))return t('Task disabled on PC','Úloha vypnutá na PC');
 const labels={
  ready:t('Ready','Připraveno'),offline:t('Offline','Nedostupné'),unsupported:t('Update client','Aktualizuj klienta'),
  paused:t('Paused','Pozastaveno'),busy:t('Busy','Vytíženo'),
  unavailable:t('ML unavailable','ML nedostupné')
 };
 if(peer.ready&&Number.isInteger(usage.effectiveLimit)){
  if(usage.effectiveLimit>0)return usage.active>=usage.effectiveLimit?labels.busy:labels.ready;
  if(!key)return usage.configuredLimit?t('No tasks allowed','Žádná povolená úloha'):t('Unassigned','Nezapojeno');
 }
 return Object.hasOwn(labels,peer.state)?labels[peer.state]:t('Checking…','Ověřuji…');
}
function aiComputer(peer,key,usage){
 return `<span class="ai-computer">${aiBadge('aiScreen')}<span><b dir="auto">${safe(peer.name)}</b><small>${aiStatus(peer,key,usage)}</small></span></span>`;
}
function aiCapacity(data,id,p,preview=false){
 const stats=preview?{}:p;
 const assigned=aiKeys.filter(k=>data.tasks[k].enabled&&aiRole(data.tasks[k],id)!=='off');
 const disabled=assigned.filter(k=>!p.tasks?.includes(k));
 // Derive the same limits for snapshots received during an add-on update.
 const sum=keys=>keys.reduce((total,k)=>total+(data.tasks[k].limits[id]??1),0);
 const configuredLimit=stats.configuredLimit??sum(assigned);
 const taskLimit=stats.taskLimit??sum(assigned.filter(k=>!disabled.includes(k)));
 const effectiveLimit=p.ready?(stats.effectiveLimit??Math.min(taskLimit,p.limit??0)):0;
 const active=Math.max(p.active??0,aiKeys.reduce((n,k)=>n+(p.byTask?.[k]??0),0));
 const reasons=[];
 if(configuredLimit>effectiveLimit){
  reasons.push(t('Task limits total','Součet limitů úloh')+' '+aiFmt(configuredLimit));
  if(!p.ready)reasons.push(aiStatus(p));
  else{
   if(taskLimit<configuredLimit)reasons.push(t('Disabled on PC','Na PC vypnuto')+' · '+disabled.map(aiName).join(', '));
   if(p.limit<taskLimit)reasons.push(t('Shared PC limit','Společný limit PC')+' '+aiFmt(p.limit));
  }
 }
 return {configuredLimit,effectiveLimit,active,reason:reasons.join(' · ')};
}
function aiDevices(data){
 const rows=Object.entries(data.peers);
 if(!rows.length)return `<div class="ai-box ai-empty">${t('Pair a trusted computer and enable AI processing in its client.','Spáruj důvěryhodný počítač a v jeho klientovi povol AI úlohy.')}</div>`;
 return `<div class="ai-box ai-table"><div class="ai-device ai-label"><span>${t('Device','Zařízení')}</span><span>${t('Active tasks','Aktivní úlohy')}</span><span>${t('Active / capacity','Aktivní / kapacita')}</span><span>${t('Response','Odezva')}</span></div>`+
 rows.map(([id,p])=>`<button type="button" class="ai-device" data-ai="quick" data-peer="${safe(id)}" aria-haspopup="dialog" title="${t('Edit AI limits','Upravit limity AI')}">${aiDeviceContent(data,id,p)}</button>`).join('')+'</div>';
}
function aiDeviceContent(data,id,p){
  const jobs=aiKeys.filter(k=>p.byTask?.[k]>0).map(k=>`<span class="ai-${k}">${icon(k)}${safe(k==='clip'?t('Search','Hledání'):k==='face'?t('Faces','Obličeje'):'OCR')} <b>${aiFmt(p.byTask[k])}</b></span>`).join('');
  const usage=aiCapacity(data,id,p),{active,effectiveLimit,reason}=usage;
  const slots=Number.isInteger(effectiveLimit)&&effectiveLimit>0&&effectiveLimit<=24?
   `<span class="ai-capacity" aria-hidden="true">${Array.from({length:effectiveLimit},(_,i)=>`<i class="${i<active?'ai-used':''}"></i>`).join('')}</span>`:'';
  return `${aiComputer(p,null,usage)}
   <span class="ai-tags">${jobs||'<small>'+t('None','Žádné')+'</small>'}</span>
   <span class="ai-occupied">${slots}<b>${aiFmt(active)} / ${aiFmt(effectiveLimit)}</b></span>
   <span class="ai-rtt">${Number.isFinite(p.ms)?aiFmt(p.ms)+' ms':'—'}</span>${icon('chevron')}
   ${reason?`<small class="ai-limit-note">${safe(reason)}</small>`:''}`;
}
function aiUpdateDevices(table,data){
 // Update the contents, keeping the button focused after a dialog closes.
 for(const row of table.querySelectorAll('[data-ai=quick]')){
  const id=row.dataset.peer;
  if(Object.hasOwn(data.peers,id))row.innerHTML=aiDeviceContent(data,id,data.peers[id]);
 }
}
function aiConnection(data){
 const restore=data.enabled;
 const problem=restore&&data.installed===false?'aiConflict':!data.linked?'aiUnlinked':!data.writable?'aiReadOnly':'';
 const title=restore?(data.installed===true?t('AI offloading connected','Offloading AI připojen'):data.installed===null?t('Verifying connection to Immich','Ověřuji připojení k Immichu'):t('Check machine learning URLs','Zkontroluj adresy strojového učení')):
 t('Connect Immich','Připojit Immich');
 const body=problem?aiMessage(problem):restore?
 t('Unassigned or unavailable tasks fall back to the original Immich ML service.','Nepřiřazené úlohy nebo úlohy bez dostupného počítače převezme původní ML služba Immichu.'):
 t('Immich will send image previews and search queries to the computers you select. Choose trusted devices only.','Immich bude vybraným počítačům posílat náhledy snímků a vyhledávací dotazy. Zvol jen důvěryhodná zařízení.');
 const action=problem&&problem!=='aiConflict'?jump('routing',t('Manage permissions','Správa oprávnění'),aiState.slug):
  aiBtn(restore?'restore':'connect',restore?t('Restore original URLs','Obnovit původní adresy'):t('Connect Immich','Připojit Immich'),restore?'':'primary',aiState.stale||problem?'disabled':'');
 return `<div class="ai-box ai-connect"><div><b>${safe(title)}</b><small>${safe(body)}</small></div>${action}</div>`;
}
function aiRole(task,id){
 return task.parallel.includes(id)?'parallel':task.backup.includes(id)?'backup':'off';
}
function aiGroup(data,key,task,role){
 const ordered=role==='off'?Object.keys(data.peers).filter(id=>aiRole(task,id)==='off'):task[role];
 const heading={
  parallel:t('Parallel processing','Paralelní zpracování'),
  backup:t('Backup computers','Záložní počítače'),
  off:t('Unassigned computers','Nezapojené počítače')
 };
 const labels={parallel:t('Parallel','Paralelně'),backup:t('Backup','Záloha'),off:t('Off','Vypnuto')};
 const desc={
  parallel:t('The first available computer with a free slot gets the next request.','Další požadavek dostane první dostupný počítač s volným místem.'),
  backup:t('Fallback order when the main computers cannot take a request.','Pořadí náhradníků, když hlavní počítače nemohou požadavek převzít.'),
  off:t('Choose a role to include a computer.','Počítač zapojíš výběrem jeho role.')
 };
 if(!ordered.length&&role==='off')return '';
 return `<section class="ai-box ai-group" data-group="${role}"><div class="ai-group-head"><h3>${icon(role==='parallel'?'ai':role==='backup'?'guards':'offload')}${heading[role]}<small>${ordered.length}</small></h3><small>${desc[role]}</small></div>`+
 (ordered.map((id,i)=>{
  const attrs=`data-peer="${safe(id)}"`,p=data.peers[id]||{name:id};
  const action=(a,ico,title,disabled)=>aiBtn(a,icon(ico),'',`${attrs} aria-label="${safe(title+' · '+p.name)}" ${disabled?'disabled':''}`);
  const disabled=p.ready&&Array.isArray(p.tasks)&&!p.tasks.includes(key),limit=task.limits[id]||1;
  const selector=`<select data-ai-mode ${attrs} aria-label="${safe(t('Role','Zapojení')+' · '+p.name)}">`+Object.entries(labels).map(([v,label])=>`<option value="${v}" ${v===role?'selected':''} ${disabled&&v!=='off'?'disabled':''}>${label}</option>`).join('')+'</select>';
  const step=role==='off'?'<span></span>':`<span class="ai-steps">${action('minus','aiMinus',t('Reduce limit','Snížit limit'),limit<=1)}<b>${limit}</b>${action('plus','aiPlus',t('Raise limit','Zvýšit limit'),limit>=8)}</span>`;
  return `<div class="ai-rank" data-rank="${safe(id)}" draggable="true">
   <span class="ai-handle">${icon('aiGrip')}${i+1}</span><span data-ai-device="${safe(id)}">${aiComputer(p,key)}</span>${step}${selector}
   <span class="ai-arrows">${role==='off'?'':action('up','aiUp',t('Move up','Posunout výš'),i===0)+action('down','chevron',t('Move down','Posunout níž'),i===ordered.length-1)}</span></div>`;
 }).join('')||`<p class="ai-placeholder">${t('Drag a computer here or change its role.','Přetáhni sem počítač nebo změň jeho roli.')}</p>`)+'</section>';
}
function aiDetail(data,key){
 const task=data.tasks[key],plan=aiState.draft?.[key]||task;
 return `<div class="ai-tabs" role="group" aria-label="${names().ai}">${aiKeys.map(k=>aiBtn('detail',icon(k)+safe(aiName(k)),'ai-'+k,`data-key="${k}" aria-pressed="${k===key}"`)).join('')}</div>
 <div class="ai-focus ai-${key}">${aiBadge(key)}<div><h3>${safe(aiName(key))}</h3><small>${safe(aiDescription(key))}</small></div>${aiToggle(key,plan)}</div>
 <div class="ai-columns"><div class="ai-order">${['parallel','backup','off'].map(role=>aiGroup(data,key,plan,role)).join('')}
 <div class="ai-box ai-local">${icon('chip')}<div><b>${t('Original Immich ML service','Původní ML služba Immichu')}</b><small>${t('Always the last fallback. Switching off offloading sends this task to the original service.','Vždy poslední záloha. Po vypnutí offloadingu převezme tuto úlohu původní služba.')}</small></div></div>
 <small>${t('Drag computers or use the arrows to change their priority. The − and + buttons adjust the limit for this task. The computer also applies its own shared limit.','Pořadí upravíš tažením nebo šipkami. Pomocí − a + měníš limit pro tuto úlohu. Počítač navíc uplatní vlastní společný limit.')}</small></div>
 <aside class="ai-box ai-summary ai-${key}"><h3>${t('Task activity','Stav úlohy')}</h3>
 <div data-ai-live="${key}">${aiMetric(key,task,data.enabled&&data.installed)}</div>
 <small>${t('Failed attempts','Neúspěšné pokusy')} <b data-ai-failed>${aiFmt(task.failed)}</b></small></aside></div>
 <div class="ai-actions" ${aiState.draft?'':'hidden'}><b>${t('Unsaved changes','Neuložené změny')}</b>${aiBtn('discard',t('Discard','Zahodit'))}${aiBtn('save',t('Save rules','Uložit pravidla'),'primary',aiState.stale?'disabled':'')}</div>`;
}
function aiBody(){
 const {value:data,key}=aiState;
 if(!data)return aiState.stale?aiBtn('retry',t('Retry','Zkusit znovu')):`<p role="status">${t('Checking AI services…','Ověřuji AI služby…')}</p>`;
 if(key)return aiDetail(data,key);
 return `<div class="ai-cards">${aiKeys.map(k=>aiCard(k,data)).join('')}</div>
 <div class="ai-sub"><h3>${t('Device usage','Vytížení zařízení')} <small>${Object.keys(data.peers).length}</small></h3>${jump('help',t('How to set up AI','Jak nastavit AI'),'help-ai')}</div>
 ${Object.keys(data.peers).length?'<small class="ai-edit-hint">'+t('Select a computer to edit its AI limits.','Kliknutím na počítač upravíš jeho limity AI.')+'</small>':''}
 <div data-ai-table>${aiDevices(data)}</div>
 <small class="ai-caption">${t('Counts only requests processed on paired computers since Expander started. Task switches control remote processing.','Údaje zahrnují jen požadavky na spárovaných počítačích od spuštění Expanderu. Přepínače ovládají vzdálené zpracování.')}</small>`;
}
function aiPage(){
 if(!aiState.slug)aiNavigate(aiState.key);
 if(!aiState.slug)return head(t('AI offloading','Offloading AI'),t('No Immich installation found.','Nebyla nalezena instalace Immichu.'),jump('guide',names().guide));
 const picker=model.encoders.length>1?field(t('Installation','Instalace'),'<select id="ai-installation">'+model.encoders.map(row=>`<option ${row.slug===aiState.slug?'selected':''} value="${safe(row.slug)}">${safe(row.slug)}</option>`).join('')+'</select>'):'';
 return `<section id="ai-panel">${picker}${aiState.key?aiBtn('back',icon('aiBack')+t('All AI tasks','Všechny AI úlohy'),'ai-back'):''}
 <div class="ai-heading"><div><h2 tabindex="-1">${t('AI offloading','Offloading AI')}</h2><small>${t('Requests processed in the last 10 minutes.','Zpracované požadavky za posledních 10 minut.')}</small></div>
 ${jump('pairing',t('Manage devices','Spravovat zařízení'),'','primary')}</div>
 <p id="ai-progress" role="status" hidden>${t('Saving and verifying settings…','Ukládám a ověřuji nastavení…')}</p>
 <p id="ai-stale" role="alert" ${aiState.stale?'':'hidden'}>${t('Connection interrupted. The last known measurements are shown.','Spojení přerušeno. Zobrazuji poslední známá měření.')}</p>
 <div id="ai-link">${aiState.value&&!aiState.key?aiConnection(aiState.value):''}</div><div id="ai-body">${aiBody()}</div><dialog id="ai-quick" aria-labelledby="ai-quick-title"></dialog></section>`;
}
function aiPaint(force=false){
 const panel=$('#ai-panel'),{value:data,key,stale}=aiState;
 if(!panel)return;
 $('#ai-stale').hidden=!stale;
 if(aiState.quick)aiQuickUpdate();
 if(force||!data){
  updateActivity($('#ai-link'),data&&!key?aiConnection(data):'');
  $('#ai-body').innerHTML=aiBody();
  return;
 }
 for(const item of panel.querySelectorAll('[data-ai-live]')){
  item.innerHTML=aiMetric(item.dataset.aiLive,data.tasks[item.dataset.aiLive],data.enabled&&data.installed);
 }
 if(!key){
  updateActivity($('#ai-link'),aiConnection(data));
  aiUpdateDevices($('#ai-panel [data-ai-table]'),data);
 }else{
  $('[data-ai-failed]').textContent=aiFmt(data.tasks[key].failed);
  for(const item of panel.querySelectorAll('[data-ai-device]')){
   const p=data.peers[item.dataset.aiDevice];
   if(p)item.innerHTML=aiComputer(p,key);
  }
 }
}
async function aiGet(slug){
 const response=await fetch('api/ai?slug='+encodeURIComponent(slug),{cache:'no-store',signal:AbortSignal.timeout(12000)});
 if(!response.ok)throw Error(response.status===403?'sessionExpired':'network');
 const data=await response.json();
 if(!data?.peers||!aiKeys.every(k=>Array.isArray(data.tasks?.[k]?.parallel)&&Array.isArray(data.tasks[k].backup)))throw Error('aiFailed');
 return data;
}
let aiRevision=0;
async function refreshAi(current){
 const slug=aiState.slug;
 if(!slug||pending||aiState.drag!==null)return;
 const revision=++aiRevision;
 const fresh=()=>!pending&&current()&&revision===aiRevision&&slug===aiState.slug;
 try{
  const data=await aiGet(slug);
  if(!fresh()||aiState.drag!==null)return;
  const old=aiState.value;
  const changed=!old||aiState.stale||(!aiState.draft&&(
    JSON.stringify(aiPlan(old))!==JSON.stringify(aiPlan(data))||
    Object.keys(old.peers).join()!==Object.keys(data.peers).join()||
    Object.entries(data.peers).some(([id,p])=>old.peers[id]?.ready!==p.ready||old.peers[id]?.tasks?.join()!==p.tasks?.join())
  ));
  aiState.value=data;aiState.stale=false;showOnline(true);aiPaint(changed);
 }catch{
  if(!fresh()||aiState.drag!==null)return;
  aiState.stale=true;showOnline(false);aiPaint(true);
 }
}
function aiMove(task,id,role,before=null){
 const old=aiRole(task,id);
 if(old!=='off')task[old].splice(task[old].indexOf(id),1);
 if(role==='off'){delete task.limits[id];return;}
 const index=task[role].indexOf(before);
 task[role].splice(index<0?task[role].length:index,0,id);
 task.limits[id]??=1;
}
function aiEdit(){
 if(!aiState.draft){
  aiState.draft=aiPlan(aiState.value);
  aiState.original=JSON.stringify(aiState.draft);
 }
 return aiState.draft[aiState.key];
}
function aiSetRole(id,role,before){
 const p=aiState.value.peers[id];
 if(p?.ready&&role!=='off'&&!p.tasks?.includes(aiState.key)){
  toast(t('First enable this task in the computer client.','Nejdřív povol tuto úlohu v klientovi na počítači.'));
 }else aiMove(aiEdit(),id,role,before);
 aiPaint(true);
}
function aiEnter(key){
 if(!aiCanLeave())return;
 aiState.key=key;
 history.replaceState(null,'','#ai'+(key?'/'+key:''));
 $('#ai-panel').outerHTML=aiPage();
 $('#ai-panel h2').focus({preventScroll:true});window.scrollTo(0,0);
}
function aiQuickRows(id,peer,tasks){
 return aiKeys.map(key=>{
  const task=tasks[key],role=aiRole(task,id),limit=task.limits[id]??1;
  const state=[role==='off'?t('Not assigned','Nezapojeno'):role==='parallel'?t('Parallel','Paralelně'):t('Backup','Záloha')];
  if(!task.enabled)state.push(t('Off for all devices','Globálně vypnuto'));
  if(peer.ready&&!peer.tasks?.includes(key))state.push(t('Disabled on PC','Na PC vypnuto'));
  const name=aiName(key);
  const control=(action,ico,label,disabled)=>aiBtn(action,icon(ico),'',
   `data-key="${key}" aria-label="${safe(label+' · '+name)}" title="${safe(label)}" ${disabled?'disabled':''}`);
  const actions=role==='off'?
   aiBtn('quickAdd',t('Add in parallel','Zapojit paralelně'),'ai-add',`data-key="${key}" aria-label="${safe(t('Add in parallel','Zapojit paralelně')+' · '+name)}"`):
   `<span class="ai-steps">${control('quickLess','aiMinus',t('Reduce limit','Snížit limit'),limit<=1)}<b>${aiFmt(limit)}</b>${control('quickMore','aiPlus',t('Raise limit','Zvýšit limit'),limit>=8)}</span>
    ${control('quickOff','aiRemove',t('Remove from task','Odebrat z úlohy'))}`;
  return `<div class="ai-quick-row ai-${key}"><span class="ai-quick-label">${aiBadge(key)}<span><b>${name}</b><small>${state.join(' · ')}</small></span></span>${actions}</div>`;
 }).join('');
}
function aiQuickSummary(id,peer,tasks){
 const {configuredLimit,effectiveLimit,reason}=aiCapacity({tasks},id,peer,true);
 const cell=(label,n)=>`<span><small>${label}</small><b>${aiFmt(n)}</b></span>`;
 const value=Math.min(8,Math.max(1,configuredLimit));
 return `<div class="ai-totals" role="status">${cell(t('Task limits total','Součet limitů úloh'),configuredLimit)}
  ${cell(t('Shared PC limit','Společný limit PC'),peer.limit||null)}
  ${cell(t('Usable capacity','Využitelná kapacita'),effectiveLimit)}</div>
  ${reason?`<small class="ai-reason">${safe(reason)}</small>`:''}
  <details><summary>${t('How to change the shared PC limit','Jak změnit společný limit PC')}</summary>
   <small>${t('Windows → AI offloading → Shared AI limit. The limit on each computer is 1–8 requests across all tasks.','Windows → Offloading AI → Společný limit AI. Na počítači nastavíš 1–8 souběžných požadavků pro všechny úlohy dohromady.')}</small>
   <small>Linux · <code>sudo immich-expander ai --max-ai ${value}</code></small>
   <small>macOS · <code>python3 expander_macos.py ai --max-ai ${value}</code></small></details>`;
}
function aiQuickUpdate(edit=false){
 const dialog=$('#ai-quick'),{quick,draft,value,original,stale}=aiState;
 if(!dialog||!quick)return;
 const {id}=quick,peer=value.peers[id];
 const conflict=!peer||JSON.stringify(aiPlan(value))!==original;
 const problem=conflict?t('Rules or paired computers changed. Cancel and reopen to load the latest settings.','Pravidla nebo počítače se změnily. Zruš úpravy a otevři aktuální nastavení znovu.'):
  stale?t('Waiting to reconnect before saving.','Před uložením čekám na obnovení spojení.'):quick.error||'';
 dialog.querySelector('[role=alert]').textContent=problem;
 dialog.querySelector('[data-ai=save]').disabled=!!(conflict||stale||!aiDirty());
 if(!peer)return;
 // Leave the focused stepper and expanded instructions in place on polling.
 const controls=dialog.querySelector('.ai-quick-rows');
 const status=JSON.stringify([peer.ready,peer.tasks]);
 if(edit||quick.status!==status){
  quick.status=status;
  controls.innerHTML=aiQuickRows(id,peer,draft);
 }
 const summary=dialog.querySelector('.ai-quick-summary');
 const html=aiQuickSummary(id,peer,draft);
 if(quick.preview!==html){
  const open=summary.querySelector('details')?.open;
  summary.innerHTML=html;quick.preview=html;
  if(open)summary.querySelector('details').open=true;
 }
}
function aiQuickOpen(id){
 const dialog=$('#ai-quick'),peer=aiState.value?.peers[id];
 if(!peer||!dialog||aiState.draft)return;
 aiEdit();aiState.quick={id};
 dialog.innerHTML=`<div class="ai-quick-head"><h3 id="ai-quick-title">${t('AI limits','Limity AI')} · <bdi>${safe(peer.name)}</bdi></h3>
  ${jump('device',t('Computer details','Detail počítače'),'peer-'+id,'ai-view')}</div>
  <small>${t('Only enabled tasks count towards capacity. Editing a limit leaves the global task switch unchanged.','Do součtu se počítají jen zapnuté úlohy. Změna limitu nepřepne úlohu pro ostatní počítače.')}</small>
  <div class="ai-quick-rows"></div><div class="ai-quick-summary"></div><small role="alert"></small>
  <div class="ai-quick-actions">${aiBtn('discard',t('Cancel','Zrušit'))}${aiBtn('save',t('Save limits','Uložit limity'),'primary')}</div>`;
 dialog.oncancel=e=>{e.preventDefault();if(!pending)aiCancelEdit();};
 aiQuickUpdate(true);dialog.showModal();
}
function aiCancelEdit(){
 const id=aiState.quick?.id;
 aiClearDraft();aiPaint(true);
 if(id)for(const button of document.querySelectorAll('[data-ai=quick]')){
  if(button.dataset.peer===id)button.focus({preventScroll:true});
 }
}
function aiQuickChange(action,key){
 const {quick,draft}=aiState;
 if(!quick||!aiKeys.includes(key))return;
 const {id}=quick,task=draft[key],role=aiRole(task,id);
 if(action==='quickAdd'&&role==='off')aiMove(task,id,'parallel');
 else if(action==='quickOff')aiMove(task,id,'off');
 else if(role!=='off')task.limits[id]=Math.min(8,Math.max(1,task.limits[id]+(action==='quickMore'?1:-1)));
 aiQuickUpdate(true);
 const next=action==='quickOff'?'quickAdd':action==='quickAdd'?'quickMore':action;
 const selector=button=>`#ai-quick [data-ai="${button}"][data-key="${key}"]:enabled`;
 ($(selector(next))||$(selector(next==='quickMore'?'quickLess':'quickMore')))?.focus({preventScroll:true});
}
async function aiClick(b){
 const {ai:action,peer:id,key}=b.dataset;
 if(action==='quick'){aiQuickOpen(id);return;}
 if(['quickMore','quickLess','quickAdd','quickOff'].includes(action)){aiQuickChange(action,key);return;}
 if(action==='retry'){await refreshAi(()=>section==='ai');return;}
 if(action==='detail'||action==='back'){aiEnter(action==='back'?'':key);return;}
 if(action==='discard'){aiCancelEdit();return;}
 if(['up','down','minus','plus'].includes(action)){
  const task=aiEdit(),role=aiRole(task,id);
  if(role==='off')return;
  if(action==='up'||action==='down'){
   const a=task[role],from=a.indexOf(id),to=from+(action==='up'?-1:1);
   if(to>=0&&to<a.length)[a[to],a[from]]=[a[from],a[to]];
  }else task.limits[id]=Math.min(8,Math.max(1,task.limits[id]+(action==='plus'?1:-1)));
  aiPaint(true);
  for(const item of document.querySelectorAll('#ai-panel button[data-peer]')){
   if(item.dataset.peer===id&&item.dataset.ai===action&&!item.disabled)item.focus({preventScroll:true});
  }
  return;
 }
 if(action==='toggle'&&aiState.draft){aiState.draft[key].enabled=!aiState.draft[key].enabled;aiPaint(true);return;}
 if(!['save','toggle','connect','restore'].includes(action)||aiState.stale)return;
 if(action==='connect'&&!confirm(t('Allow Expander to change the machine learning URLs in Immich? Paired computers selected in each rule will receive image previews and search queries. The original service stays available as a fallback.','Povolit Expanderu změnu adres strojového učení v Immichu? Počítače zvolené v pravidlech obdrží náhledy snímků a vyhledávací dotazy. Původní služba zůstane jako záloha.')))return;
 if(action==='restore'&&!confirm(t('Restore the original machine learning URLs in Immich and stop remote AI processing?','Obnovit původní adresy strojového učení v Immichu a ukončit vzdálené zpracování AI?')))return;
 const {slug,value}=aiState;
 const panel=$('#ai-panel');panel.setAttribute('aria-busy','true');
 const progress=panel.querySelector('#ai-progress');progress.hidden=false;
 pending=true;b.disabled=true;++aiRevision;
 if(aiState.quick)$('#ai-quick [role=alert]').textContent=progress.textContent;
 let written=false;
 try{
  const body={action:'ai-'+action,slug};
  if(action==='save'||action==='toggle'){
   body.action='ai-plan';body.tasks=aiState.draft||aiPlan(value);
   if(action==='toggle')body.tasks[key].enabled=!body.tasks[key].enabled;
   const latest=await aiGet(slug);
   if((aiState.quick&&!latest.peers[aiState.quick.id])||JSON.stringify(aiPlan(latest))!==(aiState.original||JSON.stringify(aiPlan(value)))){
    aiState.value=latest;
    throw Error('aiConflict');
   }
   body.previous=aiPlan(latest);
  }
  const result=await post(body);written=true;
  aiClearDraft();
  aiState.value=await aiGet(slug);aiState.stale=false;showOnline(true);
  aiPaint(true);toast(aiMessage(result.message||'aiSaved'));
 }catch(err){
  if(written){aiState.stale=true;aiPaint(true);showOnline(false);}
  if(aiState.quick)aiState.quick.error=aiMessage(err.message);
  else toast(aiMessage(err.message));
 }finally{
  pending=false;b.disabled=false;panel.removeAttribute('aria-busy');progress.hidden=true;
  if(aiState.quick)aiQuickUpdate();
 }
}
function bindAi(main){
 main.addEventListener('change',e=>{
  if(section!=='ai'||pending)return;
  if(e.target.id==='ai-installation'){
   if(!aiCanLeave()){e.target.value=aiState.slug;return;}
   aiState.slug=e.target.value;aiState.value=null;aiState.stale=false;render();
  }
  if(e.target.matches('[data-ai-mode]'))aiSetRole(e.target.dataset.peer,e.target.value);
 });
 main.addEventListener('dragstart',e=>{
  const row=e.target.closest('[data-rank]');
  if(!row||pending||section!=='ai')return;
  aiState.drag=row.dataset.rank;
  e.dataTransfer.setData('text/plain',aiState.drag);e.dataTransfer.effectAllowed='move';
 });
 function clear(){main.querySelectorAll('.ai-over').forEach(el=>el.classList.remove('ai-over'));}
 main.addEventListener('dragover',e=>{
  const target=e.target.closest('[data-rank],[data-group]');
  if(!target||pending||!aiState.drag)return;
  e.preventDefault();clear();target.classList.add('ai-over');
 });
 main.addEventListener('dragend',()=>{clear();aiState.drag=null;});
 main.addEventListener('drop',e=>{
  const group=e.target.closest('[data-group]'),before=e.target.closest('[data-rank]')?.dataset.rank;
  if(!group||pending||!aiState.drag||section!=='ai')return;
  e.preventDefault();clear();
  const id=aiState.drag;aiState.drag=null;
  if(id===before)return;
  const role=group.dataset.group,task=(aiState.draft||aiPlan(aiState.value))[aiState.key];
  const order=task[role]||[],index=order.indexOf(before);
  const target=index>=0&&order.indexOf(id)>=0&&order.indexOf(id)<index?order[index+1]:before;
  aiSetRole(id,role,target);
 });
}
bindAi($('#main'));
