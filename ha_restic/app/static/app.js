'use strict';
let state, page='', query='', online=false, sending=false, poll, pending, sequence=0;
let chosen, restoreDest='', restoreDev, emptyRoot=false, requestedPlan, reviewedPlan, cancelId;
const workspace=$('#workspace');
function heading(title){return `<div class="section-head primary-head"><h1>${title}</h1></div>`}
function logList(){
  const job=state.job;
  return `<div class="logs">${job.started?`<small>${date(job.started)} ${job.finished?' → '+date(job.finished):''}</small>`:''}
    ${job.logs.map(message=>`<div>${esc(localized(message))}</div>`).join('')||`<p>${t('Zatím bez záznamů.','No activity yet.')}</p>`}</div>`;
}
function settingCard(id,ic,label,description,content){
  return `<details class="setting-card" id="${id}">
    <summary>${icon(ic,22)}<span>${label}<small>${description}</small></span>${icon('down',18)}</summary>
    <div class="setting-body">${content}</div></details>`;
}
function mqttSettings(){
  const {status,topic}=state.telemetry||{};
  const labels={
    connected:t('Připojeno k MQTT','Connected to MQTT'),
    connecting:t('Připojuji se k MQTT…','Connecting to MQTT…'),
    unavailable:t('MQTT není dostupné','MQTT unavailable'),
    disabled:t('Telemetrie je vypnutá','Telemetry disabled')
  };
  const label=Object.hasOwn(labels,status)?labels[status]:t('Stav není známý','Status unknown');
  const entities=[
    ['sensor.restic_backup_status',t('Stav úlohy','Job status')],
    ['sensor.restic_backup_action',t('Typ úlohy','Job type')],
    ['sensor.restic_backup_progress',t('Průběh v procentech','Progress in percent')],
    ['sensor.restic_backup_last_success',t('Čas poslední úspěšné zálohy','Last successful backup time')],
    ['binary_sensor.restic_backup_running',t('Úloha běží','Job running')],
    ['binary_sensor.restic_backup_problem',t('Zjištěný problém','Problem detected')],
    ['binary_sensor.restic_backup_schedule',t('Plán je zapnutý','Schedule enabled')],
    ['binary_sensor.restic_backup_sources_connected',t('Připojení zdrojových disků','Source drive connectivity')],
    ['binary_sensor.restic_backup_targets_connected',t('Připojení zálohovacích disků','Backup drive connectivity')],
    ['sensor.restic_backup_source_count',t('Počet zdrojů','Source count')],
    ['sensor.restic_backup_target_count',t('Počet cílů','Destination count')],
    ['binary_sensor.restic_backup_replacement',t('Probíhá výměna disku','Drive replacement in progress')]
  ];
  const connected=status==='connected'&&online;
  return settingCard('mqtt-options','house','Home Assistant · MQTT',
    online?label:t('Stav nelze ověřit','Cannot check status'),`
    ${connected&&topic?`<p class="mqtt-topic">${t('Základní téma','Base topic')} <code>${esc(topic)}</code></p>`:''}
    <p>${t('Telemetrii zapnete v Home Assistantu v konfiguraci aplikace Restic Backup volbou','In Home Assistant, open the Restic Backup app configuration and enable')} <code>mqtt_enabled</code>.
    ${t('Pro zobrazení entit potřebujete MQTT broker a integraci MQTT. Zálohování funguje i bez nich.','Entities require an MQTT broker and the MQTT integration. Backups work without either.')}</p>
    <h3>${t('Příklad automatizace','Example automation')}</h3>
    <p>${t('Vytvořte automatizaci se spouštěčem změny stavu entity','Create a state trigger for')} <code>binary_sensor.restic_backup_problem</code>
    ${t('z','from')} <code>off</code> ${t('na','to')} <code>on</code> ${t('a jako akci vyberte odeslání oznámení do telefonu.','and choose a phone notification as the action.')}</p>
    <h3>${t('Příklady ID entit','Example entity IDs')}</h3>
    <p>${t('Pokud už stejné ID existuje, Home Assistant může přidělit jiné. Ověřte ho v seznamu entit integrace MQTT.','If an ID is already in use, Home Assistant may assign a different one. Check the MQTT integration’s entity list.')}</p>
    <dl>${entities.map(([id,purpose])=>`<div><dt>${purpose}</dt><dd><code>${id}</code></dd></div>`).join('')}</dl>`);
}
function settings(){
  const choice=(action,items,current)=>`<div class="choices">${items.map(([id,label])=>
    `<button type="button" data-go="${action}-${id}" aria-pressed="${id===current}">${label}</button>`).join('')}</div>`;
  return heading(settingsName())+`<div class="settings">
    ${settingCard('language-options','globe',t('Jazyk rozhraní','Interface language'),t('Čeština','English'),
        choice('language',[['cs','Čeština'],['en','English']],lang))}
    ${settingCard('theme-options','moon',t('Vzhled','Appearance'),theme==='dark'?t('Tmavý','Dark'):t('Světlý','Light'),
        choice('theme',[['dark',t('Tmavý','Dark')],['light',t('Světlý','Light')]],theme))}
    ${settingCard('backup-options','calendar',t('Zálohování','Backups'),nextRun(),
       (canUseWizard()&&!state.replacement?nav('wizard','tune',setupName()):'')+nav('drives','hdd',storageName())+nav('plan','calendar',planName()))}
    ${mqttSettings()}
    ${settingCard('about','info',t('O doplňku','About the app'),'Restic Backup · v'+esc(state.version),
      `<p>${esc(state.restic)} · <a href="restic-license" target="_blank" rel="noopener">${t('Licence Resticu','Restic license')}</a></p>`)}
  </div>`;
}
function recovery(){
  const link=(to,ic,title,detail)=>`<button class="recovery-link" data-go="${to}">
    ${icon(ic,24)}<span>${title}<small>${detail}</small></span>${icon('right',18)}</button>`;
  return heading(restorePageName())+`<div class="recovery-links">
    ${link('history','folder',t('Obnovit soubory','Restore files'),t('Vyberte verzi v historii. Kopie se uloží do nové složky.','Select a version in history to restore a copy into a new folder.'))}
    ${link('drives','replace',replaceName(),t('Ve správci vyberte původní disk a ověřte kapacitu náhrady.','Select the original drive in Drive manager and check the new drive’s capacity.'))}
    ${link('guide','server',t('Obnovit Home Assistant','Recover Home Assistant'),t('Postup pro nové systémové SSD a archiv .tar.','Instructions for a replacement SSD and a .tar archive.'))}
    </div>${state.warning?report(localized(state.warning),'danger'):''}
    <div class="section-head"><h2>${t('Poslední zálohy','Recent backups')}</h2>${btn('history','history',historyName(),'plain')}</div>
    ${historyRows(false)}`;
}
function planPage(){
  if(state.replacement)return '';
  if(!state.config.accepted||state.setup==='pending')return state.jobs.length?drivesPage():intro();
  plan??={...state.config};
  return heading(planName())+`<div class="pane">
    ${planFields(plan)}
    <div class="wizard-bottom">${btn('home','left',t('Zpět','Back'),'plain')}
      <button type="button" class="primary" data-go="save-plan" id="save-plan" ${busy()||!validPlan(plan)?'disabled':''}>${icon('check')}${t('Uložit plán','Save schedule')}</button></div></div>`;
}
function guide(){
  const lines=[
    [t('Nové systémové SSD','Replacement SSD'),t('Před instalací odpojte datové a zálohovací disky. Nainstalujte Home Assistant OS na nové SSD a připravte si nejnovější ověřený soubor .tar ze složky ResticBackup/HA/ na zálohovacím disku.','Disconnect the data and backup drives before installing Home Assistant OS on the new SSD. On another computer, open the latest verified .tar file in ResticBackup/HA/ on the backup drive.')],
    [t('Obnova Home Assistantu','Restore Home Assistant'),t('V úvodním průvodci nahrajte archiv .tar a obnovte všechny části včetně aplikací a místních doplňků. Archiv nevyžaduje heslo. Přihlaste se původním účtem HA.','Upload the .tar during onboarding and restore all components including local apps. No archive password is required. Sign in with your original HA account.')],
    [t('Připojení disků','Connect the drives'),t('V Nastavení → Systém → Úložiště zkontrolujte původní názvy připojení. Zálohovací disk připojte jako Sdílení. Otevřete Restic Backup a zkontrolujte historii. Je-li datový disk v pořádku, ponechte ho beze změny.','In Settings → System → Storage check the original mount names. Connect the backup drive as Share. Open Restic Backup and check its history. Leave an intact data drive untouched.')],
    [t('Výměna datového disku','Replace a data drive'),t('Připojte prázdný náhradní disk jako Sdílení pod novým názvem. Zastavte aplikace zapisující na disk. Ve Správci disků vyberte Vyměnit disk, verzi zálohy a náhradní disk. Ověřte potřebné místo a potvrďte zápis. Pro běžnou kopii do složky použijte Obnovit v historii.','Mount an empty replacement as a Share with a new name. Stop apps that write to the drive. In Drive manager choose Replace drive, a backup version and the replacement drive. Review the space required and confirm the restore. For a copy in a new folder, use Restore in the backup history.')],
    [t('Kontrola po obnově','After recovery'),t('Ověřte původní cesty, oprávnění a případné externí databáze. Znovu povolte plán. Další postup včetně obnovy bez doplňku najdete v souboru ResticBackup/RECOVERY.txt.','Verify paths, permissions and external databases. Re-enable the schedule. See ResticBackup/RECOVERY.txt for standalone recovery instructions.')],
  ];
  return heading(t('Obnova bez hesla','Passwordless recovery'))+`<div class="pane guide">${lines.map(([title,desc],i)=>`<section class="step"><b>${i+1}</b><div><h2>${title}</h2><p>${desc}</p></div></section>`).join('')}
    ${report(archiveRisk(),'warn')}
    ${btn(state.config.accepted?'recover':'wizard','restore',state.config.accepted?restorePageName():setupName(),'primary')}</div>`;
}
function modal(title,content,foot=''){
  dlg.innerHTML=`<div class="modal-head"><h2 id="modalHeading">${title}</h2>${btn('close','close','','',t('Zavřít','Close'))}</div>
    <div class="modal-body">${content}<div id="modal-error" role="alert"></div></div>${foot?`<div class="modal-foot">${foot}</div>`:''}`;
  if(!dlg.open)dlg.showModal();
}
function showDisk(i){
  const d=driveData()[i];if(!d)return;i=d.kind;
  const info=[
    t('Zobrazená kapacita patří datovému oddílu Home Assistantu. Supervisor vytvoří plný archiv HA včetně aplikací, jejich zálohovaných dat a výchozí databáze. Samostatně ověřte externí databáze a vynechaná data.','Capacity is for the Home Assistant data partition. Supervisor exports a full HA archive with included app data and the default database. Check external databases and excluded files separately.'),
    t('Restic zálohuje soubory na tomto disku. Vynechává další připojené souborové systémy a vlastní složku pro obnovené soubory.','Restic backs up files on this drive. It skips nested mounts and its own restore output folder.'),
    t('V adresáři ResticBackup jsou snímky Resticu, archivy HA, historie, klíč k obnově a nouzový návod.','ResticBackup contains Restic snapshots, HA archives, history, a recovery key and recovery instructions.')
  ];
  modal(esc(d.title),`<div class="disk${i}"><h3>${esc(d.path)}</h3>${meter(d.disk)}<p>${info[i]}</p></div>`,btn('drives','hdd',storageName(),'primary','',busy()));
}
function detail(r){
  modal(date(r.time),`<div class="fact">${icon('house',23)}<div><b>Home Assistant</b><small>${esc(r.archive)}</small></div><b>${bytes(r.size)}</b></div>
    <div class="fact">${icon('hdd',23)}<div><b>${jobSources(r).map(esc).join(" · ")} → ${esc(jobTarget(r))}</b><small>Restic · ${esc(r.snapshot)}</small></div></div>
    <div class="fact">${icon('plus',22)}<div>${t('Přidáno do repozitáře','Added to repository')}</div><b>${bytes(r.added)}</b></div>`,
    btn('guide','book',recoveryName(),'plain')+btn('restore-'+r.id,'restore',restoreName(),'primary','',busy()));
}
function destinations(target,replacement){
  if(!mount(target))return [];
  const excluded=pathsBy('target').concat(replacement?pathsBy('source'):[]);
  return state.mounts.filter(d=>d.writable&&d.dev!==mount(target).dev&&
    !excluded.some(p=>p===d.path||mount(p)?.dev===d.dev));
}
function restoreDialog(r,source=''){
  chosen=r;restoreDest='';restoreDev=undefined;emptyRoot=!!source;
  modal(source?replaceName():t('Obnovit data','Restore data'),`
    <p>${source?'':date(r.time)+' · '}${t('Zálohovací disk','Backup drive')} <b>${esc(jobTarget(r))}</b></p>
    <label for="restore-source">${t('Zdroj ze zálohy','Backed up source')}</label>
    <select id="restore-source" ${source?'disabled':''}>${(source?[source]:jobSources(r)).map(p=>`<option value="${esc(p)}">${esc(p)}</option>`).join('')}</select>
    <label class="choice" ${source?'hidden':''}><input type="checkbox" id="empty-root" ${source?'checked':''}><span>${replaceName()}<small>${t('Obnovit data přímo do kořene prázdného náhradního disku.','Restore directly to the root of an empty replacement drive.')}</small></span></label>
    <div id="copy-note"><p>${t('Soubory se zkopírují do nové složky v restored/. Archiv Home Assistantu obnovte samostatně podle návodu.','Files will be copied to a new folder under restored/. Follow the guide to restore Home Assistant separately.')}</p></div>
    <div id="replace-options">
      <label for="restore-version">${t('Verze zálohy','Backup version')}</label>
      <select id="restore-version"></select>
      <p>${t('Připojte prázdný disk pod novým názvem jako zapisovatelné Sdílení. Může být menší než původní disk, pokud se na něj vejdou data. Zastavte všechny aplikace, které na něj zapisují.','Mount an empty drive under a new name as a writable Share. A smaller drive is fine if the data fits. Stop all apps that write to it.')}</p>
    </div>
    <label id="destination-label" for="destination"></label><select id="destination"></select>
    <div id="restore-hint"></div>
    <div id="direct-note"></div>`,
    btn('close',null,t('Zrušit','Cancel'),'plain')+btn('restore-submit','restore',t('Spustit obnovu','Start restore'),'primary','',true));
  restoreVersions();
  restoreControls();
}
function restoreVersions(){
  const source=$('#restore-source').value;
  $('#restore-version').innerHTML=versionsFor(source,jobTarget(chosen)).map((r,i)=>
    `<option value="${esc(r.id)}" ${r.id===chosen.id?'selected':''}>${date(r.time)} · ${esc(r.snapshot.slice(0,8))}${i===0?t(' · nejnovější',' · latest'):''}</option>`).join('');
}
function restoreControls(){
  reviewControls();
  const select=$('#destination');
  if(!dlg.open||!select)return;
  const target=jobTarget(chosen),source=$('#restore-source').value;
  const choices=destinations(target,emptyRoot),disk=choices.find(d=>d.path===restoreDest&&d.dev===restoreDev);
  if(!disk)restoreDest='';
  const markup=options(choices,restoreDest);
  if(select.dataset.items!==markup){select.innerHTML=markup;select.dataset.items=markup}
  $('#empty-root').disabled=busy()||(!emptyRoot&&!hasPair(source,target));
  $('#replace-options').hidden=!emptyRoot;
  $('#copy-note').hidden=emptyRoot;
  $('#destination-label').textContent=emptyRoot?t('Náhradní disk','Replacement drive'):t('Kam obnovit data','Restore destination');
  $('#restore-hint').innerHTML=!choices.length?report(emptyRoot?t('Připojte volný disk jako Sdílení. Nelze použít zdroj ani cíl záloh.','Mount an unassigned drive as a Share. Backup sources and destinations cannot be used.'):t('Připojte jiný zapisovatelný disk jako Sdílení.','Connect a separate writable drive as Share.'),'warn'):disk?meter(disk):'';
  const id=emptyRoot?$('#restore-version').value:chosen.id;
  const valid=versionsFor(source,target).some(r=>r.id===id)&&(!emptyRoot||hasPair(source,target));
  $('#direct-note').innerHTML=!valid?report(t('Vybraná záloha nebo přiřazení disku už není dostupné. Vyberte zálohu znovu.','This backup or drive assignment is no longer available. Select a backup again.'),'warn'):emptyRoot?report(t('Nejprve ověříme potřebné místo. Na náhradní disk zapíšeme data až po vašem potvrzení.','We will check the space required first. Writing to the replacement drive requires a separate confirmation.')):'';
  const launch=$('[data-go=restore-submit]');
  launch.querySelector('span').textContent=emptyRoot?t('Zkontrolovat místo','Check capacity'):t('Spustit obnovu','Start restore');
  launch.disabled=busy()||!disk||!valid;
  if(!online)$('#modal-error').innerHTML=report(t('Spojení přerušeno.','Connection lost.'),'danger');
}
function showPage(){
  if(!state)return;
  workspace.setAttribute('aria-busy','false');
  const pages={wizard,settings,guide,plan:planPage,drives:drivesPage,recover:recovery};
  const expanded=[...workspace.querySelectorAll('details.setting-card[open]')].map(el=>el.id);
  workspace.innerHTML=replacementPanel()+(pages[page]?pages[page]():recent());
  for(const id of expanded)if(document.getElementById(id))document.getElementById(id).open=true;
  if(page==='wizard')wizardControls();
  renderRail();
}
const compactRail=matchMedia('(max-width:860px)');
function setMenu(open){
  const show=open&&compactRail.matches;
  document.body.classList.toggle('menu-open',show);
  $('.menu-button').setAttribute('aria-expanded',String(show));
  $('.workspace').inert=show;
  if(show){
    closeSearch();
    ($('#rail [aria-current]')||$('#rail button'))?.focus();
  }
}
compactRail.addEventListener('change',()=>setMenu(false));
function closeSearch(){
  document.body.classList.remove('searching');
  $('#matches').hidden=true;
  $('.find input').value='';
}
function navigate(to,filter=''){
  if(dlg.open)dlg.close();
  setMenu(false);closeSearch();
  $('#feedback').replaceChildren();
  if(!state)return;
  query=filter;
  if(to==='wizard'&&(!canUseWizard()||state.replacement))to='drives';
  if(to==='wizard')beginWizard();
  if(to==='plan')plan={...state.config};
  page=to;showPage();window.scrollTo(0,0);
  $('.workspace').focus({preventScroll:true});
}

