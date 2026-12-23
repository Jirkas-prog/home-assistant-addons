'use strict';
const maintenanceKeys=['integrity','sample','smart','notify'];
const maintenanceReady=()=>maintenanceKeys.every(k=>typeof state.maintenance?.config?.[k]==='boolean');
const smartPath=path=>path==='system'?t('Systémový disk','System drive'):path;
const smartId=value=>typeof value==='string'&&value.length<=255&&/^(binary_sensor|sensor)\.[a-z0-9_]+$/.test(value);
const smartRows=()=>Object.entries(state.maintenance?.disks||{}).filter(([,row])=>row&&typeof row.entity==='string');
const smartIdentity=path=>path==='system'?state.system?.total:driveIdentity(mount(path));
const smartConnected=path=>path==='system'||!!mount(path)&&state.jobs.some(j=>j.source===path||j.target===path);
const canTestRestore=()=>!settingsLocked()&&state.jobs.some(j=>
  j.enabled&&j.target&&mount(j.target)&&(versionsFor(j.source,j.target).length||storedRescueTargets().includes(j.target)));
let smartEditor;

const quickScope=()=>t('Kontroluje strukturu záloh, hlavičky archivů a nejvýše dva vzorky po 256 KiB na disk. Nečte obsah všech souborů.',
  'Checks the backup structure, archive headers and up to two samples of 256 KiB each per drive. It does not read every file.');
const fullWarning=()=>t('Přečte všechna zálohovaná data a porovná kontrolní součty SHA-256. U velkých disků může běžet hodiny až dny. Po tu dobu nelze spustit jinou úlohu.',
  'Reads all backed-up data and compares SHA-256 checksums. On large drives this can take hours or days. Other jobs cannot start during the check.');
