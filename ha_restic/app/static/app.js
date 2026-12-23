'use strict';
let state, page='', query='', online=false, sending=false, poll, pending, sequence=0;
let chosen, restoreDest='', restoreDev, emptyRoot=false, requestedPlan, reviewedPlan, cancelId;
const workspace=$('#workspace');
const fileModeName=()=>t('Přejít na souborové kopie','Switch to file copies');
const existingBackups=()=>t('Původní úložiště zůstává oddělené. Drive Backup z něj neumí obnovovat a jeho obsah automaticky nesmaže. Pro přístup ke starším zálohám si ponechte původní nástroj a klíč.','The original backup storage stays separate. Drive Backup cannot restore from it and will not automatically delete its contents. Keep the original tool and key to access older backups.');
function fileModePanel(){
  if(!needsFileConsent()||state.replacement||['recover','guide'].includes(page))return '';
  return `<section class="file-review" id="file-mode-panel">
    <h2>${awaitingConsent()}</h2>
    <p>${t('Nové zálohy se budou ukládat jako běžné soubory do složky Zalohy.','New backups will be stored as ordinary files under Zalohy.')} ${existingBackups()}</p>
    <p>${archiveRisk()}</p>
    ${btn('file-mode','folder',fileModeName(),'soft','',busy())}
  </section>`;
}
function changeReview(){
  const {action,status,review:r}=state.job;
  if(action!=='backup'||status!=='error'||!r||!pathsBy('target').includes(r.target)||
     typeof r.changeset!=='string'||!/^[a-f0-9]{64}$/i.test(r.changeset)||
     ![r.changed,r.deleted,r.added].every(n=>Number.isSafeInteger(n)&&n>=0))return null;
  return r;
}
function changeCounts(r){
  return `<p>${t('Zálohovací disk','Backup drive')} · <bdi>${esc(r.target)}</bdi></p>
    <dl class="change-counts">${[[t('Přidáno','Added'),r.added],[t('Změněno','Changed'),r.changed],
      [t('Odstraněno','Deleted'),r.deleted]].map(([label,n])=>`<div><dt>${label}</dt><dd>${amount(n)}</dd></div>`).join('')}</dl>`;
}
function canRetry(r){
  if(!r||settingsLocked()||state.targets?.[r.target]!=='ready'||!mount(r.target)?.writable||
     archiveBlocked(state.direct?.[r.target]))return false;
  const active=state.jobs.filter(j=>j.enabled&&j.target===r.target);
  return active.length&&active.every(j=>mount(j.source)&&!state.changed_sources?.includes(j.source));
}
const rescueName=()=>t('Zálohování s vynecháním chyb','Backup with unreadable items skipped');
const rescueScope=()=>t('Soubory a protokoly se uloží samostatně. Nebudou v historii úplných záloh a pravidla pro automatické mazání se na ně nevztahují.','Files and reports are saved separately. They stay outside complete backup history and are not subject to automatic cleanup.');
let rescueReview;
function rescueTargets(){
  if(state.job.running||state.job.status!=='error'||needsFileConsent()||state.replacement)return [];
  return [...new Set(readFailures().map(r=>r.target).filter(path=>pathsBy('target').includes(path)))];
}
function rescueKey(target){
  if(!rescueTargets().includes(target)||!canRetry({target}))return null;
  const sources=state.jobs.filter(j=>j.target===target&&j.enabled).map(j=>[j.source,driveIdentity(mount(j.source))]);
  return JSON.stringify([target,driveIdentity(mount(target)),sources,state.job.started,state.job.finished,readFailures()]);
}
function rescueOffer(){
  const targets=rescueTargets();
  if(!targets.length)return '';
  return `<section class="file-review" id="rescue-offer">
    <h2>${rescueName()}</h2>
    <p>${t('Zkopíruje současné soubory na zálohovací disk. Nečitelné položky přeskočí a zapíše do protokolu. Smazané soubory nevyhledává.','Copies current files to the backup drive. Unreadable items are skipped and logged. Deleted files are never searched for.')} ${rescueScope()}</p>
    ${targets.map((target,i)=>`<div class="rescue-target"><bdi>${esc(target)}</bdi>
      ${btn('rescue-open-'+i,'folder',rescueName(),'soft','',!rescueKey(target))}</div>`).join('')}
  </section>`;
}
function openRescue(index){
  const target=rescueTargets()[index],key=rescueKey(target);
  if(!key)return;
  rescueReview={target,key};
  const sources=state.jobs.filter(j=>j.target===target&&j.enabled).map(j=>esc(j.source));
  modal(rescueName(),`<p>${t('Zdrojové disky','Source drives')} · <bdi>${sources.join(' · ')}</bdi></p>
    <p>${t('Nová složka','New folder')} · <code>${esc(target)}/Zalohy/Obnova/Zachrana-…</code></p>
    <p>${t('Počítejte s místem na další kopii všech čitelných souborů a archiv Home Assistantu. Vynechané položky najdete v souboru Chyby.jsonl.','Allow space for another copy of all readable files and a Home Assistant archive. See Chyby.jsonl for skipped items.')}</p>
    <p>${rescueScope()}</p>${report(archiveRisk(),'warn')}
    <label class="choice"><input type="checkbox" id="rescue-consent"><span>${t('Ověřil jsem cílový disk a rozumím, že záloha bude označena jako neúplná.','I checked the destination and understand that this backup will be marked incomplete.')}</span></label>
    <small role="status" id="rescue-warning"></small>`,
    cancelButton()+btn('rescue-confirm','folder',t('Spustit zálohu','Start backup'),'primary','',true));
}
function rescueControls(){
  const consent=$('#rescue-consent');
  if(!dlg.open||!rescueReview||!consent)return false;
  if(rescueKey(rescueReview.target)!==rescueReview.key)rescueReview.key=null;
  consent.disabled=!rescueReview.key;
  if(consent.disabled)consent.checked=false;
  $('#rescue-warning').textContent=consent.disabled?t('Stav se změnil. Znovu zkontrolujte výběr disků.','The state changed. Review the drives again.'):'';
  $('[data-go=rescue-confirm]').disabled=!consent.checked;
  return consent.checked;
}
function rescueCheckNotice(){
  const targets=storedRescueTargets(),last=state.last_rescue;
  if(!targets.length)return '';
  const folder=last?.folder&&targets.includes(last.target)?last.folder:null;
  const label=folder?t('Vynechané položky z poslední neúplné zálohy','Skipped items from the last incomplete backup'):t('Vynechané položky','Skipped items');
  return report(t('Kontroly ověřují jen uložená data. Záloha zůstává neúplná.',
    'Checks cover saved data only. The backup remains incomplete.')+' '+label+' · '+(folder||'Zalohy/Obnova/Zachrana-…')+'/Chyby.jsonl','warn');
}
function rescueResult(){
  const current=state.job.action==='rescue'&&!state.job.running&&state.job.rescue;
  const r=current||state.last_rescue;
  if(!r?.folder)return '';
  const time=current?state.job.finished||state.last_rescue?.time:r.time;
  return `<details class="file-review" id="rescue-summary" ${current?'open':''}>
    <summary>${t('Neúplná záloha','Incomplete backup')}${time?' · '+date(time):''}</summary>
    <dl class="change-counts">${[[t('Uloženo souborů','Files saved'),amount(r.files)],[t('Velikost','Size'),bytes(r.bytes)],
      [t('Vynecháno','Skipped'),amount(r.skipped)]].map(([label,n])=>`<div><dt>${label}</dt><dd>${n}</dd></div>`).join('')}</dl>
    <p>${t('Cílová složka','Destination folder')} · <code>${esc(r.folder)}</code></p>
    <p>${t('Čitelné soubory najdete v Data/. Protokol vynechaných položek je v Chyby.jsonl, kontrolní součty v Soubory.jsonl a souhrn ve Vysledek.json.','Find readable files in Data/. Chyby.jsonl lists skipped items, Soubory.jsonl contains checksums and Vysledek.json contains the summary.')}</p>
    ${r.archive?`<p>Home Assistant · <code>${esc(r.archive)}</code></p>`:''}
    <p>${rescueScope()}</p>
  </details>`;
}
function changeReviewPanel(){
  const r=changeReview();
  if(!r||state.replacement||needsFileConsent())return '';
  return `<section class="file-review" id="change-review">
    <h2>${t('Zkontrolujte hromadné změny','Review large changes')}</h2>
    ${changeCounts(r)}
    <p>${t('Ověřte, že změny na zdroji očekáváte. Při podezření na chybu disku nebo napadení zálohu nepotvrzujte.','Make sure you expected these source changes. If you suspect a disk problem or malware, do not approve the backup.')}</p>
    ${btn('review-changes','verify',t('Prověřit změny','Review changes'),'soft','',!canRetry(r))}
  </section>`;
}
// Only an unchanged set of assignments, connected drives and proposed changes can be approved.
let approval;
function approvalKey(mode){
  const review=mode?null:changeReview();
  if(mode ? (!needsFileConsent()||busy()) : !canRetry(review))return null;
  const pairs=state.jobs.filter(j=>mode||j.target===review.target)
    .map(j=>[j.source,driveIdentity(mount(j.source)),j.target,driveIdentity(mount(j.target)),j.enabled]);
  return JSON.stringify([pairs,review]);
}
function openApproval(mode){
  const key=approvalKey(mode);
  if(!key)return;
  approval={mode,key};
  const review=changeReview();
  const copy=mode?`<p>${esc(fileLayout())}</p><p>${existingBackups()}</p>
    <p>${t('První kopie potřebuje místo vedle původních záloh. Potvrzením se záloha nespustí a plán zůstane vypnutý.','The first copy needs space alongside existing backups. Confirming will not start a backup. The schedule will stay off.')}</p>
    ${report(archiveRisk(),'warn')}`:
    `${changeCounts(review)}<p>${t('Znovu spustíte zálohu pouze pro tento cíl. Původní verze změněných a odstraněných souborů se uloží do historie.','This retries the backup for this destination only. Earlier versions of changed and deleted files will be saved in the history.')}</p>`;
  modal(mode?fileModeName():t('Potvrdit hromadné změny?','Approve large changes?'),
    copy+`<label class="choice"><input type="checkbox" id="file-confirm"><span>${mode?fileConsent():
      t('Zkontroloval jsem zdroj a tyto změny očekávám.','I checked the source and expected these changes.')}</span></label>
      <div id="approval-status" role="status"></div>`,
    cancelButton()+btn('confirm-files',mode?'check':'cloud',mode?t('Potvrdit přechod','Confirm switch'):t('Schválit a zálohovat','Approve and back up'),'primary','',true));
}
function approvalControls(){
  if(!dlg.open||!$('#file-confirm')||!approval)return false;
  const box=$('#file-confirm');
  if(approval.key!==approvalKey(approval.mode))approval.key=null;
  box.disabled=!approval.key;
  if(box.disabled)box.checked=false;
  $('#approval-status').textContent=box.disabled?t('Stav se změnil. Zavřete dialog a znovu zkontrolujte výběr.','The state changed. Close this dialog and review the selection again.'):'';
  $('[data-go=confirm-files]').disabled=box.disabled||!box.checked;
  return !box.disabled&&box.checked;
}
function confirmFiles(){
  if(!approvalControls())return;
  $('#file-confirm').checked=false;
  if(approval.mode)return submit('file-mode',{accepted:true});
  const {target,changeset}=changeReview();
  return submit('backup',{target,changeset});
}
function heading(title){return `<div class="section-head primary-head"><h1>${title}</h1></div>`}
function logList(){
  const job=state.job;
  return `<div class="logs">${job.started?`<small>${date(job.started)} ${job.finished?' → '+date(job.finished):''}</small>`:''}
    ${job.logs.map(message=>`<div>${esc(localized(message))}</div>`).join('')||`<p>${t('Zatím bez záznamů.','No activity yet.')}</p>`}</div>`;
}

