'use strict';
Object.assign(I,{
  pause:'M8 5v14m8-14v14',play:'M6 4l13 8-13 8z',
  remove:'M4 7h16M9 7V4h6v3m-9 0 1 14h10l1-14m-8 4v6m4-6v6',
  edit:'M4 16 16 4q1-1 2 0l2 2q1 1 0 2L8 20l-5 1zM14 6l4 4',
  replace:'M3 7h17m-5-5 5 5-5 5M21 17H4m5 5-5-5 5-5',
  openStorage:'M14 4h6v6m0-6L10 14m0-9H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-5'
});
Object.assign(messages,{
  'Drive no longer available. Rescan and confirm again.':'Disk už není dostupný. Načtěte seznam znovu a potvrďte výběr.',
  'Storage name already in use.':'Tento název už používá jiné úložiště.',
  'Choose a name using letters, numbers and underscores.':'Použijte písmena bez diakritiky, číslice a podtržítka.',
  'Home Assistant could not mount the drive. Check Storage and the Supervisor log.':'Home Assistant nedokázal disk připojit. Zkontrolujte Úložiště a protokol Supervisoru.',
  'Wait for the current operation to finish.':'Počkejte na dokončení aktuální operace.',
  'Invalid backup jobs':'Neplatný seznam disků.',
  'Invalid backup job':'Neplatné nastavení zálohy.',
  'Invalid job source or destination':'Zkontrolujte cesty ke zdrojovému a cílovému disku.',
  'Duplicate backup job':'Tato dvojice disků už je v seznamu.',
  'A backup disk cannot also be a source.':'Zálohovací disk nelze současně použít jako zdroj.',
  'Select physically separate source and backup drives.':'Vyberte dva fyzicky oddělené disky.',
  'Drive selection changed. Review the connected drives.':'Připojení se změnilo. Zkontrolujte výběr disků.',
  'Backup disk changed before setup finished.':'Během nastavení se změnil zálohovací disk.',
  'Confirm that the backup disk will contain readable secrets.':'Potvrďte, že rozumíte rizikům obnovy bez hesla.',
  'Drive settings saved':'Nastavení záloh je uloženo.'
});
const addDriveName=()=>t('Přidat zdroj','Add source');
const waitName=()=>t('Čeká na cíl','Awaiting destination');
const sharedFolderPaths=['/media','/share'];
const sharedFolderScope=()=>t('Obsah vybraných sdílených složek /media a /share se kopíruje na zálohovací disk samostatně, mimo archiv Home Assistantu (.tar). Kopie vynechá připojené disky, symbolické odkazy a cíl zálohy.','The contents of the selected shared folders (/media and /share) are copied separately to the backup drive, outside the Home Assistant archive (.tar). Mounted drives, symbolic links and the backup destination are skipped.');
function folderAvailable(path){
  const folder=mount(path);
  return !!folder&&folder.available!==false&&folder.readable!==false;
}
const shortPath=path=>path?.split('/').pop()||'';
const distinct=values=>[...new Set(values.filter(Boolean))];
const pathsBy=key=>distinct(state.jobs.map(j=>j[key]));
const jobSources=r=>r.sources||[r.source];
const jobTarget=r=>r.target||state.config.target;
const replaceName=()=>t('Vyměnit disk','Replace drive');
const versionsFor=(source,target)=>state.history.filter(r=>jobTarget(r)===target&&jobSources(r).includes(source));
const hasPair=(source,target)=>state.jobs.some(j=>j.source===source&&j.target===target);
const waitingSourceIndex=path=>state.jobs.findIndex(j=>j.source===path&&!j.target);
const chooseDestination=()=>t('Vybrat cíl','Choose destination');
const noTarget=()=>t('Cíl připojím později','Connect a destination later');
const cancelButton=()=>btn('close',null,t('Zrušit','Cancel'),'plain');
const selectedDevices=jobs=>Object.fromEntries(distinct(jobs.flatMap(j=>[j.source,j.target])).filter(mount).map(path=>[path,mount(path).dev]));
let editing;
const driveIdentity=d=>d&&JSON.stringify([d.dev,d.total,d.filesystem,d.writable]);
const driveListKey=data=>JSON.stringify([...(data?.mounts||[]),...(data?.local_folders||[])].map(d=>[d.path,driveIdentity(d)]));
function detectedPartitions(){
  const rows=[];
  if(state.discovery?.status!=='ok')return rows;
  for(const drive of state.discovery.drives){
    const partitions=drive.partitions.length?drive.partitions:[{status:'empty'}];
    for(const part of partitions){
      // The regular list already includes mounted, usable drives.
      if(part.path&&(mount(part.path)?.writable||pathsBy('source').includes(part.path)))continue;
      const title=[drive.model||t('Disk','Drive'),drive.size?bytes(drive.size):'',drive.bus].filter(Boolean).join(' · ');
      const detail=[part.name,part.filesystem,partitions.length>1&&part.size?bytes(part.size):'',part.path].filter(Boolean).join(' · ');
      const status={
        unmounted:t('Připojte oddíl jako Sdílení se zápisem.','Mount this partition as a writable Share.'),
        media:t('Média slouží pouze jako zdroj. Pro cíl použijte Sdílení.','Media can only be a source. Use Share for a destination.'),
        readonly:t('Pouze pro čtení. Zkontrolujte oprávnění a stav disku.','Read only. Check the drive health and write permissions.'),
        writable:t('Čekám na zpřístupnění disku v doplňku.','Waiting for the drive to appear in the app.'),
        in_use:t('Oddíl se již používá jinde. Zkontrolujte jeho využití v Úložišti.','Already in use elsewhere. Check its usage in Storage.'),
        unsupported:t('Tento souborový systém není podporován. Vyberte jiný oddíl.','Unsupported filesystem. Choose a different partition.'),
        empty:t('Bez rozpoznaného oddílu. Před jakoukoli změnou ověřte obsah disku na počítači.','No recognized partition. Check the contents on a computer before making changes.')
      };
      const reason=Object.hasOwn(status,part.status)?status[part.status]:t('Ověřte připojení oddílu v Úložišti.','Check the partition in Storage.');
      const token=state.discovery.can_mount&&part.status==='unmounted'&&/^[a-f0-9]+$/i.test(part.mount_token||'')?part.mount_token:'';
      rows.push({title,detail,reason,token,size:drive.size});
    }
  }
  return rows;
}
function storageGuide(){
  const label=t('Otevřít Úložiště v Home Assistantu','Open Home Assistant storage');
  return `<ol class="mount-steps">
    <li>${t('V Home Assistantu otevřete <b>Nastavení → Systém → Úložiště → Přidat úložiště → Místní disk</b>.','In Home Assistant, go to <b>Settings → System → Storage → Add storage → Local disk</b>.')}</li>
    <li>${t('Podle modelu a velikosti ověřte správný disk. Vyberte jeho existující oddíl a zadejte název, třeba <b>Backup</b>.','Check the model and capacity. Select the existing partition and enter a name such as <b>Backup</b>.')}</li>
    <li>${t('Pro cíl zvolte <b>Sdílení</b>, vypněte <b>Pouze pro čtení</b> a uložte. Účel <b>Zálohy</b> je vyhrazený Supervisoru. Zdroj může být i v Médiích.','For a destination, choose <b>Share</b>, turn off <b>Read-only</b> and save. <b>Backup</b> is reserved for Supervisor. A source may also use Media.')}</li>
    <li>${t('V otevřeném výběru zvolte jako zálohovací disk <b>/share/Backup</b>. Výběr otevřete také ve <b>Správě záloh</b> přes <b>Vybrat cíl</b> u uloženého zdroje nebo přes <b>Přidat zdroj</b>.','Choose <b>/share/Backup</b> as the backup drive. You can also open the selector in <b>Manage backups</b> using <b>Choose destination</b> for a saved source or <b>Add source</b> for a new one.')}</li>
  </ol>
  <p>${t('Pro zálohu použijte jiný fyzický disk. Neformátujte ho a nepoužívejte volbu <b>Přesunout datový disk</b>. Mohli byste přijít o data.','Use a separate physical drive for backups. To avoid losing data, do not format it or use <b>Move data disk</b>.')}</p>
  ${state.native?.preview?'':`<a class="open-storage" href="/config/storage" target="_blank" rel="noopener noreferrer">${icon('openStorage',17)}${label}</a>`}`;
}
function discoveryRows(hasTarget){
  const rows=detectedPartitions();
  const status=state.discovery?.status;
  const hint=status==='pending'?t('Vyhledávám připojené disky…','Looking for connected drives…'):
    status==='unavailable'?t('Přehled hardwaru není dostupný. Připojené svazky můžete dál vybírat.','Hardware inventory is unavailable. You can still select mounted volumes.'):
    !hasTarget?t('Chybí zapisovatelný cíl v /share. Připojte další místní disk jako Sdílení.','No writable destination in /share. Mount a separate local drive as a Share.'):'';
  return `${hint?`<div class="discovery-hint">${icon('info',17)}<span>${hint}</span></div>`:''}
    ${rows.map(r=>`<div class="found-drive">${icon('hdd',20)}<div><b>${esc(r.title)}</b>${r.detail?`<small>${esc(r.detail)}</small>`:''}<span>${r.reason}</span>
      ${r.token?`<button type="button" class="soft" data-mount="${esc(r.token)}" ${busy()?'disabled':''}>${icon('plus',17)}${t('Připojit jako Sdílení','Mount as Share')}</button>`:''}</div></div>`).join('')}`;
}
function discoveryPanel(hasTarget){
  return `<section class="drive-discovery">
    <div class="discovery-results" role="status">${discoveryRows(hasTarget)}</div>
    <details class="mount-guide"><summary>${t('Jak zpřístupnit disk pro zálohování','How to make a drive available for backups')}</summary>${storageGuide()}</details>
  </section>`;
}
let mountReview;
function cancelMount(){
  mountReview?.form.remove();
  mountReview=undefined;
}
function openMount(button){
  if(busy())return;
  const row=detectedPartitions().find(r=>r.token&&r.token===button.dataset.mount);
  if(!row)return;
  cancelMount();
  const form=document.createElement('form');
  form.className='mount-editor';
  const name=Math.abs(row.size/1e12-6)<.5?'Drive_6TB':'Drive_Backup';
  form.innerHTML=`<h3>${t('Připojit oddíl pro zápis','Mount partition for writing')}</h3>
    <b>${esc(row.title)}</b><small>${esc(row.detail)}</small>
    <label for="mount-name">${t('Název úložiště','Storage name')}</label>
    <input id="mount-name" type="text" required maxlength="48" autocomplete="off" spellcheck="false" value="${name}" aria-describedby="mount-path mount-note">
    <code id="mount-path"></code>
    <p id="mount-note">${t('Home Assistant připojí existující oddíl jako Sdílení. Zachová soubory a disk nebude formátovat. K datům mohou přistupovat další doplňky a případně i uživatelé Samby. Záloha se tím nespustí.','Home Assistant will mount the existing partition as a Share and keep its files without formatting. Other apps and potentially Samba users can access the data. This will not start a backup.')}</p>
    <div class="mount-result" role="status"></div>
    <div class="mount-actions"><button type="button" class="plain" data-cancel>${t('Zrušit','Cancel')}</button>
    <button type="submit" class="primary">${t('Potvrdit připojení','Confirm mount')}</button></div>`;
  button.closest('.drive-discovery').querySelector('.mount-guide').before(form);
  const input=form.querySelector('input');
  mountReview={form,input,row,page,inDialog:dlg.contains(form)};
  form.querySelector('[data-cancel]').onclick=()=>{cancelMount();if(button.isConnected)button.focus()};
  input.oninput=()=>{mountReview.error='';updateMount()};
  form.onsubmit=submitMount;
  updateMount();
  input.focus();
}
function updateMount(){
  const review=mountReview;
  if(!review)return;
  const {row,form,input,path,posting,error}=review;
  if(!form.isConnected||review.page!==page||review.inDialog&&!dlg.open)return cancelMount();
  const name=input.value,valid=/^[A-Za-z0-9_]{1,48}$/.test(name);
  const submit=form.querySelector('[type=submit]'),dismiss=form.querySelector('[data-cancel]');
  input.disabled=Boolean(posting||path);
  dismiss.disabled=!!posting;
  form.querySelector('code').textContent=valid?'/share/'+name:'';
  const taken=state.mounts.some(d=>shortPath(d.path).toLowerCase()===name.toLowerCase());
  const status=form.querySelector('.mount-result');
  if(path){
    const ready=mount(path)?.writable&&!pathsBy('source').includes(path);
    dismiss.textContent=t('Zavřít','Close');
    status.textContent=ready?t('Disk je připojený. Vyberte jej jako cíl a zkontrolujte zdroj.','Drive mounted. Select it as the destination and check the source.'):
      t('Připojení bylo přijato. Čekám na zpřístupnění disku. Pokud se neobjeví, zkontrolujte Úložiště.','Mount request accepted. Waiting for the drive. Check Storage if it does not appear.');
    submit.textContent=t('Vybrat jako cíl','Use as destination');
    submit.disabled=!ready||busy();
    return;
  }
  const available=detectedPartitions().some(r=>r.token===row.token&&r.title===row.title&&r.detail===row.detail);
  const warning=!available?localized('Drive no longer available. Rescan and confirm again.'):
    !valid?localized('Choose a name using letters, numbers and underscores.'):
    taken?localized('Storage name already in use.'):error;
  status.textContent=posting?t('Připojuji oddíl…','Mounting partition…'):warning||'';
  submit.disabled=busy()||!!posting||!available||!valid||taken;
}
async function submitMount(event){
  event.preventDefault();
  updateMount();
  const review=mountReview;
  if(!review||review.form!==event.target||review.form.querySelector('[type=submit]').disabled)return;
  if(review.path){
    const {path,inDialog}=review;
    cancelMount();
    if(inDialog){
      const select=$('#pair-target');
      select.value=path;
      select.dispatchEvent(new Event('change',{bubbles:true}));
      select.focus();
    }else if(page==='wizard'){
      const select=$('#target');
      select.value=path;
      updateDraft(select);
    }else{
      const waiting=state.jobs.filter(j=>!j.target);
      openPair(waiting.length===1?state.jobs.indexOf(waiting[0]):-1,null,path);
    }
    return;
  }
  sending=true;++sequence;pending?.abort();clearTimeout(poll);
  review.posting=true;updateMount();
  const name=review.input.value;
  try{
    await request('mount-drive',{name,token:review.row.token},AbortSignal.timeout(90000));
    review.path='/share/'+name;
  }catch(e){
    review.error=e.name==='TimeoutError'?t('Připojení trvá déle. Před dalším pokusem zkontrolujte Úložiště.','Mounting is taking longer. Check Storage before retrying.'):e.message;
  }finally{
    sending=false;review.posting=false;
    await refresh(true);
    updateMount();
  }
}
document.addEventListener('click',e=>{
  const button=e.target.closest('[data-mount]');
  if(button)openMount(button);
});
dlg.addEventListener('close',()=>{if(mountReview?.inDialog)cancelMount()});
function driveNotice(j){
  if(state.replacement?.source===j.source)return [t('Probíhá výměna','Replacing drive'),'wait'];
  if(state.changed_sources?.includes(j.source))return [t('Jiný zdrojový disk','Source changed'),'bad'];
  if(needsFileConsent())return [awaitingConsent(),'wait'];
  if(isLocalFolder(j.source)&&!folderAvailable(j.source))return [t('Složka nedostupná','Folder unavailable'),'bad'];
  if(!mount(j.source)||j.target&&!mount(j.target))return [disconnected(),'bad'];
  if(!j.target)return [waitName(),'wait'];
  if(state.targets[j.target]==='offline')return [t('Zkontrolujte připojení disků','Check drive connections'),'bad'];
  if(state.targets[j.target]==='pending')return [t('Ověřit cíl','Verify target'),'wait'];
  return [];
}
function volumeAction(path){
  if(waitingSourceIndex(path)>=0)return chooseDestination();
  if(pathsBy('target').includes(path))return addDriveName();
  if(pathsBy('source').includes(path))return t('Přidat cíl','Add destination');
  return t('Použít jako zdroj','Use as source');
}
function volumeRow(d,i){
  const source=pathsBy('source').includes(d.path),target=pathsBy('target').includes(d.path);
  const role=target?t('Cíl','Target'):source?t('Zdroj','Source'):t('Volný','Unused');
  return `<div class="volume-row disk${target?2:1}">
    <div class="endpoint">${icon(target?'shield':'hdd',22)}<div><b>${esc(d.path)}</b>
    <small>${role} · ${d.writable?t('Čtení a zápis','Read and write'):t('Pouze čtení','Read only')}</small></div></div>
    <div class="volume-meter">${meter(d,36)}</div>
    <span>${bytes(d.free)} ${t('volno','free')}</span>
    ${btn('pair-volume-'+i,'plus',volumeAction(d.path),'plain','',settingsLocked())}</div>`;
}
function drivesPage(){
  const s=state.system;
  return `<div class="section-head primary-head"><h1>${storageName()}</h1>${btn('plan','layers',planName(),'soft')}</div>
    ${state.job.running?jobBand():''}
    ${state.warning?report(localized(state.warning),'danger'):''}
    <section class="managed-system disk0">
      ${diskPicture(0)}<div class="grow"><h2>Home Assistant <small> · HAOS</small></h2>
      <p>${t('Systémový disk · Nastavení archivu a místních složek najdete ve Správě záloh.','System drive · Set up the archive and local folders in Manage backups.')}</p></div>
      <div class="volume-meter">${meter(s,36)}</div>${btn('disk0','info','','',t('Co archiv obsahuje','Archive contents'))}</section>
    <div class="section-head"><h2>${t('Dostupné disky','Available drives')} <small> · ${state.mounts.length}</small></h2>${btn('rescan','scan',t('Načíst znovu','Rescan'),'plain','',busy())}</div>
    <section class="drive-table">${state.mounts.map(volumeRow).join('')||`<div class="no-drives"><p>${t('Žádný další místní disk není připojený.','No additional local drive is mounted.')}</p></div>`}</section>
    ${discoveryPanel(state.mounts.some(d=>d.writable&&!pathsBy('source').includes(d.path)))}
    ${btn('drive-help','help',t('Jak připojit disk','How to connect a drive'),'plain')}`;
}
function driveHelp(){
  modal(t('Připojení disků','Connecting drives'),`${storageGuide()}
    <p>${t('Pro další záložní disk přidejte stejný zdroj s jiným cílem. Každý zdroj má vlastní složku. Zdroje se společným cílem sdílejí jeden systémový archiv. Odebráním dvojice data nesmažete.','For a second backup drive, add the same source with a different destination. Each source gets its own folder. Sources sharing a destination use one system archive. Removing a pair leaves the data in place.')}</p>
    <p>${t('Automatické zálohy zapnete ve Správě záloh v části Plán a uchování verzí. Rezerva se počítá pro každý cíl zvlášť.','Enable automatic backups under Manage backups → Schedule and retention. The reserve applies separately to each destination.')}</p>`,
    btn('plan','layers',planName(),'primary'));
}
function selectedPairFolders(){
  return [...dlg.querySelectorAll('#pair-folders:not([hidden]) input:checked')].map(input=>input.value);
}
function openPair(index=-1,disk=null,selectedTarget=''){
  const job=state.jobs[index],isTarget=disk&&pathsBy('target').includes(disk.path);
  const source=job?.source||(disk&&!isTarget?disk.path:''),target=selectedTarget||job?.target||(isTarget?disk.path:'');
  const addFolder=!job&&isLocalFolder(source)&&!!selectedTarget;
  const folders=sharedFolderPaths.filter(folderAvailable);
  editing={index,baseline:JSON.stringify(state.config),source:driveIdentity(mount(source)),target:driveIdentity(mount(target)),
    folders:new Map(folders.map(path=>[path,driveIdentity(mount(path))]))};
  const title=job?(job.target?t('Upravit zdroj a cíl','Edit source and destination'):chooseDestination()):
    addFolder?t('Přidat sdílenou složku','Add shared folder'):disk?volumeAction(disk.path):addDriveName();
  modal(title,`
    <label for="pair-source">${t('Zdroj dat','Data source')}</label>
    <select id="pair-source" ${addFolder?'disabled':''}></select>
    <p id="folder-scope" hidden>${sharedFolderScope()}</p>
    <label for="pair-target">${t('Zálohovací disk','Backup destination')}</label>
    <select id="pair-target" ${addFolder?'disabled':''}></select><div id="pair-capacity" class="disk2"></div>
    ${addFolder?'':discoveryPanel(true)}
    <div id="pair-options">
      <label class="choice" ${addFolder?'hidden':''}><input id="pair-enabled" type="checkbox" ${!job?.target||job.enabled?'checked':''}><span>${t('Zálohovat tento zdroj','Back up this source')}</span></label>
      <fieldset id="pair-folders" hidden>
        <legend>${t('Sdílené složky Home Assistantu','Home Assistant shared folders')}</legend>
        <p>${sharedFolderScope()}</p>
        ${folders.map(path=>`<label class="choice"><input type="checkbox" id="pair-${path.slice(1)}" value="${path}" checked>
          <span>${sourceLabel(path)} · <bdi dir="ltr">${path}</bdi></span></label>`).join('')}
      </fieldset>
      <div id="pair-consent">${report(archiveRisk(),'warn')}
      <label class="choice"><input id="pair-accept" type="checkbox"><span>${fileConsent()}</span></label></div>
    </div><div id="pair-hint"></div>`,
    cancelButton()+btn('pair-save','check',addFolder?t('Přidat','Add'):t('Uložit','Save'),'primary','',true));
  fillPair(source,target);
  pairControls();
}
function fillPair(source,target){
  const sources=[...state.mounts,...(state.local_folders||[])].filter(d=>!pathsBy('target').includes(d.path));
  const choices=state.mounts.filter(d=>d.writable&&d.dev!==mount(source)?.dev&&!pathsBy('source').includes(d.path));
  editing.hasTarget=!!choices.length;
  // Keep a disconnected selection visible and blocked until the user reviews it.
  if(source&&!sources.some(d=>d.path===source))sources.push({path:source});
  if(target&&!choices.some(d=>d.path===target))choices.push({path:target});
  const sourceSelect=$('#pair-source');
  sourceSelect.innerHTML=options(sources,source);
  sourceSelect.options[0].textContent=t('Vyberte disk nebo sdílenou složku','Choose a drive or shared folder');
  for(const entry of sourceSelect.options)if(isLocalFolder(entry.value))entry.textContent=sourceLabel(entry.value)+' · '+entry.value;
  $('#folder-scope').hidden=!isLocalFolder(source);
  const select=$('#pair-target');
  select.innerHTML=options(choices,target);
  select.options[0].textContent=isLocalFolder(source)?t('Vyberte zálohovací disk','Choose a backup drive'):noTarget();
  editing.list=driveListKey(state);
  editing.discovery=null;
}
function pairControls(){
  if(!dlg.open||!$('#pair-source'))return;
  const source=$('#pair-source').value,target=$('#pair-target').value;
  if(editing.list!==driveListKey(state))fillPair(source,target);
  const inventory=JSON.stringify([state.discovery,busy()]);
  if(editing.discovery!==inventory){
    const discovered=dlg.querySelector('.discovery-results');
    if(discovered)discovered.innerHTML=discoveryRows(editing.hasTarget);
    editing.discovery=inventory;
  }
  const job=state.jobs[editing.index],dest=mount(target);
  const consent=!!target&&(source!==job?.source||target!==job?.target||!state.config.accepted||state.targets[target]==='pending');
  $('#pair-options').hidden=!target;
  // Keep the original inputs and their checked state across polls and target changes.
  $('#pair-folders').hidden=!editing.folders.size||!!job?.target||!source||isLocalFolder(source)||
    !dest?.writable||pathsBy('target').includes(target)||!$('#pair-enabled').checked;
  const extra=selectedPairFolders();
  $('#pair-consent').hidden=!consent;
  $('#pair-capacity').innerHTML=dest?meter(dest):'';
  if(source&&editing.source!==driveIdentity(mount(source)))editing.source=null;
  if(target&&editing.target!==driveIdentity(dest))editing.target=null;
  const changed=editing.baseline!==JSON.stringify(state.config)||editing.source===null||editing.target===null||
    extra.some(path=>!folderAvailable(path)||editing.folders.get(path)!==driveIdentity(mount(path)));
  if(changed)$('#pair-accept').checked=false;
  const duplicate=state.jobs.some((j,i)=>i!==editing.index&&j.source===source&&j.target===target);
  let error='';
  if(changed)error=t('Připojení nebo nastavení se změnilo. Otevřete výběr znovu.','Drives or settings changed. Reopen this dialog.');
  else if(duplicate)error=localized('Duplicate backup job');
  else if(source&&!mount(source)||target&&!dest?.writable)error=disconnected();
  else if(target&&(mount(source)?.dev===dest.dev||extra.some(path=>mount(path).dev===dest.dev)||pathsBy('source').includes(target)))error=localized('Select physically separate source and backup drives.');
  else if(isLocalFolder(source)&&!target)error=t('Pro sdílenou složku vyberte zálohovací disk.','Select a backup drive for the shared folder.');
  else if(!$('#pair-source').options[1])error=t('Připojte zdrojový disk a načtěte seznam znovu.','Connect a source drive and rescan.');
  const hint=target?`${t('Složka záloh','Backup folder')} · ${target}/Zalohy/`:t('Uloží se pouze výběr zdroje. Na disky se zatím nebude zapisovat.','Only the source selection will be saved. No data will be written to the drives.');
  $('#pair-hint').innerHTML=error?report(error,'danger'):`<p>${esc(hint)}</p>`;
  $('[data-go=pair-save]').disabled=settingsLocked()||!!error||!source||(consent&&!$('#pair-accept').checked);
}
function savePairs(jobs){
  const {enabled,schedule,reserve_gb}=state.config;
  const accepted=jobs.some(j=>j.target);
  return submit('manage',{config:{jobs,schedule,reserve_gb,accepted,enabled:enabled&&jobs.some(j=>j.enabled)},devices:selectedDevices(jobs)});
}
function driveAction(a){
  if(needsFileConsent()&&!a.startsWith('pair-replace-'))return;
  if(busy())return;
  const index=Number(a.split('-').pop());
  if(a.startsWith('pair-replace-')){
    const job=state.jobs[index],version=job&&versionsFor(job.source,job.target)[0];
    if(version&&!isLocalFolder(job.source))restoreDialog(version,job.source);
    return;
  }
  if(a==='pair-add')return openPair();
  if(a.startsWith('pair-volume-')){
    const selected=state.mounts[index];
    if(!selected)return;
    navigate('plan');
    return openPair(waitingSourceIndex(selected.path),selected);
  }
  if(a.startsWith('pair-edit-'))return openPair(index);
  const jobs=state.jobs.map(j=>({...j}));
  if(a==='pair-save'){
    pairControls();
    if($('[data-go=pair-save]').disabled)return;
    const source=$('#pair-source').value,target=$('#pair-target').value;
    // A source selected via Add source can already be waiting for its first destination.
    const index=editing.index<0&&target?waitingSourceIndex(source):editing.index;
    jobs[index<0?jobs.length:index]={source,target,enabled:!!target&&$('#pair-enabled').checked};
    for(const folder of selectedPairFolders())jobs.push({source:folder,target,enabled:true});
    return savePairs(jobs);
  }
  if(a.startsWith('pair-toggle-')){
    jobs[index].enabled=!jobs[index].enabled;
    return savePairs(jobs);
  }
  if(a.startsWith('pair-remove-')){
    editing={index,baseline:JSON.stringify(state.config)};
    const job=jobs[index];
    return modal(t('Odebrat ze zálohování?','Remove from backups?'),`<p>${esc(job.source)} → ${esc(job.target||waitName())}</p>
      <p>${t('Soubory i staré zálohy zůstanou na disku. Historii odebraného cíle zobrazíte opětovným přidáním.','Files and existing backups stay on the drive. Add a removed destination again to see its history.')}</p>`,
      cancelButton()+btn('pair-confirm','remove',t('Odebrat','Remove'),'primary'));
  }
  if(a==='pair-confirm'){
    if(editing.baseline!==JSON.stringify(state.config))return dlg.close();
    jobs.splice(editing.index,1);
    return savePairs(jobs);
  }
}
document.addEventListener('change',e=>{
  if(e.target.id==='pair-source'){
    const source=e.target.value,target=$('#pair-target').value;
    editing.source=driveIdentity(mount(source));
    const same=target&&mount(source)?.dev===mount(target)?.dev;
    if(same)editing.target=undefined;
    $('#pair-accept').checked=false;
    fillPair(source,same?'':target);
    pairControls();
  }else if(e.target.id==='pair-target'){
    editing.target=driveIdentity(mount(e.target.value));
    $('#pair-accept').checked=false;
    pairControls();
  }
  else if(e.target.id==='pair-enabled'||e.target.closest('#pair-folders')){
    $('#pair-accept').checked=false;
    pairControls();
  }else if(e.target.id==='pair-accept')pairControls();
});