function canQuickCheck(target){
  if(settingsLocked())return false;
  const paths=target?[target]:distinct(state.jobs.filter(j=>j.enabled).map(j=>j.target));
  return paths.length>0&&paths.every(path=>mount(path)?.writable&&
    (state.targets?.[path]==='ready'||state.history.some(row=>jobTarget(row)===path)||storedRescueTargets().includes(path)));
}
let selectedCheck;
function quickDiskButton(path){
  const index=pathsBy('target').indexOf(path);
  if(index<0)return '';
  selectedCheck={path,identity:driveIdentity(mount(path))};
  return btn('quick-check-'+index,'verify',verifyName(),'soft',verifyName()+' · '+path,!canQuickCheck(path));
}
function checkSelectedDisk(index){
  const path=pathsBy('target')[index];
  if(!dlg.open||!dlg.querySelector('[data-go="quick-check-'+index+'"]'))return;
  if(path!==selectedCheck?.path||!canQuickCheck(path)||driveIdentity(mount(path))!==selectedCheck.identity){
    $('#modal-error').innerHTML=report(localized('Drive selection changed. Review the connected drives.'),'warn');
    return;
  }
  return submit('quick-check',{target:path});
}
function checkCounts(result){
  const labels={sets:t('Sad záloh','Backup sets'),archives:t('Archivů','Archives'),samples:t('Vzorků','Samples'),
    unfinished:t('Nedokončeno','Unfinished'),skipped:t('Vynecháno','Skipped'),missing:t('Chybí','Missing')};
  const parts=[];
  for(const [key,label] of Object.entries(labels)){
    const n=result[key];
    if(Number.isSafeInteger(n)&&(n>0||n===0&&key==='samples'))parts.push(label+' '+amount(n));
  }
  if(Number.isFinite(result.bytes))parts.push(t('Přečteno','Read')+' '+bytes(result.bytes));
  if(result.limited)parts.push(t('Dosažen limit kontroly','Check limit reached'));
  return parts.join(' · ');
}
function quickCheckBand(job){
  const sample=job.action==='test-restore',result=(sample?job.sample:job.quick)||{};
  const failed=job.status==='error',partial=job.status==='partial'||result.status==='partial';
  const title=job.running?t('Probíhá rychlá kontrola','Quick check in progress'):
    failed?sample?t('Zkušební obnova se nezdařila','Restore test failed'):t('Rychlá kontrola se nezdařila','Quick check failed'):
    sample?t('Zkušební obnova je neúplná','Restore test incomplete'):
    partial?localized('Quick check incomplete'):localized('Quick check complete');
  const text=failed?job.message==='Quick check failed.'?t('Podrobnosti najdete v protokolu úlohy.','See the job log for details.'):localized(job.message):
    sample?t('Nepodařilo se vyzkoušet obnovu všech vybraných vzorků.','The restore test could not cover all selected samples.'):quickScope();
  const tone=failed?'danger':partial?'warn':'';
  const counts=checkCounts(result);
  return `<section class="notice quick-result ${tone}" data-status="${failed?'error':job.running?'running':partial?'partial':'ok'}" role="status">
    ${icon(failed||partial?'info':'verify',22)}<div class="grow"><h2>${title}</h2><p>${esc(text)}</p>
    ${job.target?`<bdi>${esc(job.target)}</bdi>`:''}
    ${counts?`<p class="quick-counts">${counts}</p>`:''}
    ${job.running?`<progress aria-label="${verifyName()}"></progress>`:job.finished?`<small>${date(job.finished)}</small>`:''}</div>
    ${btn('logs','history',t('Protokol úlohy','Job log'),'plain')}</section>`;
}
function confirmFullCheck(){
  if(!canCheck()||dlg.open)return;
  const drives=driveListKey(state), jobs=JSON.stringify(state.jobs);
  modal(fullCheckName(),report(fullWarning(),'warn')+
    `<label class="choice"><input type="checkbox" id="full-check-consent"><span>${t('Chci jednorázově přečíst a ověřit všechna data.','I want to read and verify all data once.')}</span></label>`,
    cancelButton()+btn('confirm-full-check','shield',t('Spustit úplnou kontrolu','Start full check'),'primary','',true));
  const consent=$('#full-check-consent'),start=dlg.querySelector('[data-go="confirm-full-check"]');
  consent.addEventListener('change',()=>{start.disabled=!consent.checked||!canCheck()});
  start.addEventListener('click',()=>{
    if(!dlg.open||!consent.checked||!canCheck())return;
    start.disabled=true;
    consent.checked=false;
    if(drives!==driveListKey(state)||jobs!==JSON.stringify(state.jobs)){
      $('#modal-error').innerHTML=report(localized('Drive selection changed. Review the connected drives.'),'warn');
      return;
    }
    submit('check',{full:true});
  });
}

// A successful request alone says nothing about the health of the drives.
function smartJobBand(job){
  const result=job.smart||(job.message==='SMART reported a drive problem.'?'problem':
    job.status==='error'?'error':job.message==='SMART data incomplete.'?'partial':'unknown');
  const [title,detail]=({
    __proto__:null,
    ok:[t('SMART · bez hlášených problémů','SMART · no problems reported'),
      t('Zkontrolovaly se pouze senzory disků. Obsah záloh se neověřoval.','Only drive sensors were checked. Backup contents were not verified.')],
    partial:[t('SMART · neúplné údaje','SMART · incomplete readings'),
      t('U části disků se nepodařilo zjistit stav. Podrobnosti najdete v přehledu senzorů.','Some drives have no reliable health reading. See the sensor list for details.')],
    problem:[t('SMART · problém s diskem','SMART · drive problem reported'),
      t('V přehledu senzorů zkontrolujte aktuální stav jednotlivých disků.','Check the sensor list for the current health of each drive.')],
    error:[t('Kontrola SMART se nezdařila','SMART check failed'),localized(job.message)]
  })[result]||[t('SMART · stav disků není známý','SMART · drive health unknown'),
    t('Z výsledku této kontroly nelze potvrdit stav disků. Zkontrolujte přiřazení a dostupnost senzorů.','This check could not confirm drive health. Check sensor assignments and availability.')];
  const tone=['error','problem'].includes(result)?'danger':result==='ok'?'':'warn';
  return `<section class="notice smart-summary ${tone}" role="status">${icon('activity',20)}
    <div class="grow"><h2>${title}</h2><p>${esc(detail)}</p>${job.finished?`<small>${date(job.finished)}</small>`:''}</div>
    <div class="smart-links">${page==='maintenance'?'':btn('maintenance','activity',t('Stav senzorů','Sensor readings'),'plain')}
      ${btn('logs','history',t('Protokol úlohy','Job log'),'plain')}</div></section>`;
}

