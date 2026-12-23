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
  const label=notify?t('Poslední upozornění','Last alert'):t('Poslední kontrola','Last check');
  if(!last)return `<small>${notify?t('Zatím žádné upozornění','No alerts yet'):t('Zatím bez výsledku','No results yet')}</small>`;
  const status=last.status, tag=status==='ok'&&key!=='smart'?'on':['problem','error'].includes(status)?'bad':'';
  const text=status==='ok'?(notify?t('Odesláno','Sent'):key==='smart'?t('Bez hlášených problémů','No problems reported'):t('V pořádku','Passed')):
    status==='partial'?t('Neúplné údaje','Incomplete readings'):
    status==='problem'?t('Problém','Problem'):status==='error'?t('Chyba','Failed'):t('Neznámý stav','Unknown');
  const counts=[];
  if(Number.isSafeInteger(last.files)&&last.files>=0)counts.push(t('Souborů','Files')+' · '+amount(last.files));
  if(Number.isFinite(last.bytes)&&last.bytes>=0)counts.push(bytes(last.bytes));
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
    ${!options&&(job.running||job.status==='error'&&['check','test-restore','check-smart'].includes(job.action))?jobBand():''}
    <p class="checks-intro">${t('Měsíční kontroly mohou proběhnout i při vypnutém plánu zálohování. Změny přepínačů se ukládají ihned.','Monthly checks can run even when scheduled backups are off. Switch changes are saved immediately.')}</p>
    ${rescueCheckNotice()}
    <div class="check-grid">
      ${maintenanceCard('integrity','shield',t('Kontrola integrity','Integrity check'),t('První neděli v měsíci po 03:00','First Sunday of the month after 03:00'),
        t('Ověří uložené soubory i archivy Home Assistantu. U velkých záloh může čtení celého obsahu trvat několik hodin.','Checks the backed-up files and Home Assistant archives. Reading a large backup can take several hours.'),
        btn('check','verify',t('Ověřit teď','Verify now'),'soft','',!canCheck()))}
      ${maintenanceCard('sample','restore',t('Zkušební obnova','Restore test'),t('První den v měsíci po 03:00','First day of the month after 03:00'),
        t('Pro každou aktivní dvojici disků obnoví do dočasné složky až tři náhodné soubory do 64 MiB a ověří jejich obsah. Neúplné zálohy testuje zvlášť.','For each active drive pair, restores up to three random files of up to 64 MiB each into a temporary folder and verifies their contents. Incomplete backups are tested separately.'),
        btn('test-restore','restore',t('Vyzkoušet obnovu','Test restore'),'soft','',!canTestRestore()))}
      ${maintenanceCard('smart','activity',t('Sledování SMART','SMART monitoring'),t('Každý den','Daily'),
        t('Načte stav z přiřazených entit v Home Assistantu. Pro každý disk vyberte jeho vlastní entitu níže.','Reads the assigned Home Assistant entities. Choose the matching entity for each drive below.'))}
      ${maintenanceCard('notify','bell',t('Upozornění','Alerts'),t('V Home Assistantu','In Home Assistant'),
        t('Při potížích se zálohováním, kontrolou nebo stavem disku zobrazí upozornění v Home Assistantu.','Shows an alert in Home Assistant if a backup or check fails or a drive reports a problem.'))}
    </div>
    ${!state.history.length&&!storedRescueTargets().length&&!state.warning&&!unavailableTargets().length?report(t('Kontroly budou dostupné po dokončení první zálohy, i když některé položky vynechá.','Checks become available after the first backup finishes, even if some items were skipped.')):''}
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