function restorePlan(){
  const j=state.job;
  return !state.replacement&&j.action==='plan-restore'&&j.status==='success'&&j.plan;
}
function planBand(){
  const p=restorePlan();
  return `<section class="success-band replace-summary ${p.fits?'':'danger'}">
    <div class="seal">${icon(p.fits?'verify':'info',25)}</div>
    <div class="grow"><h2>${t('Kontrola náhradního disku','Replacement drive check')}</h2>
    <p>${esc(p.source)} → ${esc(p.destination)} · ${bytes(p.required)} ${t('potřeba','required')}</p></div>
    ${btn('review-replacement','right',t('Zobrazit výsledek','Review result'),'soft','',busy())}</section>`;
}
function planReview(){
  const p=restorePlan();
  if(!p||busy())return;
  reviewedPlan=p;
  const disk=mount(p.destination);
  const figures=[
    [t('Velikost dat','Data size'),bytes(p.bytes)],
    [t('Počet položek','Items'),amount(p.items)],
    [t('Potřeba včetně rezervy','Required with headroom'),bytes(p.required)],
    [t('Volné místo při kontrole','Free space at check'),bytes(p.free)]
  ];
  const difference=bytes(Math.abs(p.free-p.required));
  const result=p.fits?t(`Po obnově by mělo zbýt přibližně ${difference} nad rámec rezervy.`,`Estimated space left after the restore and reserve is ${difference}.`):
    p.reason==='inodes'?t('Na disku není dost volných míst pro jednotlivé soubory a složky (inode). Vyberte jiný disk.','The drive lacks enough free inodes for all files and folders. Choose another drive.'):
    t(`Na náhradním disku chybí ${difference}. Vyberte jiný disk.`,`The replacement drive needs ${difference} more space. Choose another drive.`);
  modal(t('Kontrola náhradního disku','Replacement drive check'),`
    <p>${t('Verze zálohy','Backup version')} · ${date(p.time)} · ${esc(p.target)}</p>
    <div class="summary-pair">${icon('hdd')}<span>${esc(p.source)}</span>${icon('arrow')}<b>${esc(p.destination)}</b></div>
    <dl class="replacement-sizes">${figures.map(([name,value])=>`<dt>${name}</dt><dd>${value}</dd>`).join('')}</dl>
    ${disk?.filesystem?`<small>${t('Souborový systém','Filesystem')} · ${esc(disk.filesystem)}</small>`:''}
    ${report(result,p.fits?'info':'danger')}
    ${p.needs_marker&&p.fits?report(t('Po ověření dat doplněk vytvoří prázdný skrytý soubor .ha-restic-volume-… pro rozpoznání disku po přepojení. Na disku ho ponechte.','After verification the app creates an empty hidden .ha-restic-volume-… file to recognize this drive after remounting. Keep it on the drive.')):''}
    ${p.fits?`<p>${t('Před zápisem se vypne celý plán zálohování. Po ověření dat připojíte disk pod původní cestou a plán zapnete ručně.','The entire backup schedule will turn off before writing. After verification, reconnect the drive at the original path and re-enable the schedule manually.')}</p>
      <label class="choice"><input type="checkbox" id="confirm-replacement"><span>${t('Potvrzuji obnovu do kořene prázdného disku','I confirm restoring to the root of the empty drive')} <b>${esc(p.destination)}</b>.</span></label>`:''}
    <div id="review-warning" role="status"></div>`,
    btn('change-replacement','left',t('Změnit výběr','Change selection'),'plain')+
    (p.fits?btn('write-replacement','restore',t('Obnovit na disk','Restore to drive'),'primary','',true):cancelButton()));
  reviewControls();
}
function reviewControls(){
  if(!dlg.open||!$('#review-warning'))return;
  const p=reviewedPlan,current=restorePlan();
  const disk=destinations(p.target,true).find(d=>d.path===p.destination&&d.dev===p.expected_device);
  const valid=current&&current.token===p.token&&disk&&hasPair(p.source,p.target)&&
    versionsFor(p.source,p.target).some(r=>r.id===p.id)&&(!p.fits||disk.free>=p.required);
  const confirm=$('#confirm-replacement');
  if(confirm){
    if(!valid||busy())confirm.checked=false;
    confirm.disabled=!valid||busy();
    $('[data-go=write-replacement]').disabled=confirm.disabled||!confirm.checked||!p.token||p.fits!==true;
  }
  $('#review-warning').innerHTML=valid&&online?'':report(t('Kontrola už není platná. Ověřte připojení a výběr znovu.','This check is no longer valid. Review the connections and selection again.'),'warn');
}
function replacementPanel(){
  const r=state.replacement;
  if(!r)return '';
  const verified=r.status==='verified',running=r.status==='restoring';
  const title=verified?t('Data jsou obnovena a ověřena','Data restored and verified'):
    running?t('Obnovuji data na náhradní disk','Restoring to the replacement drive'):
    t('Výměna disku byla přerušena','Drive replacement interrupted');
  const kind=r.source.startsWith('/media/')?t('Média','Media'):t('Sdílení','Share');
  const original=`<b>${esc(r.source)}</b>`;
  let next;
  if(running)next=t('Disk neodpojujte. Počkejte na dokončení obnovy a kontroly dat.','Keep the drive connected until the restore and verification are complete.');
  else if(!verified)next=t('Na náhradním disku mohou být neúplná data. Zkontrolujte protokol úlohy. Před novým pokusem ukončete tuto výměnu a připravte prázdný disk.','The replacement drive may contain incomplete data. Check the job log. Cancel this replacement and prepare an empty drive before retrying.');
  else if(r.can_finish)next=t(`Ověřený disk je připojen pod původní cestou ${original}. Dokončete výměnu a ověřte přístup aplikací k datům.`,`The verified drive is mounted at the original path ${original}. Finish the replacement and check that your apps can access the data.`);
  else next=t(`V Home Assistantu otevřete Nastavení → Systém → Úložiště. Uvolněte původní cestu ${original}. Obnovený oddíl odpojte z dočasného Sdílení a připojte jej jako <b>${kind}</b> s původním názvem <b>${esc(shortPath(r.source))}</b>. Disk neformátujte. Potom zvolte Načíst znovu.`,
    `In Home Assistant open Settings → System → Storage. Free the original path ${original}. Unmount the restored volume from its temporary Share and mount it as <b>${kind}</b> with its original name <b>${esc(shortPath(r.source))}</b>. Do not format the drive. Then select Rescan.`);
  return `<section class="replacement-panel ${verified?'verified':running?'restoring':'interrupted'}" aria-labelledby="replacement-heading">
    <div class="row"><div class="seal">${icon(verified?'shield':running?'clock':'info',25)}</div>
      <div class="grow"><h2 id="replacement-heading" role="status">${title}</h2><small>${date(r.time)} · ${esc(r.target)}</small></div>
      ${btn('logs','list','', '',t('Protokol úlohy','Job log'))}</div>
    <div class="replacement-path">${esc(r.source)} ${icon('arrow',17)} ${esc(r.destination)}</div>
    ${running&&state.job.running?jobProgress():''}
    ${!running&&state.job.status==='error'?report(localized(state.job.message),'danger'):''}
    <p>${next}</p>
    <p class="schedule-off">${t('Zálohy i úpravy disků jsou zablokované. Plán zůstane vypnutý, dokud ho sami nezapnete.','Backups and drive changes are locked. The schedule will stay off until you turn it back on.')}</p>
    ${running?'':`<div class="replacement-actions">
      ${btn('cancel-replacement',null,t('Zrušit výměnu','Cancel replacement'),'plain','',working())}
      ${verified?btn('rescan','scan',t('Načíst znovu','Rescan'),'plain','',working())+
        btn('finish-replacement','check',t('Dokončit výměnu','Finish replacement'),'primary','',working()||!r.can_finish):''}
    </div>`}</section>`;
}
function cancelReplacement(){
  const r=state.replacement;
  if(!r||working()||r.status==='restoring')return;
  cancelId=r.id;
  modal(t('Zrušit výměnu disku?','Cancel drive replacement?'),`
    <p><b>${esc(r.source)}</b> → <b>${esc(r.destination)}</b></p>
    <p>${t('Původní přiřazení disků zůstane zachované. Žádné soubory na discích se nezmění ani nesmažou.','Original drive assignments will be kept. No files on either drive will be changed or deleted.')}</p>
    ${report(t('Plán zůstane vypnutý. Před další zálohou zkontrolujte obsah a připojení zdrojového disku.','The schedule will stay off. Check the source drive and its contents before starting another backup.'),'warn')}`,
    btn('close',null,t('Zpět','Back'),'plain')+btn('confirm-cancel-replacement',null,t('Potvrdit zrušení','Confirm cancellation'),'primary'));
}