function maintenanceResult(key){
  const last=state.maintenance.last?.[key], notify=key==='notify';
  const label=notify?t('Poslední upozornění','Last alert'):key==='integrity'&&last?.mode?
    (last.mode==='quick'?verifyName():fullCheckName()):t('Poslední kontrola','Last check');
  if(!last)return `<small>${notify?t('Zatím žádné upozornění','No alerts yet'):t('Zatím bez výsledku','No results yet')}</small>`;
  const status=last.status, tag=status==='ok'&&key!=='smart'?'on':['problem','error'].includes(status)?'bad':'';
  const text=status==='ok'?(notify?t('Odesláno','Sent'):key==='smart'?t('Bez hlášených problémů','No problems reported'):t('V pořádku','Passed')):
    status==='partial'?key==='smart'?t('Neúplné údaje','Incomplete readings'):t('Neúplná kontrola','Incomplete check'):
    status==='problem'?t('Problém','Problem'):status==='error'?t('Chyba','Failed'):t('Neznámý stav','Unknown');
  const counts=[];
  if(Number.isSafeInteger(last.files)&&last.files>=0)counts.push(t('Souborů','Files')+' · '+amount(last.files));
  if(last.mode==='quick'||key==='sample'&&status==='partial')counts.push(checkCounts(last));
  else if(Number.isFinite(last.bytes)&&last.bytes>=0)counts.push(bytes(last.bytes));
  return `<div class="check-result"><span class="status ${tag}">${text}</span>
    <small>${label} · ${date(last.time)}${counts.length?'<br>'+counts.join(' · '):''}</small></div>`;
}

function maintenanceCard(key,ic,title,when,description,action=''){
  const enabled=state.maintenance.config[key];
  return `<section class="check-card" data-check="${key}">
    <header>${icon(ic,22)}<h2 id="title-${key}">${title}</h2>
      <button type="button" class="check-switch" role="switch" aria-checked="${enabled}"
        aria-labelledby="title-${key}" id="auto-${key}" data-go="auto-${key}" ${busy()?'disabled':''}></button></header>
    <strong>${when}</strong><p>${description}</p>
    <footer>${maintenanceResult(key)}${action}</footer>
  </section>`;
}

function smartReason(reason){
  const reasons={
    not_configured:t('Entita není přiřazená.','No entity assigned.'),
    pending:t('Čeká na první kontrolu.','Waiting for the first check.'),
    offline:t('Disk není v doplňku dostupný.','Drive unavailable in the app.'),
    drive_changed:t('Disk se změnil. Zkontrolujte přiřazení entity.','The drive changed. Check its entity assignment.'),
    missing:t('Home Assistant tuto entitu nenašel.','Home Assistant could not find this entity.'),
    unavailable:t('Entita neposkytuje stav.','The entity has no available state.'),
    unsupported:t('Entita nemá podporovaný typ nebo stav.','The entity type or state is unsupported.'),
    stale:t('Údaj je zastaralý. Poslední čtení proběhlo před více než 36 hodinami.','The reading is out of date. It is over 36 hours old.'),
    api_error:t('Údaje z Home Assistantu se nepodařilo načíst.','Could not read the data from Home Assistant.'),
    config_error:t('Zkontrolujte nastavení SMART.','Check the SMART settings.')
  };
  return Object.hasOwn(reasons,reason)?reasons[reason]:t('Stav nelze zjistit.','No reliable reading available.');
}