// Keep example paths inside the administrator's job log, including during live updates.
function readErrorReport(){
  const failures=readFailures();
  if(!failures.length)return '';
  const reasons={
    invalid:[t('Neplatný argument (EINVAL)','Invalid argument (EINVAL)'),
      t('Zkontrolujte čitelnost uvedených cest a systémový protokol disku. Před opravou souborového systému zajistěte kopii čitelných dat.','Check access to these paths and review the system disk logs. Copy readable data before repairing the filesystem.')],
    io:[t('Chyba vstupu a výstupu','Input/output error'),
      t('Zkontrolujte připojení, napájení a stav disku. Při opakovaných chybách nejdřív zajistěte kopii dostupných dat.','Check the drive connection, power and health. If errors recur, secure a copy of the readable data first.')],
    corrupt:[t('Poškozená data','Corrupt data'),
      t('Zachovejte poslední ověřenou zálohu. Před opravou souborového systému zajistěte kopii čitelných dat.','Keep the last verified backup. Copy readable data before repairing the filesystem.')],
    denied:[t('Přístup odepřen','Access denied'),
      t('Ověřte, že doplněk může číst soubory a procházet všechny nadřazené složky.','Check that the app can read the files and access each parent directory.')],
    missing:[t('Soubor nebo složka nenalezena','File or folder not found'),
      t('Ověřte připojení zdroje a zjistěte, zda aplikace soubory během zálohy nepřesouvá nebo nemaže.','Check the source mount and whether an app moves or deletes files during the backup.')],
    changed:[t('Změna během čtení','Changed while reading'),
      t('Pozastavte zápis do dotčených souborů a spusťte zálohu znovu.','Pause writes to the affected files and run the backup again.')],
    unsupported:[t('Nepodporovaná operace','Unsupported operation'),
      t('Ověřte typ souborů a možnosti souborového systému na zdrojovém disku.','Check the file types and the capabilities of the source filesystem.')],
    other:[t('Jiná chyba čtení','Other read error'),
      t('Ověřte čitelnost uvedených souborů a zkontrolujte systémový protokol úložiště.','Check whether the listed files are readable and review the system storage logs.')]
  };
  function reportFor(r){
    const status=r.dry_run?t('Zdroj se při odhadu místa nepodařilo celý přečíst. Kopírování souborů nezačalo.','The source could not be fully read during the space estimate. File copying did not start.'):
      t('Kopii souborů se nepodařilo dokončit. Tento pokus se nepočítá jako ověřená záloha.','The file copy did not finish. This attempt does not count as a verified backup.');
    const causes=Object.entries(reasons).filter(([key])=>Number.isSafeInteger(r.counts[key])&&r.counts[key]>0);
    const examples=Array.isArray(r.examples)?r.examples.filter(e=>typeof e?.path==='string'&&e.path).slice(0,8):[];
    const total=readErrorCount([r]);
    return `<article class="read-report">
      <h4>${t('Cíl','Destination')} · <bdi>${esc(r.target)}</bdi></h4>
      <p class="read-result">${status}</p>
      ${causes.length?`<dl>${causes.map(([key,[label,advice]])=>`<div>
        <dt>${label}<b>${amount(r.counts[key])}</b></dt><dd>${advice}</dd>
      </div>`).join('')}</dl>`:`<p>${t('Příčinu ani počet chyb se nepodařilo zjistit. Ověřte připojení zdroje a oprávnění ke čtení.','No cause or error count is available. Check the source connection and read permissions.')}</p>`}
      ${total?`<small>${t('Počet chyb','Error count')} · ${amount(total)}. ${t('Jeden soubor může způsobit více chyb.','One file may cause multiple errors.')}</small>`:''}
      ${examples.length?`<h5>${t('Ukázky cest','Example paths')}</h5>
        <ul>${examples.map(e=>{
          const label=Object.hasOwn(reasons,e.reason)?reasons[e.reason][0]:reasons.other[0];
          const stage=e.during==='scan'?t('Procházení souborů','Scanning'):['copy','archival'].includes(e.during)?t('Kopírování','Copying'):'';
          return `<li><small>${label}${stage?' · '+stage:''}</small><code><bdi>${esc(e.path)}</bdi></code></li>`;
        }).join('')}</ul>`:''}
    </article>`;
  }
  return `<section class="read-diagnostics"><h3>${t('Chyby čtení dat','Data read errors')}</h3>
    ${failures.map(reportFor).join('')}
    <p>${t('Po odstranění příčiny spusťte novou zálohu a zkontrolujte ji v historii. Předchozí ověřené zálohy ponechte na disku.','After fixing the cause, run a new backup and check it in the history. Keep previous verified backups on disk.')}</p>
  </section>`;
}
function jobLog(){
  return backupPhases(true)+readErrorReport()+logList();
}
function settingCard(id,ic,label,description,content){
  return `<details class="setting-card" id="${id}">
    <summary>${icon(ic,22)}<span>${label}<small>${description}</small></span>${icon('down',18)}</summary>
    <div class="setting-body">${content}</div></details>`;
}
const archiveTitle=()=>t('Archiv Home Assistantu','Home Assistant archive');
const archiveScope=()=>t('Archiv .tar obsahuje Home Assistant Core, nastavení, výchozí databázi, aplikace včetně místních, jejich zálohovaná data a SSL. Ve výchozím nastavení jsou /media a /share mimo archiv.','The .tar archive includes Home Assistant Core, settings, the default database, apps including local apps, their backed-up data and SSL. By default, /media and /share stay outside the archive.');
const archiveOrder=()=>t('Při přímém zápisu běží obě zálohy souběžně. V místním režimu se nejprve vytvoří dočasný archiv na SSD. Kopírování souborů začne až po přenosu a ověření archivu.','Direct writing runs both backups in parallel. Local mode first creates a temporary archive on the SSD. File copying starts after the archive has been transferred and verified.');
const archiveMode=entry=>({
  __proto__:null,
  local:t('Dočasně na SSD','Temporary copy on SSD'),
  pending:t('Čeká na ověření','Awaiting verification'),
  error:entry?.transport==='usb'?t('Zápis na USB zablokován','USB write blocked'):t('Přímý zápis zablokován','Direct write blocked'),
  direct:entry?.transport==='usb'?t('Přímo na USB disk','Direct to USB drive'):t('Přímo na zálohovací disk','Direct to backup drive')
})[entry?.mode]||t('Stav není dostupný','Status unavailable');
const archiveBlocked=entry=>['pending','error'].includes(entry?.mode);
function archiveLock(target){
  if(needsFileConsent())return awaitingConsent();
  if(!online)return t('Spojení s doplňkem je přerušené.','The app is offline.');
  if(state.replacement)return t('Počkejte na dokončení výměny disku.','Wait for drive replacement to finish.');
  if(state.job.running)return localized('Wait for the current operation to finish.');
  if(state.targets?.[target]==='pending')return t('Nejprve dokončete nastavení zálohovacího disku.','Finish setting up the backup drive first.');
  if(!mount(target)?.writable||state.targets?.[target]!=='ready')return t('Zkontrolujte připojení disku a oprávnění k zápisu.','Check the drive connection and write access.');
  if(!['local','pending','error','direct'].includes(state.direct?.[target]?.mode))return t('Načtěte stav disku znovu.','Refresh the drive status.');
  return '';
}
function networkStorageSteps(entry){
  const fields=[
    [t('Název','Name'),entry.location],
    [t('Účel','Usage'),t('Zálohy','Backup')],
    [t('Protokol','Protocol'),'CIFS'],
    [t('Server','Server'),entry.server],
    [t('Sdílená složka','Share'),entry.share]
  ];
  return `<ol class="archive-steps">
    <li><b>${t('V Home Assistantu přidejte síťové úložiště','Add network storage in Home Assistant')}</b>
      <p>${t('V Nastavení → Systém → Úložiště zvolte Přidat síťové úložiště. Původní Sdílení i přístup z počítače ponechte beze změny.','Go to Settings → System → Storage → Add network storage. Keep the existing Share and PC access unchanged.')}</p>
      <p>${t('Poznamenejte si výchozí cíl záloh. První síťové úložiště s účelem Zálohy se může stát výchozím i pro ostatní zálohy. V Home Assistantu pak můžete původní cíl nastavit zpět.','Note the current default backup location. The first network storage configured for Backup may become the default for other backups. You can switch back to the original location in Home Assistant.')}</p>
      <a class="open-storage" href="/config/storage" target="_blank" rel="noopener noreferrer">${icon('openStorage',17)}${t('Otevřít Úložiště','Open Storage')}</a></li>
    <li><b>${t('Zadejte přesně tyto údaje','Enter these exact values')}</b>
      <dl>${fields.map(([name,value])=>`<div><dt>${name}</dt><dd><code>${esc(value||'—')}</code></dd></div>`).join('')}</dl>
      <p>${t('Přihlašovací údaje ke stávajícímu účtu Samby zadejte pouze v Home Assistantu. Drive Backup heslo nepotřebuje.','Enter your existing Samba credentials only in Home Assistant. Drive Backup does not need your password.')}</p></li>
    <li><b>${t('Uložte úložiště a vraťte se sem','Save the storage and return here')}</b>
      <p>${t('Zvolte Ověřit připojení. Doplněk zkontroluje, že úložiště vede do připravené složky na správném disku.','Select Verify connection. The app checks that the storage points to the prepared folder on the correct drive.')}</p></li>
  </ol>`;
}
function usbStorageSteps(target,location){
  return `<ol class="archive-steps">
    <li>${t('V Home Assistantu musí být fyzický USB disk připojený přes Supervisor s účelem Zálohy a názvem','Supervisor must already have the physical USB drive mounted in Home Assistant for Backup under the name')} <code>${esc(location)}</code>.</li>
    <li>${t('Správce musí mimo doplněk zpřístupnit kořen téhož disku pro zápis pomocí systémového připojení (bind mount) do','Outside the app, an administrator must create a writable bind mount of the same drive’s root at')} <code>${esc(target)}</code>.
      ${t('Toto připojení je dočasné. Po restartu ho zkontrolujte a podle potřeby obnovte.','This mount is temporary. Check it after a restart and restore it if needed.')}</li>
    </ol>
    <p>${t('Doplněk připojení pouze ověří. Nepotřebuje heslo, disk neformátuje a systém nerestartuje.','The app only verifies the connection. It needs no password and will not format the drive or restart the system.')}</p>`;
}
let archiveReview;
function archiveContent(target,entry){
  const usb=Object.values(state.direct).some(v=>v.transport==='usb');
  const rows=sharedFolderPaths.map(path=>{
    const name=path.slice(1),checked=entry.folders?.includes(name);
    const active=state.jobs.some(job=>job.source===path&&job.target===target&&job.enabled);
    const blocked=(usb&&name==='share')||!folderAvailable(path);
    return `<div class="field"><label for="archive-${name}">${sourceLabel(path)} · ${path}
      <small>${active?t('Samostatná kopie je aktivní','Separate file backup is active'):t('Samostatná kopie je neaktivní','Separate file backup is inactive')}</small></label>
      <input type="checkbox" id="archive-${name}" data-archive-folder="${name}" ${checked?'checked':''} ${blocked&&!checked?'disabled':''}></div>`;
  });
  return `<section class="archive-content"><h3>${t('Obsah archivu Home Assistantu','Home Assistant archive contents')}</h3>
    <p>${archiveScope()}</p>
    <strong>${t('Přidat také do souboru .tar','Also include in the .tar file')}</strong>
    ${rows.join('')}
    <small>${t('Tyto volby nemění samostatné souborové zálohy. Při obnově přes Home Assistant se obsah zvolených složek nahradí.','These options leave separate file backups unchanged. Restoring a selected folder through Home Assistant replaces its contents.')}</small>
    ${usb?`<small>${t('Při přímém zápisu na USB musí /share zůstat mimo archiv, protože obsahuje cestu k zálohovacímu disku.','Direct USB writing keeps /share outside the archive because it contains the path to the backup drive.')}</small>`:''}
    ${btn('archive-folders','check',t('Uložit obsah archivu','Save archive contents'),'soft')}
  </section>`;
}
const archiveSelection=()=>[...dlg.querySelectorAll('[data-archive-folder]:checked')].map(input=>input.dataset.archiveFolder);
function openArchive(target,view='main'){
  if(archiveLock(target)||sending)return;
  const entry=state.direct[target];
  const blocked=archiveBlocked(entry),local=entry.mode==='local';
  const usb=entry.transport==='usb',setupUSB=view==='usb',revert=view==='revert';
  archiveReview={target,device:driveIdentity(mount(target)),entry:JSON.stringify(entry),view};
  const back=btn('archive-back','left',t('Zpět','Back'),'plain');
  const end=btn('close',null,t('Zavřít','Close'),'plain');
  const switchUSB=btn('archive-usb-setup','hdd',t('Nastavit USB','Set up USB'),'soft');
  const switchSSD=btn('archive-revert',null,t('Vrátit zápis na SSD','Switch back to SSD'),'plain');
  const verify=btn('archive-verify','verify',t('Ověřit připojení','Verify connection'),'primary');
  const path=`<code class="archive-path">${esc(target)}/Zalohy/Home_Assistant/</code>`;
  let content,actions;
  if(revert){
    content=report(t('Příští archiv se nejprve vytvoří na systémovém SSD. Při nedostatku místa záloha selže.','The next archive will first be created on the system SSD. The backup will fail if space runs out.'),'warn')+
      `<p>${t('Změní se pouze způsob vytváření archivu pro tento disk. Připojení úložiště se nezmění a žádné soubory se nesmažou.','Only the archive method for this drive will change. Storage mounts stay unchanged and no files will be deleted.')}</p>`;
    actions=back+btn('archive-local','hdd',t('Potvrdit návrat na SSD','Confirm switch to SSD'),'primary');
  }else if(setupUSB||usb){
    const steps=usbStorageSteps(target,usb?entry.location:target.split('/').pop());
    const safety=report(t('Před každou zálohou doplněk ověří obě připojení. Pokud některé chybí nebo vede na jiný disk, záloha se zastaví. Na SSD se nepřepne.','The app checks both mounts before every backup. If either is missing or points to a different drive, the backup stops. It will not switch to the SSD.'),'warn');
    if(setupUSB){
      content=`<p>${t('Na přímý zápis přes USB přejdete až po úspěšném ověření. Do té doby platí současné nastavení.','Direct USB writing replaces the current setting only after verification succeeds.')}</p>`+steps+safety;
      actions=back+btn('archive-usb','verify',t('Ověřit a zapnout USB','Verify and enable USB'),'primary');
    }else{
      content=`<p>${t('USB disk pro zálohy','USB backup drive')} · <code>${esc(entry.location)}</code></p>`+
        (entry.error?report(localized(entry.error),'danger'):'')+safety+
        `<details ${blocked?'open':''}><summary>${t('Zkontrolovat připojení USB','Review USB mounts')}</summary>${steps}</details>`;
      actions=switchSSD+verify;
    }
  }else if(local){
    content=report(t('Home Assistant teď vytváří celý dočasný archiv na systémovém SSD. Pokud se na něj nevejde, záloha selže.','Home Assistant currently creates the entire temporary archive on the system SSD. If it does not fit, the backup will fail.'),'warn')+
      `<p>${t('Pro připravený fyzický disk zvolte Nastavit USB. Pro zápis přes Sambu připravte samostatnou složku a v Home Assistantu ji přidejte jako síťové úložiště.','For a prepared physical drive, select Set up USB. To use Samba, prepare a separate folder and add it as network storage in Home Assistant.')}</p>
       <p><strong>${t('Po přípravě se zálohy na tento disk ihned zablokují až do ověření připojení. Automatický návrat na SSD je vypnutý.','Preparing the folder immediately blocks backups to this drive until you verify the connection. There is no automatic SSD fallback.')}</strong></p>`;
    actions=end+switchUSB+btn('archive-prepare','folder',t('Připravit složku CIFS','Prepare CIFS folder'),'primary');
  }else{
    const blockedMessage=t('Do úspěšného ověření jsou zálohy na tento disk zablokované. Archiv se na SSD nevytvoří.','Backups to this drive are blocked until verification succeeds. The archive will not be created on the SSD.');
    content=blocked?report(blockedMessage,'warn')+
      (entry.error?report(localized(entry.error),'danger'):'')+networkStorageSteps(entry):
      `<p>${t('Přímý zápis je nastavený. Před každou zálohou doplněk ověří připojení. Při chybě zastaví zálohu na tento disk bez přechodu na SSD.','Direct writing is configured. The app checks the connection before each backup. A failure blocks this drive without falling back to the SSD.')}</p>
       <p>${t('Síťové úložiště','Network storage')} · <code>${esc(entry.location)}</code></p>
       <details><summary>${t('Zkontrolovat nastavení síťového úložiště','Review network storage settings')}</summary>${networkStorageSteps(entry)}</details>`;
    actions=switchSSD+switchUSB+verify;
  }
  modal(revert?t('Vrátit dočasný archiv na SSD?','Switch temporary archive back to SSD?'):setupUSB?t('Přímý zápis na USB','Direct USB writing'):archiveTitle(),
    `<div id="archive-setup" data-mode="${entry.mode}" data-view="${view}">
      ${view==='main'?archiveContent(target,entry):''}
      <h3>${t('Způsob zápisu','Storage method')} · ${archiveMode(entry)}</h3>
      <small>${t('Konečná složka archivu','Final archive folder')}</small>${path}
      ${setupUSB?'':`<p>${archiveOrder()}</p>`}
      ${content}
      ${revert||setupUSB||usb?'':`<p>${t('Při zálohování přes CIFS nerestartujte Sambu.','Do not restart Samba during a CIFS backup.')}</p>`}
      <div id="archive-result" role="status"></div></div>`,actions);
  dlg.scrollTop=0;
  updateArchive();
}
function updateArchive(){
  if(!dlg.open||!$('#archive-setup'))return false;
  const {target,device,entry}=archiveReview;
  const changed=driveIdentity(mount(target))!==device||JSON.stringify(state.direct?.[target])!==entry||!pathsBy('target').includes(target);
  const lock=archiveLock(target)||(changed?t('Stav se změnil. Zavřete dialog a znovu vyberte disk.','Status changed. Close this dialog and select the drive again.'):'');
  const edited=archiveReview.view==='main'&&JSON.stringify(archiveSelection())!==JSON.stringify(state.direct?.[target]?.folders||[]);
  dlg.querySelectorAll('button[data-go^="archive-"]').forEach(button=>{
    button.disabled=!!lock||sending||(button.dataset.go==='archive-folders'?!edited:edited);
  });
  if(!sending)$('#archive-result').textContent=lock;
  return !lock&&!sending;
}
async function archiveAction(action){
  if(action.startsWith('archive-open-'))return openArchive(pathsBy('target')[Number(action.slice(13))]);
  if(!updateArchive())return;
  const review=archiveReview;
  const {target,view}=review;
  const {mode,transport}=state.direct[target];
  if(action==='archive-back')return openArchive(target);
  if(view==='main'&&action==='archive-revert'&&mode!=='local')return openArchive(target,'revert');
  if(view==='main'&&action==='archive-usb-setup'&&transport!=='usb')return openArchive(target,'usb');
  const command=view==='main'&&action==='archive-folders'?'folders':view==='revert'?'local':view==='usb'?'usb':mode==='local'?'prepare':'verify';
  if(!command||action!=='archive-'+command)return;
  sending=true;++sequence;pending?.abort();clearTimeout(poll);
  updateArchive();
  $('#modal-error').replaceChildren();
  const verifying=command==='verify'||command==='usb';
  $('#archive-result').textContent=verifying?t('Ověřuji připojení…','Verifying connection…'):t('Ukládám nastavení…','Saving settings…');
  let error;
  try{
    const payload={target,action:command};
    if(command==='folders')payload.folders=archiveSelection();
    await request('direct',payload,AbortSignal.timeout(60000));
  }catch(e){
    error=e.name==='TimeoutError'?t('Časový limit vypršel. Zkontrolujte aktuální stav před dalším pokusem.','Request timed out. Check the current status before trying again.'):
      e instanceof TypeError?t('Nepodařilo se spojit s doplňkem. Zkontrolujte připojení.','Could not reach the app. Check your connection.'):e.message;
  }finally{
    sending=false;
    await refresh(true);
  }
  if(!dlg.open||!$('#archive-setup')||archiveReview!==review||review.device!==driveIdentity(mount(target)))return;
  const current=state.direct?.[target];
  if(command==='folders'&&!error&&(!online||JSON.stringify(current?.folders||[])!==JSON.stringify(archiveSelection())))
    error=t('Uložení obsahu archivu se nepotvrdilo.','The archive contents could not be confirmed.');
  if(command==='usb'&&!error&&online&&current?.transport!=='usb')
    error=t('Zapnutí USB se nepotvrdilo. Zkontrolujte aktuální nastavení disku.','USB activation was not confirmed. Check the current drive settings.');
  if(!archiveLock(target)&&pathsBy('target').includes(target))
    openArchive(target,error&&command==='usb'&&review.entry===JSON.stringify(current)?'usb':'main');
  if(error&&(command==='usb'||localized(current?.error)!==error)){
    $('#modal-error').innerHTML=report(error,'danger');
    $('#modal-error').scrollIntoView({block:'nearest'});
  }
  if(!error&&verifying&&current?.mode==='direct'&&(command!=='usb'||current.transport==='usb')&&online)
    $('#archive-result').textContent=t('Připojení je ověřené.','Connection verified.');
  if(!error&&command==='folders')$('#archive-result').textContent=t('Obsah archivu byl uložen.','Archive contents saved.');
}
function entityGuide(){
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
  return `<details id="native-entities"><summary>${icon('list')}${t('Entity a příklad automatizace','Entities and example automation')}<span>${entities.length}</span>${icon('down',18)}</summary>
    <p>${t('Chcete upozornění na problém? Nastavte oznámení do telefonu při změně stavu','To get a phone notification when a problem occurs, set a state trigger for')} <code>binary_sensor.restic_backup_problem</code>
    ${t('z','from')} <code>off</code> ${t('na','to')} <code>on</code>.</p>
    <p>${t('Pokud už se některé ID používá, ověřte přidělené ID v seznamu entit v Home Assistantu.','If an ID is already in use, check the assigned ID in Home Assistant’s entity list.')}</p>
    <dl>${entities.map(([id,purpose])=>`<div><dt>${purpose}</dt><dd><code>${id}</code></dd></div>`).join('')}</dl></details>`;
}
function nativeSettings(){
  const {status,host,preview}=state.native||{};
  const labels={
    connected:t('Připojeno · poslední kontakt během 45 s','Connected · contact within the last 45 s'),
    offered:t('V Home Assistantu potvrďte přidání integrace','Confirm the integration in Home Assistant'),
    waiting:t('Čeká se na spojení s integrací','Waiting for the integration to connect'),
    unavailable:t('Automatické vyhledání není dostupné','Discovery unavailable')
  };
  const label=online&&Object.hasOwn(labels,status)?labels[status]:t('Stav nelze ověřit','Cannot check status');
  const download=t('Stáhnout integraci (.zip)','Download integration (.zip)');
  const enabled=online&&!preview;
  return settingCard('native-options','house',t('Integrace Drive Backup','Drive Backup integration'),label,`
    <p>${t('Sledujte zálohy v Home Assistantu a využijte 12 entit jen pro čtení v automatizacích. MQTT nepotřebujete.','Monitor backups in Home Assistant and use 12 read-only entities in automations. No MQTT broker is required.')}</p>
    ${online&&status==='connected'&&state.telemetry?.status==='connected'?report(t('Připojené je i MQTT. Pokud vidíte entity dvakrát, ponechte jen jedno propojení.','MQTT is also connected. If entities appear twice, keep only one connection.'),'warn'):''}
    ${preview?`<p>${t('Stažení a párování jsou dostupné v nainstalovaném doplňku.','Download and pairing are available in the installed app.')}</p>`:''}
    <ol class="integration-steps">
      <li><div><h3>${t('Rozbalte stažený balíček','Extract the downloaded package')}</h3>
        ${enabled?`<a class="primary" href="api/integration.zip" download>${icon('file')}${download}</a>`:btn('disabled-download','file',download,'primary','',true)}</div></li>
      <li><div><h3>${t('Nainstalujte integraci','Install the integration')}</h3>
        <p>${t('Obsah archivu zkopírujte do','Copy the archive contents into')} <code>/config/</code> ${t('v Home Assistantu. Zachovejte ostatní integrace. Zkontrolujte, že vznikla složka','in Home Assistant. Keep the other integrations in place. Check that the folder')} <code>/config/custom_components/restic_backup/</code>${t('. Pak restartujte Home Assistant Core.',' exists, then restart Home Assistant Core.')}</p></div></li>
      <li><div><h3>${t('Potvrďte propojení','Confirm the connection')}</h3>
        <p>${t('V Nastavení → Zařízení a služby potvrďte nalezenou integraci Drive Backup. Pokud chybí, zvolte Přidat integraci → Drive Backup a zadejte hostitele a klíč.','In Settings → Devices & services, accept the discovered Drive Backup integration. If it is missing, choose Add integration → Drive Backup and enter the host and token.')}</p>
        ${btn('native-pairing','shield',t('Zobrazit údaje pro ruční párování','Show manual pairing details'),'soft','',!enabled||!host)}
        ${enabled&&!host?`<p role="status">${t('Adresa zatím není k dispozici. Zkuste to za chvíli znovu.','The host is not available yet. Try again shortly.')}</p>`:''}</div></li>
    </ol>${entityGuide()}`);
}
function mqttSettings(){
  const {status,topic}=state.telemetry||{};
  const labels={
    connected:t('Připojeno k MQTT','Connected to MQTT'),
    connecting:t('Připojuji se k MQTT…','Connecting to MQTT…'),
    unavailable:t('MQTT není dostupné','MQTT unavailable'),
    disabled:t('MQTT je vypnuté','MQTT disabled')
  };
  const label=online&&Object.hasOwn(labels,status)?labels[status]:t('Stav nelze ověřit','Cannot check status');
  return settingCard('mqtt-options','server',t('MQTT · volitelné','MQTT · optional'),label,`
    <p>${t('MQTT nabízí stejné entity jako přímá integrace. Zvolte jen jeden způsob, aby se entity nezobrazovaly dvakrát.','MQTT provides the same entities as the direct integration. Use one method to avoid duplicate entities.')}</p>
    <p>${t('Pro MQTT nastavte broker a integraci MQTT. V konfiguraci doplňku Drive Backup pak zapněte','Set up a broker and the MQTT integration, then open the Drive Backup app configuration and enable')} <code>mqtt_enabled</code>.
    ${t('Při nové instalaci je tato volba vypnutá.','This option is off on new installations.')}</p>
    ${online&&status==='connected'&&topic?`<p>${t('Základní téma','Base topic')} <code>${esc(topic)}</code></p>`:''}`);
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
       (canUseWizard()&&!state.replacement&&!needsFileConsent()?nav('wizard','tune',setupName()):'')+nav('plan','layers',planName()))}
    ${nativeSettings()}
    ${mqttSettings()}
    ${settingCard('about','info',t('O doplňku','About the app'),'Drive Backup · v'+esc(state.version),
      `<p>${t('Zálohy Home Assistantu a soubory z datových disků najdete na cílovém disku ve složce Zalohy.','Find your Home Assistant archives and data drive files in the Zalohy folder on the backup drive.')}</p>`)}
  </div>`;
}
function recovery(options=false){
  if(!options&&state.job.running&&state.job.action==='restore')return operationPage(true);
  const link=(to,ic,title,detail)=>`<button class="recovery-link" data-go="${to}">
    ${icon(ic,24)}<span>${title}<small>${detail}</small></span>${icon('right',18)}</button>`;
  const canReplace=state.jobs.some(j=>j.target&&!isLocalFolder(j.source)&&versionsFor(j.source,j.target).length);
  return (options?'':heading(restorePageName()))+`<div class="recovery-links">
    ${link('history','folder',t('Obnovit soubory','Restore files'),t('Vyberte verzi v historii. Kopie se uloží do nové složky.','Select a version in history to restore a copy into a new folder.'))}
    ${link('plan','replace',replaceName(),canReplace?
      t('Ve Správě záloh u původního zdroje zvolte Vyměnit disk.','In Manage backups, choose Replace drive for the original source.'):
      t('Vyžaduje úplnou zálohu datového disku. Ve Správě záloh zkontrolujte zdroj a připojení cíle.','Requires a complete data drive backup. Check the source and connected destination in Manage backups.'))}
    ${link('guide','server',t('Jak obnovit Home Assistant','How to recover Home Assistant'),t('Postup pro nové systémové SSD a archiv .tar.','Instructions for a replacement SSD and a .tar archive.'))}
    </div>${storageNotices()}
    <div class="section-head"><h2>${t('Poslední zálohy','Recent backups')}</h2>${btn('history','history',historyName(),'plain')}</div>
    ${historyRows(false)}`;
}
function guide(){
  const next=state.config.accepted?btn('recover','restore',restorePageName(),'primary'):
    state.jobs.length||needsFileConsent()||state.replacement?btn('plan','layers',planName(),'primary'):
    btn('wizard','tune',setupName(),'primary');
  const route=(title,steps)=>`<section class="ssd-route"><h3>${title}</h3><ol>${steps.map(text=>`<li>${text}</li>`).join('')}</ol></section>`;
  const upload=t('V běžícím systému otevřete <strong>Nastavení → Systém → Zálohy → Zobrazit všechny zálohy → ⋮ → Nahrát zálohu</strong>. Vyberte místní soubor <code>.tar</code> a nahrajte ho.','On a running system, open <strong>Settings → System → Backups → Show all backups → ⋮ → Upload backup</strong>. Select the local <code>.tar</code> file and upload it.');
  const routes=route(t('A · Home Assistant OS startuje z SSD','A · Home Assistant OS boots from SSD'),[
    t('Nainstalujte Home Assistant OS na nové prázdné SSD a spusťte ho.','Install Home Assistant OS on the empty replacement SSD and boot from it.'),
    t('Na uvítací obrazovce zvolte <strong>Nahrát zálohu</strong> a vyberte soubor <code>.tar</code>. Pokud jste už dokončili úvodní nastavení, použijte následující postup.','On the welcome screen choose <strong>Upload backup</strong> and select the <code>.tar</code>. If you already finished onboarding, use the next step.'),
    upload
  ])+route(t('B · Systém startuje z SD karty a data ukládá na SSD','B · The system boots from SD and stores data on SSD'),[
    t('Na nové SD kartě spusťte čistou instalaci Home Assistant OS a dokončete úvodní nastavení. Zálohovací disk ponechte odpojený.','Start a fresh installation of Home Assistant OS on a new SD card and complete onboarding. Keep the backup drive disconnected.'),
    t('Připojte pouze nové prázdné SSD s větší kapacitou, než má SD karta. V <strong>Nastavení → Systém → Úložiště → Přesunout datový disk</strong> ověřte model a kapacitu. <strong>Přesun smaže obsah vybraného SSD.</strong> Potvrďte ho pouze u ověřeného prázdného disku.','Connect only the new empty SSD, which must be larger than the SD card. In <strong>Settings → System → Storage → Move data disk</strong>, check its model and capacity. <strong>This erases the selected SSD.</strong> Confirm only after verifying that it is the empty replacement.'),
    t('Počkejte na automatický restart a zkontrolujte kapacitu datového disku.','Wait for the automatic reboot and check the data drive capacity.'),
    upload
  ]);
  const lines=[
    [t('Kde najdu soubory','Where to find your files'),esc(fileLayout())+' '+t('Jednotlivý soubor zkopírujte jinam. Neupravujte zálohu ani katalog na disku. Celý stav k vybranému datu obnovíte z Historie záloh.','Copy individual files elsewhere. Leave the backup and its catalogue untouched. To restore the full state for a given date, use Backup history.')],
    [t('Přechod ze starší verze','Upgrading from a previous version'),existingBackups()],
    [t('Co lze obnovit z archivu','What the archive restores'),archiveScope()+' '+t('Obraz SSD se nevytváří. Externí databáze a ostatní vynechané soubory potřebují vlastní zálohu.','No SSD image is created. External databases and other excluded files need separate backups.')],
    [t('Připravte bezpečnou kopii','Keep a safe copy'),t('Zkopírujte nejnovější ověřený soubor .tar ze Zalohy/Home_Assistant/ na jiný počítač. Před instalací odpojte všechny datové i zálohovací disky. Na cílovém SSD musí být místo pro archiv, rozbalená data a dočasné soubory.','Copy the latest verified .tar from Zalohy/Home_Assistant/ to a separate computer. Before installing, disconnect all data and backup drives. Allow space on the replacement SSD for the archive, extracted data and temporary files.')],
    [t('Vyberte jeden postup podle způsobu spouštění','Choose one route based on your boot device'),'',routes],
    [t('Dokončete obnovu','Complete the restore'),t('Otevřete nahranou zálohu, vyberte všechny součásti a potvrďte Obnovit. Obnova přepíše aktuální nastavení a vybraná data. Archiv z Drive Backup nevyžaduje heslo. Po restartu se přihlaste původním účtem.','Open the uploaded backup, select all parts and confirm Restore. This overwrites current settings and selected data. The archive created by Drive Backup requires no password. Sign in with your original account after the restart.')],
    [t('Připojení disků','Connect the drives'),t('V Nastavení → Systém → Úložiště zkontrolujte původní názvy a účely připojení. U přímého zápisu na USB zachovejte účel Zálohy a zkontrolujte i druhé připojení stejného disku do /share. Otevřete Drive Backup a zkontrolujte historii. Je-li datový disk v pořádku, ponechte ho beze změny.','In Settings → System → Storage, check the original mount names and usage. For direct USB writing, keep the Backup usage and check the second mount of the same drive under /share. Open Drive Backup and check its history. Leave an intact data drive untouched.')],
    [t('Výměna datového disku','Replace a data drive'),t('Připojte prázdný náhradní disk jako Sdílení pod novým názvem. Zastavte aplikace zapisující na disk. Ve Správě záloh vyberte Vyměnit disk, verzi zálohy a náhradní disk. Ověřte potřebné místo a potvrďte zápis. Pro běžnou kopii do složky použijte Obnovit v historii.','Mount an empty replacement as a Share with a new name. Stop apps that write to the drive. In Manage backups choose Replace drive, a backup version and the replacement drive. Review the space required and confirm the restore. For a copy in a new folder, use Restore in the backup history.')],
    [t('Kontrola po obnově','After recovery'),t('Ověřte původní cesty, oprávnění a případné externí databáze. Vyzkoušejte obnovu do nové složky a až poté znovu zapněte plán.','Verify paths, permissions and external databases. Test restoring to a new folder before enabling the schedule again.')+' '+recoveryFiles()],
  ];
  return heading(t('Obnova souborů a systému','File and system recovery'))+`<div class="pane guide">${lines.map(([title,desc,content],i)=>`<section class="step"><b>${i+1}</b><div><h2>${title}</h2>${content||`<p>${desc}</p>`}</div></section>`).join('')}
    <div class="recovery-docs">
      <a href="https://www.home-assistant.io/common-tasks/general/backups/#restoring-a-backup" target="_blank" rel="noopener noreferrer">${t('Obnova zálohy v Home Assistantu','Restoring a Home Assistant backup')}</a>
      <a href="https://www.home-assistant.io/common-tasks/os/#using-external-data-disk" target="_blank" rel="noopener noreferrer">${t('Použití externího datového disku','Using an external data disk')}</a>
    </div>
    ${report(archiveRisk(),'warn')}
    ${next}</div>`;
}
let pairingRequest;
function hidePairing(){
  if(!pairingRequest)return;
  pairingRequest.abort();
  pairingRequest=undefined;
  const field=$('#pairing-token');
  if(field)field.value='';
  if(dlg.open)dlg.close();
  dlg.replaceChildren();
}
async function showPairing(){
  if(!online||!state.native?.host||state.native.preview||document.hidden)return;
  modal(t('Ruční párování','Manual pairing'),`
    <div id="pairing-fields">
      <p role="status">${t('Načítám údaje pro párování…','Loading pairing details…')}</p>
    </div>`,btn('close','close',t('Zavřít','Close'),'plain'));
  const controller=pairingRequest=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),10000);
  const fields=$('#pairing-fields');
  try{
    const data=await request('pairing',undefined,controller.signal);
    if(controller!==pairingRequest||!dlg.open||document.hidden)return;
    if(typeof data.token!=='string'||!data.token.trim()||data.host!==state.native.host)throw new Error();
    fields.innerHTML=`
      <p>${t('Zadejte tyto údaje pouze do integrace Drive Backup v Home Assistantu. Klíč umožňuje čtení stavů záloh.','Enter these details only in the Drive Backup integration in Home Assistant. The token grants access to backup status.')}</p>
      <label for="pairing-host">${t('Hostitel','Host')}</label>
      <input id="pairing-host" readonly autocomplete="off" spellcheck="false">
      <label for="pairing-token">${t('Párovací klíč','Pairing token')}</label>
      <textarea id="pairing-token" rows="3" readonly autocomplete="off" spellcheck="false"></textarea>
      ${btn('copy-pairing','layers',t('Kopírovat klíč','Copy token'),'soft')}
      <p id="pairing-feedback" role="status">${t('Po minutě se dialog automaticky zavře.','This dialog closes automatically after one minute.')}</p>`;
    $('#pairing-host').value=data.host;
    $('#pairing-token').value=data.token;
    const expiry=setTimeout(hidePairing,60000);
    controller.signal.addEventListener('abort',()=>clearTimeout(expiry),{once:true});
  }catch{
    if(controller===pairingRequest&&dlg.open){
      fields.innerHTML=`<p role="alert">${t('Údaje pro párování se nepodařilo načíst. Zkuste to za chvíli znovu.','Could not load pairing details. Try again shortly.')}</p>`+btn('native-pairing','history',t('Zkusit znovu','Retry'),'soft');
    }
  }finally{clearTimeout(timeout)}
}
async function copyPairing(){
  const field=$('#pairing-token'),feedback=$('#pairing-feedback');
  if(!dlg.open||!field||!feedback||document.hidden)return;
  try{
    await navigator.clipboard.writeText(field.value);
    feedback.textContent=t('Klíč byl zkopírován. Po vložení ho ve schránce přepište.','Token copied. Clear your clipboard after pasting.');
  }catch{
    if(!field.isConnected)return;
    field.focus();field.select();
    feedback.textContent=t('Zkopírujte vybraný klíč ručně.','Copy the selected token manually.');
  }
}
dlg.addEventListener('close',()=>{
  if(!dlg.open){
    hidePairing();
    $('#job-log')?.replaceChildren();
  }
});
window.addEventListener('pagehide',hidePairing);
function modal(title,content,foot=''){
  hidePairing();
  cancelMount();
  dlg.innerHTML=`<div class="modal-head"><h2 id="modalHeading">${title}</h2>${btn('close','close','','',t('Zavřít','Close'))}</div>
    <div class="modal-body">${content}<div id="modal-error" role="alert"></div></div>${foot?`<div class="modal-foot">${foot}</div>`:''}`;
  if(!dlg.open)dlg.showModal();
}
function showDisk(i){
  if(page==='drives')return diskViewDetail(i);
  const d=driveData()[i];if(!d)return;i=d.kind;
  const info=[
    t('Zobrazená kapacita patří datovému oddílu Home Assistantu. Obraz SSD se nevytváří.','Capacity is for the Home Assistant data partition. No SSD image is created.')+' '+archiveScope()+' '+t('Samostatně ověřte zálohy externích databází a vynechaných souborů.','Check backups of external databases and excluded files separately.'),
    fileScope(),
    esc(fileLayout())+' '+recoveryFiles()
  ];
  modal(esc(d.title),`<div class="disk${i}"><h3>${esc(d.path)}</h3>${meter(d.disk)}<p>${info[i]}</p></div>`,
    i===0?btn('plan','layers',planName(),'primary'):(i===2?quickDiskButton(d.path):'')+btn('drives','hdd',storageName(),'primary'));
}
const backupSourceText=path=>isLocalFolder(path)?sourceLabel(path)+' · '+path:path;
function detail(r){
  const data=`<div class="fact">${icon('folder',23)}<div><b>${fileLabel()}</b>
      <small>${t('Počet souborů','File count')} · ${amount(r.files)}</small></div><b>${bytes(r.bytes)}</b></div>
    ${jobSources(r).map(source=>{
      const root=rootFolder(r,source);
      return `<div class="fact">${icon(isLocalFolder(source)?'folder':'hdd',23)}<div><b>${esc(backupSourceText(source))}</b>
        ${root?`<small>${esc(root)}Aktualni/</small><small>${esc(root)}Historie/</small>`:`<small>${esc(jobTarget(r))}/Zalohy/</small>`}
        </div></div>`;
    }).join('')}
    <p>${t('Aktualni obsahuje nejnovější kopii. Verzi k vybranému datu sestaví doplněk podle katalogu a historie změn.','Aktualni contains the most recent copy. The app reconstructs the selected version using the catalogue and change history.')}</p>`;
  modal(date(r.time),`<div class="fact">${icon('house',23)}<div><b>Home Assistant</b><small>${esc(archivePath(r))}</small></div><b>${bytes(r.size)}</b></div>${data}`,
    btn('guide','book',recoveryName(),'plain')+btn('restore-'+esc(r.id),'restore',restoreName(),'primary','',busy()||!mount(jobTarget(r))));
}
function destinations(target,replacement){
  if(!mount(target))return [];
  const excluded=pathsBy('target').concat(replacement?pathsBy('source'):[]);
  return state.mounts.filter(d=>d.writable&&d.dev!==mount(target).dev&&
    !excluded.some(p=>p===d.path||mount(p)?.dev===d.dev));
}
function restoreDialog(r,source=''){
  if(isLocalFolder(source))return;
  chosen=r;restoreDest='';restoreDev=undefined;emptyRoot=!!source;
  modal(source?replaceName():t('Obnovit data','Restore data'),`
    <p>${source?'':date(r.time)+' · '+fileLabel()+' · '}${t('Zálohovací disk','Backup drive')} <b>${esc(jobTarget(r))}</b></p>
    <label for="restore-source">${t('Zdroj ze zálohy','Backed up source')}</label>
    <select id="restore-source" ${source?'disabled':''}>${(source?[source]:jobSources(r)).map(p=>`<option value="${esc(p)}">${esc(backupSourceText(p))}</option>`).join('')}</select>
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
    `<option value="${esc(r.id)}" ${r.id===chosen.id?'selected':''}>${date(r.time)} · ${fileLabel()}${i===0?t(' · nejnovější',' · latest'):''}</option>`).join('');
}
function restoreControls(){
  reviewControls();
  const select=$('#destination');
  if(!dlg.open||!select)return;
  const target=jobTarget(chosen),source=$('#restore-source').value;
  const local=isLocalFolder(source),replace=$('#empty-root');
  replace.closest('label').hidden=local||$('#restore-source').disabled;
  if(local){emptyRoot=false;replace.checked=false}
  const choices=destinations(target,emptyRoot),disk=choices.find(d=>d.path===restoreDest&&d.dev===restoreDev);
  if(!disk)restoreDest='';
  const markup=options(choices,restoreDest);
  if(select.dataset.items!==markup){select.innerHTML=markup;select.dataset.items=markup}
  replace.disabled=busy()||local||(!emptyRoot&&!hasPair(source,target));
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
  const pages={wizard,settings,guide,plan:planPage,drives:diskViewPage,history:historyView,recover:recovery,maintenance:maintenancePage};
  const checkFocus=workspace.querySelector('.maintenance :focus')?.id;
  const routeFocus=workspace.querySelector('.rule-row > summary:focus')?.parentElement.id;
  const optionsFocus=workspace.querySelector('#operation-options > summary:focus');
  const expanded=[...workspace.querySelectorAll('.settings details[id][open],.plan-scope[open],#rescue-summary[open],.rule-row[id][open],#operation-options[open]')].map(el=>el.id);
  const guideOpen=workspace.querySelector('.mount-guide')?.open;
  const editor=workspace.querySelector('.mount-editor');
  const focused=editor?.contains(document.activeElement)?document.activeElement:null;
  workspace.innerHTML=replacementPanel()+fileModePanel()+(pages[page]?pages[page]():recent());
  if(checkFocus)document.getElementById(checkFocus)?.focus({preventScroll:true});
  const guideEl=workspace.querySelector('.mount-guide');
  if(guideOpen&&guideEl)guideEl.open=true;
  if(editor&&guideEl&&mountReview?.page===page){
    guideEl.before(editor);
    focused?.focus({preventScroll:true});
  }
  updateMount();
  for(const id of expanded)if(document.getElementById(id))document.getElementById(id).open=true;
  if(routeFocus)document.getElementById(routeFocus)?.querySelector('summary')?.focus({preventScroll:true});
  if(optionsFocus)workspace.querySelector('#operation-options > summary')?.focus({preventScroll:true});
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
  if(to==='wizard'&&(needsFileConsent()||!canUseWizard()||state.replacement))to='plan';
  if(to==='wizard')beginWizard();
  page=to;showPage();window.scrollTo(0,0);
  $('.workspace').focus({preventScroll:true});
}

