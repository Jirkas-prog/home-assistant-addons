'use strict';
let draft, step=0, confirmDevices='', setupError='', plan, pickedSource;
let wizardFolders={};
const selectedFolders=()=>Object.keys(wizardFolders).filter(p=>wizardFolders[p]);
const steps=()=>[t('Obsah','Contents'),t('Disky','Drives'),t('Plán','Schedule'),t('Potvrzení','Review')];
function suggested(tb,writable){
  const found=state.mounts.filter(m=>Math.abs(m.total/1e12-tb)<tb*.1&&(!writable||m.writable));
  return found.length===1?found[0].path:'';
}
const canUseWizard=()=>!state.config.jobs||!state.jobs.length||(state.jobs.length===1&&!state.jobs[0].target);
const newSource=()=>state.setup==='new'&&!state.jobs.length&&!state.config.accepted&&!state.config.source&&!state.config.target;
function sourceOnly(){
  const disk=mount(draft.source);
  return step===1&&newSource()&&!draft.target&&disk&&(state.mounts.length===1||pickedSource===disk.dev);
}
function selectSingleDrive(){
  if(newSource()&&state.mounts.length===1){
    draft.source=state.mounts[0].path;
    draft.target='';
  }
}
function beginWizard(){
  const cfg=state.config;
  draft=cfg.accepted?{...cfg,accepted:false}:{...cfg,source:cfg.source||suggested(4,false),target:suggested(6,true),enabled:true,accepted:false};
  delete draft.jobs;
  wizardFolders=cfg.accepted?{}:Object.fromEntries(sharedFolderPaths.filter(folderAvailable).map(p=>[p,true]));
  pickedSource=undefined;
  selectSingleDrive();
  step=state.job.running&&state.job.action==='setup'?4:0;
  setupError='';confirmDevices='';
}
function navSteps(){
  return `<ol class="steps">${steps().map((name,i)=>`<li class="${i===step?'current':i<step?'done':''}">
    <button data-go="step${i}" ${i<step&&step<4?'':'disabled'} ${i===step?'aria-current="step"':''}><span>${i<step?icon('check',17):i+1}</span>${name}</button>
    </li>`).join('')}</ol>`;
}
function intro(){
  const waiting=state.jobs.length>0;
  return `<div class="section-head primary-head"><h1>${t('Přehled záloh','Backup overview')}</h1></div>
    ${state.warning?report(localized(state.warning),'danger'):''}
    ${state.job.running||state.job.status==='error'?jobBand():''}
    ${state.job.running?'':`<div class="pane"><h2>${waiting?t('Dokončete nastavení záloh','Finish setting up backups'):t('Nejdřív nastavte zálohování','Set up your backups first')}</h2>
      <p>${waiting?t('Ve Správě záloh vyberte pro zdroj cíl a potvrďte nastavení.','In Manage backups, choose a destination for the source and confirm your settings.'):t('Vyberte zdroj, zálohovací disk a čas zálohy.','Choose a source, a backup drive and a backup time.')}</p>
      ${waiting?btn('plan','layers',planName(),'primary'):btn('wizard','tune',setupName(),'primary')}</div>`}`;
}
function stageFiles(){
  return `<div class="wizard-lead"><div class="grow">
    <div class="positive">${icon('folder',19)}${fileLabel()}</div>
    <h2>${t('Připravíme obě zálohy','Set up both backups')}</h2>
    <p>${t('Vyberte zdroj, samostatný zálohovací disk a čas spuštění. Soubory ze zálohy půjdou otevřít přímo na počítači.','Choose a source, a separate backup drive and a backup time. You can open the backed-up files directly on your computer.')}</p>
    </div>${diskPicture(2)}</div>
    <div class="fact">${icon('house',24)}<div><b>Home Assistant</b>
      <small>${archiveScope()}</small></div></div>
    <div class="fact">${icon('layers',24)}<div><b>${t('Datový disk','Data drive')} · Zalohy/</b><small>${esc(fileLayout())}</small></div></div>
    ${report(archiveRisk(),'warn')}`;
}
function options(choices,value){
  return `<option value="">${t('Vyberte disk','Select a drive')}</option>`+choices.map(m=>`<option value="${esc(m.path)}" ${m.path===value?'selected':''}>${esc(m.path)} · ${bytes(m.total)}</option>`).join('');
}
function diskChoices(){
  const src=mount(draft.source);
  return state.mounts.filter(m=>m.writable&&m.path!==draft.source&&(!src||src.dev!==m.dev));
}
function drivePick(i,choices){
  const name=i===1?'source':'target',d=mount(draft[name]);
  return `<section class="pick disk${i}">
    <div class="row"><div class="grow"><h3><label for="${name}">${i===1?t('Datový disk','Data drive'):t('Zálohovací disk','Backup drive')}</label></h3>
      <small>${i===1?t('Zdroj · Média nebo Sdílení','Source · Media or Share'):t('Cíl · Sdílení se zápisem','Target · Writable Share')}</small></div>${diskPicture(i)}</div>
    <select required id="${name}" ${i===1&&state.config.jobs?.length?'disabled':''}>${options(choices,draft[name])}</select>
    ${i===1&&state.config.jobs?.length?`<small>${t('Zdroj změníte ve Správě záloh.','Edit this source in Manage backups.')}</small>`:''}
    ${d?`${meter(d,24)}<small>${t('Volné místo','Free space')} · ${bytes(d.free)}</small>`:`<small>${t('Vyberte připojený disk.','Select a mounted drive.')}</small>`}</section>`;
}
function pairValid(){
  return !!mount(draft.source)&&diskChoices().some(m=>m.path===draft.target)&&selectedFolders().every(folderAvailable);
}
function deviceIds(){
  return JSON.stringify([mount(draft.source)?.dev,mount(draft.target)?.dev,...selectedFolders().map(p=>mount(p)?.dev)]);
}
function stageDisks(){
  return `<div class="section-head"><h2>${newSource()?t('Vyberte datový disk','Choose a data drive'):t('Vyberte dva různé fyzické disky','Select two separate physical drives')}</h2>
      ${btn('rescan','history',t('Načíst znovu','Refresh'),'plain')}</div>
    <p>${t('Záloha systému se přidá automaticky. Ověřte názvy i kapacitu obou HDD. Doplněk disky neformátuje.','The system archive is included automatically. Check the names and capacities of both drives. The app does not format drives.')}</p>
    <div class="picks">${drivePick(1,state.mounts)}${drivePick(2,diskChoices())}</div>
    ${!draft.target||!Object.keys(wizardFolders).length?'':`<section class="wizard-folders"><h3>${t('Samostatné souborové zálohy','Separate file backups')}</h3>
      <p>${t('Sdílené složky se uloží vedle archivu Home Assistantu. Připojené disky a symbolické odkazy se vynechají.','Shared folders are copied alongside the Home Assistant archive. Mounted drives and symbolic links are skipped.')}</p>
      ${Object.keys(wizardFolders).map(p=>`<div class="field"><label for="wizard-${p.slice(1)}">${sourceLabel(p)}<small>${p} → ${esc(draft.target)}</small></label>
        <input type="checkbox" id="wizard-${p.slice(1)}" data-local-source="${p}" ${wizardFolders[p]?'checked':''}></div>`).join('')}</section>`}
    ${sourceOnly()?report(t('Uloží se pouze výběr zdroje. Zálohování zůstane vypnuté. Cíl později vyberete ve Správě záloh.','Only the source selection will be saved. Backups will stay off. Choose a destination later in Manage backups.')):
      !pairValid()?report(newSource()?t('Vyberte zdroj. Můžete ho uložit i bez cíle.','Select a source. You can save it without a destination.'):t('Potřebujete místní zdroj a samostatný cíl připojený jako Sdílení s právem zápisu.','Choose a local source and a separate writable Share as the destination.'),'warn'):''}
    ${discoveryPanel(diskChoices().length)}`;
}
function planFields(config){
  return `<div class="field"><label for="enabled">${t('Automatické zálohy','Automatic backups')}<small>${weekdaysLabel(config)} · ${t('čas Home Assistantu','Home Assistant local time')}</small></label>
    <input id="enabled" type="checkbox" role="switch" ${config.enabled?'checked':''}></div>
    <div class="field"><label for="schedule">${t('Čas spuštění','Start time')}</label><input id="schedule" type="time" required value="${esc(config.schedule)}" ${config.enabled?'':'disabled'}></div>
    <div class="field"><label for="reserve_gb">${t('Rezerva na cíli (GB)','Free space reserve (GB)')}<small>${t('Ponechat volné · 1 až 1 000 GB','Keep free · 1 to 1,000 GB')}</small></label>
    <input id="reserve_gb" type="number" min="1" max="1000" required value="${esc(config.reserve_gb)}"></div>
    <div class="fact"><span class="seal">${icon('history',23)}</span><div><b>${retention()}</b>
    <small>${t('Jedna verze může splnit obě pravidla. Poslední úplná kopie zůstává chráněná. Pokud nelze bezpečně uvolnit místo, záloha se zastaví.','One version can satisfy both rules. The latest complete copy stays protected. If space cannot be freed safely, the backup stops.')}</small></div></div>`;
}
function validPlan(c){
  return /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(c.schedule)&&Number.isInteger(c.reserve_gb)&&c.reserve_gb>=1&&c.reserve_gb<=1000;
}
function stagePlan(){
  return `<h2>${scheduleName()}</h2><p>${t('Plán začne nejbližším budoucím termínem. První zálohu můžete spustit ručně hned po nastavení.','The schedule starts at the next future time slot. You can also start the first backup manually after setup.')}</p>
    ${planFields(draft)}<div id="reserve-message"></div>`;
}
function capacityProblem(){
  return draft.reserve_gb*1e9>=(mount(draft.target)?.free??0);
}
function stageReview(){
  return `<h2>${t('Zkontrolujte cíl zálohování','Confirm where backups will be stored')}</h2>
    <p>${t('Na cíli připravíme složku Zalohy. Pro první kopii potřebujete místo na všechny soubory i archiv Home Assistantu.','The app will prepare the Zalohy folder. The first copy needs room for all files and the Home Assistant archive.')}</p>
    ${['Home Assistant (.tar)',draft.source,...selectedFolders()].map((name,i)=>`<div class="summary-pair">${icon(i?'folder':'house')}<div>${esc(name)}</div>${icon('arrow')}<div>${esc(draft.target)}/Zalohy/</div></div>`).join('')}
    <div class="fact">${icon('clock')}<div><b>${frequency(draft)}</b><small>${retention(draft)} · ${t('Rezerva','Reserve')} ${amount(draft.reserve_gb)} GB</small></div></div>
    ${report(archiveRisk(),'warn')}
    <label class="choice consent"><input type="checkbox" id="accepted" ${draft.accepted?'checked':''}><span>${t('Ověřil jsem oba disky.','I checked both drives.')} ${fileConsent()}</span></label>`;
}
function readyStep(){
  return `<div class="wizard-lead"><div class="grow">
    <div class="positive">${icon('shield',22)}${t('Cílový disk ověřen','Destination verified')}</div>
    <h2>${t('Zálohování je připravené','Ready to back up')}</h2>
    <p>${t('Soubory a systémové archivy se budou ukládat do','Files and system archives will be stored in')} <code>${esc(state.config.target)}/Zalohy/</code>.</p>
    <p>${recoveryFiles()}</p>
    <p>${state.config.enabled?nextRun():t('Automatické zálohy jsou vypnuté.','Automatic backups are off.')}</p></div>${diskPicture(2)}</div>
    ${report(t('Nastavení je hotové. Po první záloze spusťte kontrolu a vyzkoušejte obnovu do nové složky.','Setup is complete. After the first backup, verify the copy and test restoring into a fresh folder.'))}`;
}
function wizard(){
  if(!draft)beginWizard();
  const heading=state.config.accepted||step===5?setupName():t('První nastavení','First-time setup');
  const pages=[stageFiles,stageDisks,stagePlan,stageReview,()=>`<h2>${t('Připravuji složky záloh','Preparing backup folders')}</h2>${jobProgress()}${logList()}`,readyStep];
  return `<div class="section-head primary-head"><h1>${heading}</h1>${btn('guide','book',recoveryName(),'plain')}</div>
    <section class="wizard">${navSteps()}<div class="wizard-box">
      ${pages[step]()}
      ${setupError?report(localized(setupError),'danger'):''}
      <div id="wizard-warning"></div>
      ${step<2?btn('plan','layers',t('Správa záloh · více disků a místní složky','Manage backups · multiple drives and local folders'),'plain wizard-manager'):''}
      <div class="wizard-bottom">
      ${step<4&&step>0?btn('back','left',t('Zpět','Back'),'plain'):btn('home','grid',t('Přehled','Overview'),'plain')}
      ${step===5?btn('backup','cloud',state.history.length?backupName():t('Spustit první zálohu','Start first backup'),'primary','',!canBackUp()):
        sourceOnly()?btn('save-source','check',t('Uložit zdroj bez cíle','Save source without a destination'),'primary','',busy()):
        step===4?'':btn('next',step===3?'check':'arrow',step===3?t('Uložit nastavení','Save setup'):t('Pokračovat','Continue'),'primary','',true)}
      </div>
    </div></section>`;
}
function wizardControls(){
  const save=$('[data-go=save-source]');
  if(save)save.disabled=busy()||!sourceOnly();
  const next=$('[data-go=next]');
  if(!next)return;
  const changed=step>=2&&(!pairValid()||deviceIds()!==confirmDevices);
  if(changed){
    draft.accepted=false;
    const consent=$('#accepted');if(consent)consent.checked=false;
  }
  $('#wizard-warning').innerHTML=changed?report(t('Připojení disků se změnilo. Vraťte se na krok Disky a zkontrolujte výběr.','Drives changed. Go back to Drives to review your selection.'),'danger'):'';
  const low=step>=2&&capacityProblem();
  if($('#reserve-message'))$('#reserve-message').innerHTML=low?report(t('Zadaná rezerva přesahuje volné místo na cíli.','The chosen reserve exceeds free space on the target.'),'warn'):'';
  next.disabled=busy()||changed||low||(step===1&&!pairValid())||(step>=2&&!validPlan(draft))||(step===3&&!draft.accepted);
}
function advance(){
  wizardControls();
  if(!$('[data-go=next]:enabled'))return;
  if(step===0)selectSingleDrive();
  if(step===1)confirmDevices=deviceIds();
  setupError='';
  if(step===3){
    const ids=JSON.parse(confirmDevices),payload={config:{...draft},devices:ids.slice(0,2)};
    if(selectedFolders().length)payload.local_sources=Object.fromEntries(selectedFolders().map((p,i)=>[p,ids[i+2]]));
    return submit('setup',payload);
  }
  step++;showPage();
}
function updateDraft(el){
  if(page==='wizard'&&step===1&&Object.hasOwn(wizardFolders,el.dataset.localSource)){
    wizardFolders[el.dataset.localSource]=el.checked;
    draft.accepted=false;
    wizardControls();return;
  }
  const config=page==='wizard'?draft:plan;
  if(!config||!['source','target','enabled','schedule','reserve_gb','accepted'].includes(el.id))return;
  config[el.id]=el.type==='checkbox'?el.checked:el.type==='number'?el.valueAsNumber:el.value;
  if(el.id==='source'||el.id==='target'){
    if(el.id==='source')pickedSource=mount(draft.source)?.dev;
    if(!pairValid())draft.target='';
    draft.accepted=false;
    showPage();return;
  }
  if(el.id==='enabled'){
    $('#schedule').disabled=!config.enabled;
    if(!config.enabled&&!config.schedule)config.schedule=$('#schedule').value=state.config.schedule;
  }
  if(page==='wizard')wizardControls();
}