async function request(action,payload,signal){
  const init={cache:'no-store',signal};
  if(payload!==undefined)Object.assign(init,{method:'POST',body:JSON.stringify(payload),headers:{'Content-Type':'application/json','X-Restic-UI':'1'}});
  const result=await fetch('api/'+action,init);
  const data=await result.json().catch(()=>null);
  if(!result.ok||!data||data.error||(payload!==undefined&&!data.ok))
    throw new Error(localized(data?.error)||`${t('Požadavek selhal','Request failed')} (HTTP ${result.status})`);
  return data;
}
function setConnection(){
  $('#connection').innerHTML=online?'':report(t('Spojení s doplňkem se nezdařilo. Údaje mohou být neaktuální.','Cannot reach the app. Displayed information may be out of date.'),'danger')+btn('rescan','history',t('Zkusit znovu','Retry'),'plain');
}
function reconcile(previous,force){
  if(!page){
    page=state.job.action==='setup'&&state.job.running||canUseWizard()&&['new','pending'].includes(state.setup)?'wizard':state.setup==='waiting'||state.setup==='pending'?'drives':'home';
    if(page==='wizard')beginWizard();
    shell();
  }
  const replacementChanged=state.replacement?.id!==previous?.replacement?.id;
  if(replacementChanged){
    if(dlg.open)dlg.close();
    plan=undefined;
    if(page==='wizard'||page==='plan')page='home';
  }
  const changed=force||!previous||['mounts','config','jobs','targets','ready','setup','history','job','warning','scheduled','system','replacement','changed_sources'].some(k=>JSON.stringify(state[k])!==JSON.stringify(previous[k]));
  if(page==='wizard'){
    const devices=data=>JSON.stringify(data?.mounts.map(m=>[m.path,m.dev,m.writable,m.total]));
    if(state.job.action==='setup'&&state.job.running)step=4;
    if(step===4&&!state.job.running){
      if(state.job.action==='setup'&&state.job.status==='success'&&state.setup==='ready')step=5;
      else{
        step=1;draft.accepted=false;
        setupError=state.job.message||t('Zkontrolujte připojení disků.','Check both drives.');
      }
    }
    const drivesChanged=devices(previous)!==devices(state);
    if(step===1&&drivesChanged){
      if(!mount(draft.source))draft.source=state.config.jobs?.[0]?.source||suggested(4,false);
      if(!mount(draft.target))draft.target=suggested(6,true);
      selectSingleDrive();
      if(!pairValid())draft.target='';
    }
    if(!previous||force||step>=4||step===1&&(drivesChanged||setupError||state.setup!==previous.setup))showPage();
    else wizardControls();
  }else if(page==='plan'&&$('#save-plan')){
    $('#save-plan').disabled=busy()||!validPlan(plan);
  }else if(changed||page==='settings'&&JSON.stringify(state.telemetry)!==JSON.stringify(previous?.telemetry))showPage();
  if(requestedPlan&&!state.job.running){
    const p=restorePlan();
    if(p&&!dlg.open&&['id','source','target','destination','expected_device'].every(k=>p[k]===requestedPlan[k]))planReview();
    requestedPlan=null;
  }
  renderRail();restoreControls();pairControls();
}
async function refresh(force=false){
  if(sending)return;
  clearTimeout(poll);
  const id=++sequence;
  pending?.abort();
  const controller=pending=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),15000);
  try{
    const next=await request('state',undefined,controller.signal);
    if(id!==sequence)return;
    const previous=state,wasOffline=!online;
    state=next;online=true;setConnection();reconcile(previous,force||wasOffline);
  }catch(error){
    if(id!==sequence)return;
    online=false;setConnection();
    if(state){
      if(page==='wizard')wizardControls();
      else showPage();
      renderRail();restoreControls();pairControls();
    }else workspace.replaceChildren();
    if(error.name!=='AbortError')console.error(error.message);
  }finally{
    clearTimeout(timeout);
    if(id===sequence)poll=setTimeout(refresh,online&&state?.job.running?1100:10000);
  }
}
async function submit(action,payload={}){
  if(working()||state.replacement&&!['cancel-replacement','finish-replacement'].includes(action))return;
  sending=true;++sequence;pending?.abort();clearTimeout(poll);
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),20000);
  const origin=page;
  $('#feedback').replaceChildren();
  document.querySelectorAll('button[data-go="next"],button[data-go="save-source"],#save-plan,button[data-go="backup"],button[data-go="check"],button[data-go="restore-submit"]').forEach(b=>b.disabled=true);
  try{
    await request(action,payload,controller.signal);
    if(dlg.open)dlg.close();
    if(action==='plan-restore')requestedPlan=payload;
    if(action==='setup'){
      step=4;page='wizard';setupError='';
    }else{
      page=action==='manage'?'drives':'home';query='';$('.find input').value='';
      if(action==='config')$('#feedback').innerHTML=report(t('Plán byl uložen.','Schedule saved.'));
      if(action==='cancel-replacement')$('#feedback').innerHTML=report(t('Výměna byla zrušena. Soubory zůstaly beze změny a plán je vypnutý.','Replacement cancelled. Files were left unchanged and the schedule is off.'),'warn');
      if(action==='finish-replacement')$('#feedback').innerHTML=report(t('Výměna je dokončená. Zkontrolujte přístup aplikací k datům a ručně zapněte plán.','Replacement complete. Check that apps can access the data and re-enable the schedule manually.'))+btn('plan','calendar',planName(),'plain');
    }
    window.scrollTo(0,0);
  }catch(error){
    const text=error.name==='AbortError'?t('Časový limit vypršel. Zkontrolujte stav úlohy.','Request timed out. Check the job status.'):error.message;
    if(dlg.open)$('#modal-error').innerHTML=report(text,'danger');
    else if(origin==='wizard')setupError=text;
    else $('#feedback').innerHTML=report(text,'danger');
  }finally{
    clearTimeout(timeout);sending=false;
    await refresh(true);
  }
}
async function saveWizardSource(){
  if(page!=='wizard'||busy()||!sourceOnly())return;
  const source=draft.source,device=mount(source).dev,baseline=JSON.stringify(state.config);
  await refresh(true);
  if(page!=='wizard'||busy()||step!==1)return;
  if(!newSource()||JSON.stringify(state.config)!==baseline)return navigate('drives');
  if(!sourceOnly()||draft.source!==source||mount(source)?.dev!==device){
    setupError=t('Připojení se změnilo. Zkontrolujte výběr disků.','Drives changed. Review your selection.');
    return showPage();
  }
  return savePairs([{source,target:'',enabled:false}]);
}
function go(a){
  if(a==='rescan')return refresh(true);
  if(['theme','language','theme-dark','theme-light','language-cs','language-en'].includes(a)){
    const [key,value]=a.split('-');
    const inSettings=document.activeElement.closest('.setting-card');
    if(key==='theme')theme=value||(theme==='dark'?'light':'dark');
    else lang=value||t('en','cs');
    try{localStorage.setItem('restic-lang',lang);localStorage.setItem('restic-theme',theme)}catch{}
    shell();showPage();if(!online)setConnection();
    $(inSettings?`#${inSettings.id} [aria-pressed=true]`:`#mast [data-go="${key}"]`)?.focus({preventScroll:true});
    return;
  }
  if(a==='menu'){
    const open=!document.body.classList.contains('menu-open');
    setMenu(open);if(!open)$('.menu-button').focus();return;
  }
  if(!state||sending)return;
  setMenu(false);
  if(a==='search'){document.body.classList.add('searching');$('.find input').focus();return}
  if(a==='filter-history')return navigate('history',$('.find input').value.trim());
  if(a==='close')return dlg.close();
  if(a==='next')return advance();
  if(a==='save-source')return saveWizardSource();
  if(a==='back'||/^step[0-3]$/.test(a)){
    step=a==='back'?step-1:Number(a.slice(4));draft.accepted=false;setupError='';showPage();return;
  }
  if(a==='save-plan'&&validPlan(plan))return submit('config',{...plan});
  if(a==='drive-help')return driveHelp();
  if(a.startsWith('pair-'))return driveAction(a);
  if(a==='logs')return modal(t('Protokol úlohy','Job log'),logList());
  if(a==='backup'||a==='check')return submit(a);
  if(a==='review-replacement')return planReview();
  if(a==='change-replacement'){
    const p=reviewedPlan,r=versionsFor(p.source,p.target).find(row=>row.id===p.id);
    if(r&&hasPair(p.source,p.target)&&!busy())return restoreDialog(r,p.source);
    return navigate('drives');
  }
  if(a==='write-replacement'){
    reviewControls();
    if($('[data-go=write-replacement]')?.disabled===false)return submit('restore',{token:reviewedPlan.token});
    return;
  }
  if(a==='cancel-replacement')return cancelReplacement();
  if(a==='confirm-cancel-replacement'&&state.replacement?.id===cancelId&&state.replacement?.status!=='restoring')
    return submit('cancel-replacement',{id:cancelId});
  if(a==='finish-replacement'&&state.replacement?.status==='verified'&&state.replacement.can_finish)
    return submit('finish-replacement',{id:state.replacement.id});
  if(a==='restore-submit'){
    restoreControls();
    if(!$('[data-go=restore-submit]').disabled)submit(emptyRoot?'plan-restore':'restore',{
      id:emptyRoot?$('#restore-version').value:chosen.id,source:$('#restore-source').value,
      target:jobTarget(chosen),destination:restoreDest,empty_root:emptyRoot,expected_device:restoreDev});
    return;
  }
  if(/^disk\d+$/.test(a))return showDisk(Number(a.slice(4)));
  if(a.startsWith('restore-')||a.startsWith('open-')){
    const r=state.history.find(row=>row.id===a.split('-')[1]);
    if(r)return a.startsWith('restore-')?restoreDialog(r):detail(r);
  }
  if(['home','history','drives','settings','recover','guide','wizard','plan'].includes(a))navigate(a);
}
document.addEventListener('click',e=>{
  if(!e.target.closest('.find'))closeSearch();
  const el=e.target.closest('[data-go]');
  if(el&&!el.disabled)go(el.dataset.go);
});
document.addEventListener('input',e=>{
  const el=e.target;
  if(el.matches('.find input')){
    suggest();
  }else if(el.id==='destination'){
    restoreDest=el.value;restoreDev=mount(restoreDest)?.dev;restoreControls();
  }else if(el.id==='empty-root'){
    emptyRoot=el.checked;restoreControls();
  }else if(el.id==='restore-source'){
    restoreVersions();restoreControls();
  }else if(el.id==='restore-version'||el.id==='confirm-replacement'){
    restoreControls();
  }else updateDraft(el);
});
document.addEventListener('focusin',e=>{
  if(!e.target.closest('.find'))closeSearch();
  if(document.body.classList.contains('menu-open')&&!e.target.closest('#rail,.menu-button'))setMenu(false);
});
document.addEventListener('keydown',e=>{
  if(dlg.open)return;
  if(e.key==='Escape'){
    if(document.body.classList.contains('menu-open')){setMenu(false);$('.menu-button').focus();return}
    if(e.target.closest('.find')){
      e.preventDefault();closeSearch();
      (window.matchMedia('(max-width:560px)').matches?$('.mobile-search'):$('.find input')).focus();
    }
  }
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();go('search')}
  if(!e.target.closest('.find')||$('#matches').hidden||e.isComposing)return;
  const items=[$('.find input'),...document.querySelectorAll('#matches button')];
  if(e.key==='Enter'&&e.target===items[0]){e.preventDefault();items[1]?.click()}
  if(['ArrowDown','ArrowUp'].includes(e.key)){
    e.preventDefault();
    items[(items.indexOf(e.target)+(e.key==='ArrowDown'?1:-1)+items.length)%items.length].focus();
  }
});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
shell();refresh();