async function request(action,payload,signal){
  const init={cache:'no-store',signal};
  if(action==='pairing'||action==='mount-drive'||action==='direct')init.redirect='error';
  if(payload!==undefined)Object.assign(init,{method:'POST',body:JSON.stringify(payload),headers:{'Content-Type':'application/json','X-Restic-UI':'1'}});
  const result=await fetch('api/'+action,init);
  const data=await result.json().catch(()=>null);
  if(!result.ok||!data||data.error||(payload!==undefined&&!data.ok&&!(action==='file-mode'&&data.saved===true)))
    throw new Error(localized(data?.error)||`${t('Požadavek selhal','Request failed')} (HTTP ${result.status})`);
  return data;
}
function setConnection(){
  $('#connection').innerHTML=online?'':report(t('Spojení s doplňkem se nezdařilo. Údaje mohou být neaktuální.','Cannot reach the app. Displayed information may be out of date.'),'danger')+btn('rescan','history',t('Zkusit znovu','Retry'),'plain');
}
function reconcile(previous,force){
  if(previous?.native?.host!==state.native?.host)hidePairing();
  if(!page){
    page=needsFileConsent()?'home':state.job.action==='setup'&&state.job.running||canUseWizard()&&['new','pending'].includes(state.setup)?'wizard':state.setup==='waiting'||state.setup==='pending'?'plan':'home';
    if(page==='wizard')beginWizard();
    shell();
  }
  if(page==='wizard'&&needsFileConsent()){page='home';force=true}
  if(previous?.file_backup_ready!==state.file_backup_ready)force=true;
  const replacementChanged=state.replacement?.id!==previous?.replacement?.id;
  if(replacementChanged){
    if(dlg.open)dlg.close();
    plan=undefined;
    if(page==='wizard'||page==='plan')page='home';
  }
  const discoveryChanged=JSON.stringify(previous?.discovery)!==JSON.stringify(state.discovery);
  const changed=force||!previous||page==='drives'&&discoveryChanged||['mounts','local_folders','config','jobs','targets','direct','ready','setup','history','last_rescue','rescue_targets','job','warning','scheduled','system','replacement','changed_sources'].some(k=>JSON.stringify(state[k])!==JSON.stringify(previous[k]));
  if(page==='wizard'){
    if(state.job.action==='setup'&&state.job.running)step=4;
    if(step===4&&!state.job.running){
      if(state.job.action==='setup'&&state.job.status==='success'&&state.setup==='ready')step=5;
      else{
        step=1;draft.accepted=false;
        setupError=state.job.message||t('Zkontrolujte připojení disků.','Check both drives.');
      }
    }
    const drivesChanged=driveListKey(previous)!==driveListKey(state);
    if(step===1&&drivesChanged){
      const replaced=path=>path&&driveIdentity(previous?.mounts.find(d=>d.path===path))!==driveIdentity(mount(path));
      if(replaced(draft.source))draft.source=state.config.jobs?.[0]?.source||'';
      if(replaced(draft.target)||!pairValid())draft.target='';
      draft.accepted=false;
    }
    if(!previous||force||step>=4||step===1&&(drivesChanged||discoveryChanged||setupError||state.setup!==previous.setup))showPage();
    else wizardControls();
  }else if(page==='plan'){
    const keys=['config','jobs','targets','direct','scheduled','history','setup','warning','changed_sources','last_rescue','local_folders'];
    if(force||state.job.running!==previous?.job.running||driveListKey(previous)!==driveListKey(state)||
      state.now?.slice(0,16)!==previous?.now?.slice(0,16)||state.job.target!==previous?.job.target||
      keys.some(k=>JSON.stringify(state[k])!==JSON.stringify(previous?.[k])))showPage();
    planControls();
  }else if(page==='settings'){
    const relevant=['native','telemetry','config','jobs','targets','direct','scheduled','version','replacement'];
    if(force||state.job.running!==previous?.job.running||driveListKey(previous)!==driveListKey(state)||state.now?.slice(0,16)!==previous?.now?.slice(0,16)||relevant.some(k=>JSON.stringify(state[k])!==JSON.stringify(previous?.[k])))showPage();
  }else if(changed||page==='maintenance'&&JSON.stringify(state.maintenance)!==JSON.stringify(previous?.maintenance)||
    page==='drives'&&JSON.stringify(state.maintenance?.disks)!==JSON.stringify(previous?.maintenance?.disks))showPage();
  if(requestedPlan&&!state.job.running){
    const p=restorePlan();
    if(p&&!dlg.open&&['id','source','target','destination','expected_device'].every(k=>p[k]===requestedPlan[k]))planReview();
    requestedPlan=null;
  }
  const liveLog=dlg.open&&$('#job-log');
  if(liveLog&&JSON.stringify(previous?.job)!==JSON.stringify(state.job))liveLog.innerHTML=jobLog();
  renderRail();restoreControls();pairControls();updateMount();updateArchive();approvalControls();smartControls();rescueControls();
}
async function refresh(force=false,rescan=false){
  if(sending)return;
  clearTimeout(poll);
  const id=++sequence;
  pending?.abort();
  const controller=pending=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),15000);
  try{
    const next=await request(rescan?'state?rescan=1':'state',undefined,controller.signal);
    if(id!==sequence)return;
    const previous=state,wasOffline=!online;
    next.history=next.history.filter(r=>r?.format==='files');
    state=next;online=true;setConnection();reconcile(previous,force||wasOffline);
  }catch(error){
    if(id!==sequence)return;
    hidePairing();online=false;setConnection();
    if(state){
      if(page==='wizard')wizardControls();
      else showPage();
      renderRail();restoreControls();pairControls();planControls();updateMount();updateArchive();approvalControls();smartControls();rescueControls();
    }else workspace.replaceChildren();
    if(error.name!=='AbortError')console.error(error.message);
  }finally{
    clearTimeout(timeout);
    if(id===sequence)poll=setTimeout(refresh,online&&state?.job.running?1100:10000);
  }
}
async function submit(action,payload={}){
  if(needsFileConsent()&&['backup','rescue','manage','config','setup'].includes(action))return;
  if(action==='file-mode'&&!needsFileConsent())return;
  if(working()||state.replacement&&!['cancel-replacement','finish-replacement'].includes(action))return;
  sending=true;++sequence;pending?.abort();clearTimeout(poll);
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),20000);
  const origin=page;
  const keepChecks=origin==='maintenance'&&['maintenance','smart','quick-check','check','test-restore','check-smart'].includes(action);
  const setting=action==='maintenance'||action==='smart';
  const activeSwitch=action==='maintenance'&&document.activeElement?.id;
  if(keepChecks){
    document.querySelectorAll('.maintenance button').forEach(button=>button.disabled=true);
    smartControls();
  }
  $('#feedback').replaceChildren();
  document.querySelectorAll('button[data-go="next"],button[data-go="save-source"],#save-plan,button[data-go="confirm-files"],button[data-go="backup"],button[data-go^="quick-check"],button[data-go="full-check"],button[data-go="restore-submit"]').forEach(b=>b.disabled=true);
  try{
    await request(action,payload,controller.signal);
    if(dlg.open)dlg.close();
    if(action==='plan-restore')requestedPlan=payload;
    if(action==='setup'){
      step=4;page='wizard';setupError='';
    }else{
      page=keepChecks?'maintenance':action==='config'||action==='manage'?'plan':'home';query='';$('.find input').value='';
      if(action==='config')$('#feedback').innerHTML=report(t('Plán zálohování byl uložen.','Backup schedule saved.'));
      if(action==='file-mode')$('#feedback').innerHTML=report(t('Souborové kopie jsou povolené. Záloha se nespustila a plán zůstává vypnutý.','File copies are enabled. No backup was started and the schedule remains off.'))+btn('plan','layers',planName(),'plain');
      if(action==='cancel-replacement')$('#feedback').innerHTML=report(t('Výměna byla zrušena. Soubory zůstaly beze změny a plán je vypnutý.','Replacement cancelled. Files were left unchanged and the schedule is off.'),'warn');
      if(action==='finish-replacement')$('#feedback').innerHTML=report(t('Výměna je dokončená. Zkontrolujte přístup aplikací k datům a ručně zapněte plán.','Replacement complete. Check that apps can access the data and re-enable the schedule manually.'))+btn('plan','layers',planName(),'plain');
    }
    if(!setting)window.scrollTo(0,0);
  }catch(error){
    const text=error.name==='AbortError'?t('Časový limit vypršel. Zkontrolujte stav úlohy.','Request timed out. Check the job status.'):error.message;
    if(dlg.open)$('#modal-error').innerHTML=report(text,'danger');
    else if(origin==='wizard')setupError=text;
    else{
      $('#feedback').innerHTML=report(text,'danger');
      if(keepChecks)window.scrollTo(0,0);
    }
  }finally{
    clearTimeout(timeout);sending=false;
    await refresh(true);
    if(activeSwitch&&!dlg.open)document.getElementById(activeSwitch)?.focus({preventScroll:true});
  }
}
async function saveWizardSource(){
  if(page!=='wizard'||busy()||!sourceOnly())return;
  const source=draft.source,device=mount(source).dev,baseline=JSON.stringify(state.config);
  await refresh(true);
  if(page!=='wizard'||busy()||step!==1)return;
  if(!newSource()||JSON.stringify(state.config)!==baseline){
    navigate('plan');
    $('#feedback').innerHTML=report(t('Nastavení se mezitím změnilo. Zdroj se neuložil. Zkontrolujte seznam zdrojů.','Settings changed. The source was not saved. Review the current sources.'),'warn');
    return;
  }
  if(!sourceOnly()||draft.source!==source||mount(source)?.dev!==device){
    setupError=t('Připojení se změnilo. Zkontrolujte výběr disků.','Drives changed. Review your selection.');
    return showPage();
  }
  return savePairs([{source,target:'',enabled:false}]);
}
function go(a){
  if(a==='rescan')return refresh(true,true);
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
  if(a==='close')return pairingRequest?hidePairing():dlg.close();
  if(a.startsWith('archive-'))return archiveAction(a);
  if(a==='native-pairing')return showPairing();
  if(a==='copy-pairing')return copyPairing();
  if(a==='next')return advance();
  if(a==='save-source')return saveWizardSource();
  if(a==='back'||/^step[0-3]$/.test(a)){
    step=a==='back'?step-1:Number(a.slice(4));draft.accepted=false;setupError='';showPage();return;
  }
  if(a==='plan-edit')return editPlan();
  if(a.startsWith('auto-')||a.startsWith('smart-')||a==='check-smart'||a==='test-restore')return maintenanceAction(a);
  if(a.startsWith('plan-add-')&&!settingsLocked()){
    const target=pathsBy('target')[Number(a.slice(9))];
    if(target)return openPair(-1,null,target);
  }
  if(a==='save-plan'&&dlg.open&&$('#rule-editor')){
    planControls();
    if(!$('#save-plan').disabled)return submit('config',{...plan});
    return;
  }
  if(a==='drive-help')return driveHelp();
  const folder=a.match(/^folder-(media|share)-(\d+)$/);
  if(folder&&!settingsLocked()){
    const source='/'+folder[1],target=pathsBy('target')[Number(folder[2])];
    if(target&&mount(source)&&!hasPair(source,target))return openPair(-1,mount(source),target);
    return;
  }
  if(a.startsWith('pair-'))return driveAction(a);
  if(a==='logs')return modal(t('Protokol úlohy','Job log'),`<div id="job-log">${jobLog()}</div>`);
  if(a==='file-mode'||a==='review-changes')return openApproval(a==='file-mode');
  if(a==='confirm-files')return confirmFiles();
  if(a.startsWith('rescue-open-'))return openRescue(Number(a.slice(12)));
  if(a==='rescue-confirm'&&rescueControls()){
    $('#rescue-consent').checked=false;
    return submit('rescue',{target:rescueReview.target,accepted:true});
  }
  if(a==='full-check')return confirmFullCheck();
  if(a.startsWith('quick-check-'))return checkSelectedDisk(Number(a.slice(12)));
  if(a==='quick-check'&&canQuickCheck()||a==='backup'&&canBackUp())return submit(a);
  if(a==='review-replacement')return planReview();
  if(a==='change-replacement'){
    const p=reviewedPlan,r=versionsFor(p.source,p.target).find(row=>row.id===p.id);
    if(r&&hasPair(p.source,p.target)&&!busy())return restoreDialog(r,p.source);
    return navigate('plan');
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
    const r=state.history.find(row=>row.id===a.slice(a.indexOf('-')+1));
    if(r)return a.startsWith('restore-')?restoreDialog(r):detail(r);
  }
  if(['home','history','drives','settings','recover','guide','wizard','plan','maintenance'].includes(a))navigate(a);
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
  }else if(el.matches('[data-archive-folder]')){
    updateArchive();
  }else if(el.id==='file-confirm'){
    approvalControls();
  }else if(el.id==='smart-entity'){
    smartControls();
  }else if(el.id==='rescue-consent'){
    rescueControls();
  }else if(el.id==='destination'){
    restoreDest=el.value;restoreDev=mount(restoreDest)?.dev;restoreControls();
  }else if(el.id==='empty-root'){
    emptyRoot=el.checked;restoreControls();
  }else if(el.id==='restore-source'){
    restoreVersions();restoreControls();
  }else if(el.id==='restore-version'||el.id==='confirm-replacement'){
    restoreControls();
  }else if(el.closest('#rule-editor'))updatePlan(el);
  else updateDraft(el);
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
document.addEventListener('visibilitychange',()=>{if(document.hidden)hidePairing();else refresh()});
shell();refresh();