function smartDrives(){
  const rows=smartRows();
  return `<div class="section-head"><h2>${t('Stav disků podle SMART','SMART drive health')}</h2>
      ${btn('check-smart','scan',t('Aktualizovat stav','Refresh status'),'plain','',busy())}</div>
    <div class="smart-drives">${rows.map(([path,row],i)=>{
      // Only a reading from an assigned entity can establish drive health.
      const reason=!online?'api_error':path!=='system'&&!mount(path)?'offline':
        state.changed_sources?.includes(path)?'drive_changed':row.reason;
      const status=row.entity&&!reason?row.status:'unknown';
      const good=status==='ok',problem=status==='problem';
      const label=good?t('V pořádku','Healthy'):problem?t('Problém','Problem'):t('Neznámý stav','Unknown');
      return `<div class="smart-row">${icon(path==='system'?'server':'hdd',22)}
        <div><bdi>${esc(smartPath(path))}</bdi>${row.entity?`<small><bdi>${esc(row.entity)}</bdi></small>`:''}</div>
        <div><span class="status ${good?'on':problem?'bad':''}">${label}</span>
          ${!good&&!problem?`<small>${smartReason(reason)}</small>`:''}
          ${row.checked?`<small>${t('Kontrola','Checked')} · ${date(row.checked)}</small>`:''}</div>
        ${btn('smart-edit-'+i,'tune',row.entity?t('Upravit entitu','Edit entity'):t('Přiřadit entitu','Assign entity'),'soft','',busy()||!row.entity&&!smartConnected(path))}</div>`;
    }).join('')||report(t('Zatím nejsou nastavené žádné disky.','No drives are configured yet.'))}</div>
    <p class="smart-help">${t('Použijte entitu z Home Assistantu, která hlásí celkový stav SMART daného disku. Bez této informace nelze zdraví disku určit.','Use a Home Assistant entity that reports the drive’s overall SMART health. Without that reading, drive health is unknown.')}</p>`;
}

function maintenancePage(options=false){
  if(!options&&state.job.running&&state.job.action==='check')return operationPage(false);
  const title=options?'':heading(maintenanceName());
  if(!maintenanceReady())return title+report(t('Nastavení kontrol není dostupné. Zkuste obnovit stav.','Check settings are unavailable. Try refreshing the status.'),'warn')+
    btn('rescan','history',t('Načíst znovu','Retry'),'soft');
  const job=state.job;
  return title+`<div class="maintenance">
    ${options?'':storageNotices()}
    ${!options&&(job.running||job.action==='quick-check'||job.action==='test-restore'&&job.status==='partial'||job.status==='error'&&['check','test-restore','check-smart'].includes(job.action))?jobBand():''}
    <p class="checks-intro">${t('Po měsíčním termínu počká rychlá kontrola i zkušební obnova na dokončení příští zálohy. Disky se kvůli nim samostatně neprobouzejí. Ruční kontrola se spustí ihned.',
      'Once due, the monthly quick check and restore test wait for the next backup to finish. They do not wake drives separately. Manual checks start immediately.')}</p>
    ${rescueCheckNotice()}
    <div class="check-grid">
      ${maintenanceCard('integrity','verify',verifyName(),t('První neděli v měsíci po 03:00','First Sunday of the month after 03:00'),
        quickScope(),btn('quick-check','verify',t('Zkontrolovat teď','Check now'),'soft','',!canQuickCheck()))}
      ${maintenanceCard('sample','restore',t('Zkušební obnova','Restore test'),t('První den v měsíci po 03:00','First day of the month after 03:00'),
        t('Na každém cíli vybere až dva soubory do 256 KiB. Obnoví je do dočasného úložiště a ověří jejich obsah.','Selects up to two files of up to 256 KiB each per destination. Restores them to temporary storage and checks their contents.'),
        btn('test-restore','restore',t('Vyzkoušet obnovu','Test restore'),'soft','',!canTestRestore()))}
      ${maintenanceCard('smart','activity',t('Sledování SMART','SMART monitoring'),t('Každý den','Daily'),
        t('Načte stav z přiřazených entit v Home Assistantu. Pro každý disk vyberte jeho vlastní entitu níže.','Reads the assigned Home Assistant entities. Choose the matching entity for each drive below.'))}
      ${maintenanceCard('notify','bell',t('Upozornění','Alerts'),t('V Home Assistantu','In Home Assistant'),
        t('Při potížích se zálohováním, kontrolou nebo stavem disku zobrazí upozornění v Home Assistantu.','Shows an alert in Home Assistant if a backup or check fails or a drive reports a problem.'))}
    </div>
    <section class="full-check"><div><h2>${fullCheckName()}</h2>
      <p>${t('Pouze ručně po potvrzení. Přečte všechna data a může běžet hodiny až dny.',
        'Manual only, with confirmation. Reads all data and may take hours or days.')}</p></div>
      ${btn('full-check','shield',t('Úplná kontrola…','Full check…'),'plain','',!canCheck())}</section>
    ${smartDrives()}
  </div>`;
}

