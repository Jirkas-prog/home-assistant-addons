'use strict';
let draft, step=0, confirmDevices='', setupError='', plan, pickedSource;
const steps=()=>['Restic',t('Disky','Drives'),t('Plán','Schedule'),t('Potvrzení','Review')];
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
  return `<div class="section-head primary-head"><h1>${setupName()}</h1></div>
    <div class="pane"><h2>${t('Nejdřív nastavte zálohování','Set up your backups first')}</h2><p>${t('Vyberte dva různé disky a nastavte čas zálohy.','Choose two separate drives and a backup time.')}</p>
    ${btn('wizard','tune',setupName(),'primary')}</div>`;
}
function stageRestic(){
  return `<div class="wizard-lead"><div class="grow">
    <div class="positive">${icon('ok',19)}${esc(state.restic)} · ${t('Nainstalováno','Installed')}</div>
    <h2>${t('Připravíme obě zálohy','Set up both backups')}</h2>
    <p>${t('Restic je součástí doplňku. Při instalaci jsme ověřili jeho kontrolní součet. Nyní vyberete disky a nastavíte čas zálohování.','Restic is included with this app. Its checksum was verified during installation. Next, choose the drives and set a backup time.')}</p>
    </div>${diskPicture(2)}</div>
    <div class="fact">${icon('house',24)}<div><b>Home Assistant</b>
      <small>${t('Plný archiv .tar pro obnovu po výměně SSD. Obsahuje i tento doplněk. Na systémovém oddílu musí být místo pro dočasnou kopii.','A full .tar for recovery after replacing the SSD. It includes this app. A temporary copy requires free space on the system partition.')}</small></div></div>
    <div class="fact">${icon('layers',24)}<div><b>${t('Datový disk','Data drive')} · Restic</b><small>${t('Po první záloze se ukládají jen nové a změněné bloky. Zálohy Home Assistantu i souborů budou na jednom cílovém disku.','After the first backup, only new and changed blocks are added. Both the Home Assistant archives and your files go to a single destination drive.')}</small></div></div>`;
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
    ${i===1&&state.config.jobs?.length?`<small>${t('Zdroj změníte ve Správci disků.','Edit this source in Drive manager.')}</small>`:''}
    ${d?`${meter(d,24)}<small>${t('Volné místo','Free space')} · ${bytes(d.free)}</small>`:`<small>${t('Vyberte připojený disk.','Select a mounted drive.')}</small>`}</section>`;
}
function pairValid(){
  return !!mount(draft.source)&&diskChoices().some(m=>m.path===draft.target);
}
function deviceIds(){
  return JSON.stringify([mount(draft.source)?.dev,mount(draft.target)?.dev]);
}
function stageDisks(){
  return `<div class="section-head"><h2>${newSource()?t('Vyberte datový disk','Choose a data drive'):t('Vyberte dva různé fyzické disky','Select two separate physical drives')}</h2>
      ${btn('rescan','history',t('Načíst znovu','Refresh'),'plain')}</div>
    <p>${t('Záloha systému se přidá automaticky. Ověřte názvy i kapacitu obou HDD. Doplněk disky neformátuje.','The system archive is included automatically. Check the names and capacities of both drives. The app does not format drives.')}</p>
    <div class="picks">${drivePick(1,state.mounts)}${drivePick(2,diskChoices())}</div>
    ${sourceOnly()?report(t('Uloží se pouze výběr zdroje. Zálohování zůstane vypnuté. Cíl později vyberete ve Správci disků.','Only the source selection will be saved. Backups will stay off. Choose a destination later in Drive manager.')):
      !pairValid()?report(newSource()?t('Vyberte zdroj. Můžete ho uložit i bez cíle.','Select a source. You can save it without a destination.'):t('Potřebujete místní zdroj a samostatný cíl připojený jako Sdílení s právem zápisu.','Choose a local source and a separate writable Share as the destination.'),'warn'):''}
    <details ${state.mounts.length<2||!diskChoices().length?'open':''}><summary>${t('Jak připojit disky v Home Assistantu','How to connect drives in Home Assistant')}</summary>
      <p>${t('V Nastavení → Systém → Úložiště přidejte místní disk. U zdroje zvolte Média nebo Sdílení, u cíle Sdílení. Účel Zálohy je vyhrazený Supervisoru. Nepřesouvejte systémový datový disk.','Add local drives in Settings → System → Storage. Choose Media or Share for the source and Share for the destination. Backup storage is reserved for Supervisor. Do not move the HAOS data disk.')}</p>
      <p>${t('Použijte místní připojení spravované Home Assistantem. Síťové aliasy se nezobrazují. Pro nový prázdný disk doporučujeme ext4. FAT32 omezuje velikost souboru na necelé 4 GiB.','Use local mounts managed by Home Assistant. Network aliases are hidden. We recommend ext4 for a new empty drive. FAT32 limits individual files to less than 4 GiB.')}</p>
    </details>`;
}
function planFields(config){
  return `<div class="field"><label for="enabled">${t('Automatické zálohy','Automatic backups')}<small>${t('Denně podle času Home Assistantu','Daily in Home Assistant local time')}</small></label>
    <input id="enabled" type="checkbox" role="switch" ${config.enabled?'checked':''}></div>
    <div class="field"><label for="schedule">${t('Čas spuštění','Start time')}</label><input id="schedule" type="time" required value="${esc(config.schedule)}" ${config.enabled?'':'disabled'}></div>
    <div class="field"><label for="reserve_gb">${t('Rezerva na cíli (GB)','Free space reserve (GB)')}<small>${t('Ponechat volné · 1 až 1 000 GB','Keep free · 1 to 1,000 GB')}</small></label>
    <input id="reserve_gb" type="number" min="1" max="1000" required value="${esc(config.reserve_gb)}"></div>
    <div class="fact"><span class="seal">${icon('history',23)}</span><div><b>${retention()}</b>
    <small>${t('Jedna verze se může počítat do obou řad. Při nedostatku místa se mažou nejstarší zálohy. Poslední úplná záloha vždy zůstává.','A version can count towards both sets. When space runs low, the oldest backups are removed first. The last complete backup is always kept.')}</small></div></div>`;
}
function validPlan(c){
  return /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(c.schedule)&&Number.isInteger(c.reserve_gb)&&c.reserve_gb>=1&&c.reserve_gb<=1000;
}
function stagePlan(){
  return `<h2>${planName()}</h2><p>${t('Plán začne nejbližším budoucím termínem. První zálohu můžete spustit ručně hned po nastavení.','The schedule starts at the next future time slot. You can also start the first backup manually after setup.')}</p>
    ${planFields(draft)}<div id="reserve-message"></div>`;
}
function capacityProblem(){
  return draft.reserve_gb*1e9>=(mount(draft.target)?.free??0);
}
function stageReview(){
  return `<h2>${t('Zkontrolujte cíl zálohování','Confirm where backups will be stored')}</h2>
    <p>${t('Vytvoříme repozitář a klíč k obnově. Pokud už úložiště existuje, nejdřív ověříme jeho původ, strukturu a historii.','We will create a repository and recovery key. If a repository already exists, we will verify its identity, structure and history first.')}</p>
    <div class="summary-pair">${icon('house')}<div>Home Assistant + ${esc(draft.source)}</div>${icon('arrow')}<div>${esc(draft.target)}/ResticBackup/</div></div>
    <div class="fact">${icon('clock')}<div><b>${draft.enabled?t('Denně v ','Daily at ')+esc(draft.schedule):t('Pouze ručně','Manual only')}</b><small>${retention()} · ${t('Rezerva','Reserve')} ${amount(draft.reserve_gb)} GB</small></div></div>
    ${report(archiveRisk(),'warn')}
    <label class="choice consent"><input type="checkbox" id="accepted" ${draft.accepted?'checked':''}><span>${t('Ověřil jsem oba disky a souhlasím s uložením archivu a klíče pro obnovu bez hesla.','I have checked both drives and agree to store the archive and recovery key for passwordless recovery.')}</span></label>`;
}
function readyStep(){
  return `<div class="wizard-lead"><div class="grow">
    <div class="positive">${icon('shield',22)}${t('Repozitář ověřen','Repository verified')}</div>
    <h2>${t('Restic je připraven','Restic is ready')}</h2>
    <p>${t('Klíč k obnově a nouzový návod najdete ve složce','The recovery key and emergency instructions are in')} <code>${esc(state.config.target)}/ResticBackup/</code>.</p>
    <p>${state.config.enabled?nextRun():t('Automatické zálohy jsou vypnuté.','Automatic backups are off.')}</p></div>${diskPicture(2)}</div>
    ${report(t('Nastavení je hotové. Po první záloze spusťte kontrolu a vyzkoušejte obnovu do nové složky.','Setup is complete. After the first backup, verify the repository and test restoring into a fresh folder.'))}`;
}
function wizard(){
  if(!draft)beginWizard();
  const heading=state.config.accepted||step===5?setupName():t('První nastavení','First-time setup');
  const pages=[stageRestic,stageDisks,stagePlan,stageReview,()=>`<h2>${t('Nastavuji Restic','Setting up Restic')}</h2>${jobProgress()}${logList()}`,readyStep];
  return `<div class="section-head primary-head"><h1>${heading}</h1>${btn('guide','book',recoveryName(),'plain')}</div>
    <section class="wizard">${navSteps()}<div class="wizard-box">
      ${pages[step]()}
      ${setupError?report(localized(setupError),'danger'):''}
      <div id="wizard-warning"></div>
      ${step<2?btn('drives','hdd',step===1?t('Přidat více disků','Add multiple drives'):t('Přidat více disků nebo uložit zdroj bez cíle','Add multiple drives or save a source without a destination'),'plain wizard-manager'):''}
      <div class="wizard-bottom">
      ${step<4&&step>0?btn('back','left',t('Zpět','Back'),'plain'):btn('home','grid',t('Přehled','Overview'),'plain')}
      ${step===5?btn('backup','cloud',state.history.length?backupName():t('Spustit první zálohu','Start first backup'),'primary','',busy()||!state.ready):
        sourceOnly()?btn('save-source','check',t('Uložit zdroj bez cíle','Save source without a destination'),'primary','',busy()):
        step===4?'':btn('next',step===3?'check':'arrow',step===3?t('Nastavit Restic','Set up Restic'):t('Pokračovat','Continue'),'primary','',true)}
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
  if(step===3)return submit('setup',{config:{...draft},devices:JSON.parse(confirmDevices)});
  step++;showPage();
}
function updateDraft(el){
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
  else if($('#save-plan'))$('#save-plan').disabled=busy()||!validPlan(config);
}
