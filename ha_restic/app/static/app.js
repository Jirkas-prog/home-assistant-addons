'use strict';
let state, page='', query='', online=false, sending=false, poll, pending, sequence=0;
let chosen, restoreDest='', restoreDev, emptyRoot=false;
const workspace=$('#workspace');
function heading(title){return `<div class="section-head primary-head"><h1>${title}</h1></div>`}
function logList(){
  const job=state.job;
  return `<div class="logs">${job.started?`<small>${date(job.started)} ${job.finished?' → '+date(job.finished):''}</small>`:''}
    ${job.logs.map(message=>`<div>${esc(localized(message))}</div>`).join('')||`<p>${t('Zatím bez záznamů.','No activity yet.')}</p>`}</div>`;
}
function settings(){
  return heading(settingsName())+`<div class="pane settings">
    ${canUseWizard()?nav('wizard','tune',setupName()):''}
    ${nav('plan','calendar',planName())}
    ${nav('drives','hdd',storageName())}
    ${nav('guide','book',recoveryName())}
    <hr><p>Restic Backup ${esc(state.version)} · ${esc(state.restic)}</p></div>`;
}
function planPage(){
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
    [t('Obnova datového HDD','Restore a data HDD'),t('Při ztrátě dat připojte náhradní HDD jako Sdílení a zastavte aplikace, které na něj zapisují. V historii vyberte Obnovit. Výchozí režim uloží data do nové složky. Pro obnovu přímo na disk musí být disk prázdný.','If data has been lost, mount a replacement HDD as Share and stop apps writing to it. Select Restore in the history. The default mode creates a new folder. A direct restore requires an empty disk.')],
    [t('Kontrola po obnově','After recovery'),t('Ověřte původní cesty, oprávnění a případné externí databáze. Znovu povolte plán. Další postup včetně obnovy bez doplňku najdete v souboru ResticBackup/RECOVERY.txt.','Verify paths, permissions and external databases. Re-enable the schedule. See ResticBackup/RECOVERY.txt for standalone recovery instructions.')],
  ];
  return heading(t('Obnova bez hesla','Passwordless recovery'))+`<div class="pane guide">${lines.map(([title,desc],i)=>`<section class="step"><b>${i+1}</b><div><h2>${title}</h2><p>${desc}</p></div></section>`).join('')}
    ${report(archiveRisk(),'warn')}
    ${btn(state.config.accepted?'recover':'wizard','restore',state.config.accepted?historyName():setupName(),'primary')}</div>`;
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
function destinations(){
  const target=mount(jobTarget(chosen));
  return state.mounts.filter(d=>target&&d.writable&&d.dev!==target.dev&&!pathsBy("target").some(p=>mount(p)?.dev===d.dev));
}
function restoreDialog(r){
  chosen=r;restoreDest='';restoreDev=undefined;emptyRoot=false;
  modal(t('Obnovit data','Restore data'),`<p>${date(r.time)} · Restic ${esc(r.snapshot.slice(0,8))}</p>
    <p>${t('Soubory se obnoví do nové složky v restored/. Archiv Home Assistantu obnovte samostatně podle návodu.','Files will be restored under a new folder in restored/. Follow the guide to restore Home Assistant separately.')}</p>
    <label for="restore-source">${t('Zdroj ze zálohy','Backed up source')}</label>
    <select id="restore-source">${jobSources(r).map(p=>`<option value="${esc(p)}">${esc(p)}</option>`).join('')}</select>
    <label for="destination">${t('Kam obnovit data','Restore destination')}</label><select id="destination"></select>
    <div id="restore-hint"></div>
    <label class="choice"><input type="checkbox" id="empty-root"><span>${t('Obnovit přímo do kořene prázdného náhradního disku','Restore directly to the root of an empty replacement drive')}</span></label>
    <div id="direct-note"></div>`,
    btn('close',null,t('Zrušit','Cancel'),'plain')+btn('restore-submit','restore',t('Spustit obnovu','Start restore'),'primary','',true));
  restoreControls();
}
function restoreControls(){
  const select=$('#destination');
  if(!dlg.open||!select)return;
  const choices=destinations(),disk=choices.find(d=>d.path===restoreDest&&d.dev===restoreDev);
  if(!disk){restoreDest='';emptyRoot=false}
  const markup=options(choices,restoreDest);
  if(select.dataset.items!==markup){select.innerHTML=markup;select.dataset.items=markup}
  $('#empty-root').checked=emptyRoot;
  $('#empty-root').disabled=!disk||busy();
  $('#restore-hint').innerHTML=!choices.length?report(t('Připojte jiný zapisovatelný disk jako Sdílení.','Connect a separate writable drive as Share.'),'warn'):disk?meter(disk):'';
  $('#direct-note').innerHTML=emptyRoot?report(t('Zastavte všechny zápisy na náhradní disk. Musí být prázdný, včetně skrytých souborů. Povolená je prázdná složka lost+found.','Stop all writers. This drive must be empty, including hidden files. An empty lost+found is allowed.'),'warn'):'';
  const launch=$('[data-go=restore-submit]');
  launch.disabled=busy()||!disk||!state.history.some(r=>r.id===chosen.id);
  if(!online)$('#modal-error').innerHTML=report(t('Spojení přerušeno.','Connection lost.'),'danger');
}
function showPage(){
  if(!state)return;
  workspace.setAttribute('aria-busy','false');
  const pages={wizard,settings,guide,plan:planPage,drives:drivesPage};
  workspace.innerHTML=pages[page]?pages[page]():recent();
  if(page==='wizard')wizardControls();
  renderRail();
}
function navigate(to){
  if(dlg.open)dlg.close();
  document.body.classList.remove('menu-open','searching');
  $('#feedback').replaceChildren();
  if(!state)return;
  query='';$('.find input').value='';
  if(to==='wizard'&&!canUseWizard())to='drives';
  if(to==='wizard')beginWizard();
  if(to==='plan')plan={...state.config};
  page=to;showPage();window.scrollTo(0,0);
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
  const changed=force||!previous||['mounts','config','jobs','targets','ready','setup','history','job','warning','scheduled','system'].some(k=>JSON.stringify(state[k])!==JSON.stringify(previous[k]));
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
  }else if(changed)showPage();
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
  if(busy())return;
  sending=true;++sequence;pending?.abort();clearTimeout(poll);
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),20000);
  const origin=page;
  $('#feedback').replaceChildren();
  document.querySelectorAll('button[data-go="next"],button[data-go="save-source"],#save-plan,button[data-go="backup"],button[data-go="check"],button[data-go="restore-submit"]').forEach(b=>b.disabled=true);
  try{
    await request(action,payload,controller.signal);
    if(dlg.open)dlg.close();
    if(action==='setup'){
      step=4;page='wizard';setupError='';
    }else{
      page=action==='manage'?'drives':'home';query='';$('.find input').value='';
      if(action==='config')$('#feedback').innerHTML=report(t('Plán byl uložen.','Schedule saved.'));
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
  if(a==='theme'||a==='language'){
    if(a==='theme')theme=theme==='dark'?'light':'dark';
    else lang=t('en','cs');
    try{localStorage.setItem('restic-lang',lang);localStorage.setItem('restic-theme',theme)}catch{}
    shell();showPage();if(!online)setConnection();return;
  }
  if(a==='menu'){document.body.classList.toggle('menu-open');return}
  if(!state||sending)return;
  document.body.classList.remove('menu-open');
  if(a==='search'){document.body.classList.add('searching');$('.find input').focus();return}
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
  if(a==='restore-submit'){
    restoreControls();
    if(!$('[data-go=restore-submit]').disabled)submit('restore',{id:chosen.id,source:$('#restore-source').value,target:jobTarget(chosen),destination:restoreDest,empty_root:emptyRoot,expected_device:restoreDev});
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
  const el=e.target.closest('[data-go]');
  if(el&&!el.disabled)go(el.dataset.go);
});
document.addEventListener('input',e=>{
  const el=e.target;
  if(el.matches('.find input')){
    if(!state)return;
    query=el.value;
    if(query&&page!=='history')page='home';
    showPage();window.scrollTo(0,0);
  }else if(el.id==='destination'){
    restoreDest=el.value;restoreDev=mount(restoreDest)?.dev;emptyRoot=false;restoreControls();
  }else if(el.id==='empty-root'){
    emptyRoot=el.checked;restoreControls();
  }else updateDraft(el);
});
document.addEventListener('focusout',e=>{if(e.target.matches('.find input'))document.body.classList.remove('searching')});
document.addEventListener('keydown',e=>{
  if(dlg.open)return;
  if(e.key==='Escape'){
    document.body.classList.remove('menu-open','searching');
    if(e.target.matches('.find input'))navigate('home');
  }
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();go('search')}
});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
shell();refresh();