function editSmart(index){
  const selected=smartRows()[index];
  if(!selected||busy())return;
  const [path,{entity}]=selected;
  smartEditor={path,entity,identity:smartIdentity(path)};
  const suggestions=state.maintenance.suggestions;
  const ids=Array.isArray(suggestions)?suggestions.filter(smartId):[];
  modal(t('Entita SMART','SMART entity'),`<p><bdi>${esc(smartPath(path))}</bdi></p>
    <p>${t('Vyberte v Home Assistantu entitu celkového stavu SMART právě tohoto disku. Bez ní nelze jeho stav vyhodnotit.','Choose the Home Assistant entity for this exact drive’s overall SMART health. Without it, the drive’s status cannot be assessed.')}</p>
    <p>${t('Použijte binární senzor třídy problem (on znamená problém) nebo senzor se stavem PASSED/FAILED či OK/BAD.','Use a binary sensor with device class problem (on means a problem), or a sensor reporting PASSED/FAILED or OK/BAD.')}</p>
    <label for="smart-entity">${t('ID entity','Entity ID')}</label>
    <input id="smart-entity" maxlength="255" list="smart-suggestions" autocomplete="off" autocapitalize="none" spellcheck="false"
      aria-describedby="smart-validation" value="${esc(entity)}" placeholder="binary_sensor.disk_smart_problem">
    <datalist id="smart-suggestions">${ids.map(id=>`<option value="${esc(id)}"></option>`).join('')}</datalist>
    <small role="status" id="smart-validation"></small>`,
    cancelButton()+(entity?btn('smart-unlink',null,t('Zrušit přiřazení','Unlink entity'),'plain'):'')+
    btn('smart-save','check',t('Uložit','Save'),'primary','',true));
  smartControls();
}

function smartControls(){
  const input=$('#smart-entity');
  if(!dlg.open||!smartEditor||!input)return;
  const {path,entity,identity}=smartEditor;
  const stale=state.maintenance?.disks?.[path]?.entity!==entity||identity!==smartIdentity(path);
  if(stale)smartEditor.changed=true;
  const disabled=busy()||smartEditor.changed;
  const value=input.value.trim(),valid=smartId(value);
  input.disabled=!!disabled||!smartConnected(path);
  $('#smart-validation').textContent=smartEditor.changed?t('Disk nebo přiřazení se změnilo. Otevřete nastavení znovu.','The drive or assignment changed. Reopen this dialog.'):
    !smartConnected(path)?disconnected():value&&!valid?t('Zadejte ID entity sensor nebo binary_sensor.','Enter a sensor or binary_sensor entity ID.'):'';
  $('[data-go=smart-save]').disabled=input.disabled||!valid||value===entity;
  const unlink=$('[data-go=smart-unlink]');
  if(unlink)unlink.disabled=!!disabled;
}

function maintenanceAction(action){
  if(page!=='maintenance'||busy()||!maintenanceReady())return;
  if(action==='test-restore')return canTestRestore()&&submit(action);
  if(action==='check-smart')return submit(action);
  if(action.startsWith('auto-')){
    const key=action.slice(5),config=state.maintenance.config;
    if(maintenanceKeys.includes(key))return submit('maintenance',{...config,[key]:!config[key]});
  }
  if(action.startsWith('smart-edit-'))return editSmart(Number(action.slice(11)));
  if(!dlg.open||!$('#smart-entity')||!['smart-save','smart-unlink'].includes(action))return;
  smartControls();
  if($('[data-go="'+action+'"]')?.disabled===false)
    return submit('smart',{path:smartEditor.path,entity:action==='smart-save'?$('#smart-entity').value.trim():''});
}