function partialBackupRoute(){
  const j=state.job;
  const path=value=>typeof value==='string'&&value.startsWith('/');
  let target=path(j.target)?j.target:'';
  const phaseSources=j.phases?.data?.sources;
  const listed=Array.isArray(phaseSources)&&phaseSources.length?phaseSources:j.sources;
  let sources=Array.isArray(listed)?distinct(listed.filter(path)):[];
  // Older jobs lack a route. Never choose between multiple active destinations.
  if(!target||!sources.length){
    const active=state.jobs.filter(row=>row.enabled&&path(row.target)&&path(row.source)&&(!target||target===row.target));
    const only=active[0]?.target;
    if(only&&active.every(row=>row.target===only)&&(!target||target===only)&&
       sources.every(source=>active.some(row=>row.source===source))){
      target=only;
      if(!sources.length)sources=distinct(active.map(row=>row.source));
    }
  }
  const drive=value=>`<bdi dir="ltr">${esc(value)}</bdi>`;
  const from=sources.length===1?t('Zdroj','Source'):t('Zdroje','Sources');
  return `<div class="partial-route">
    <div>${sources.length?from+' · '+sources.map(drive).join(', '):t('Zdrojové disky','Source drives')}</div>
    <span aria-hidden="true">→</span>
    <div>${target?t('Cíl','Destination')+' · '+drive(target):t('Zálohovací disk','Backup drive')}</div>
  </div>`;
}
