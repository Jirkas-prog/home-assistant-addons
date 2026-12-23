'use strict';
const everyDay = [1,2,3,4,5,6,7];
function policyFor(config){
  return config.policy ?? {weekdays:everyDay,keep_daily:7,keep_weekly:4};
}
function retentionLabel({keep_daily:d,keep_weekly:w}){
  return t(`Denní verze · ${d}   /   Týdenní verze · ${w}`,`Daily copies · ${d}   /   Weekly copies · ${w}`);
}
function weekday(n,long=false){
  return new Intl.DateTimeFormat(locale(),{weekday:long?'long':'short',timeZone:'UTC'})
    .format(new Date(Date.UTC(2024,0,n)));
}
function weekdaysLabel(c){
  const days=policyFor(c).weekdays;
  return days.length===7?t('Denně','Every day'):days.map(n=>weekday(n)).join(', ');
}
function frequency(c){
  if(needsFileConsent())return awaitingConsent();
  return c.enabled?weekdaysLabel(c)+' · '+esc(c.schedule):t('Pouze ručně','Manual only');
}
// Use the server's wall-clock day and time, including when the browser is abroad.
function scheduledRun(c,preview=false){
  if(!c.enabled)return t('Pouze ručně','Manual only');
  const today=state.now?.slice(0,10), time=state.now?.slice(11,16);
  if(!today||!time)return '—';
  const date=new Date(today+'T00:00:00Z'), days=policyFor(c).weekdays;
  for(let i=0;i<=7;i++,date.setUTCDate(date.getUTCDate()+1)){
    if(!days.includes(date.getUTCDay()||7)||date.toISOString().slice(0,10)<=(state.scheduled||''))continue;
    if(!i&&time>=c.schedule){
      if(preview)continue;
      return state.job.running?t('Po skončení úlohy','After the current job'):t('Čeká na spuštění','Due now');
    }
    const label=i===0?t('Dnes','Today'):i===1?t('Zítra','Tomorrow'):
      date.toLocaleDateString(locale(),{weekday:'short',day:'numeric',month:'short',timeZone:'UTC'});
    return label+' · '+esc(c.schedule);
  }
  return '—';
}
Object.assign(messages,{
  'Invalid backup policy.':'Neplatná pravidla zálohování.',
  'Select at least one weekday in ISO order (1–7).':'Vyberte alespoň jeden den v týdnu.',
  'Daily retention must be between 1 and 365.':'Počet denních verzí musí být 1 až 365.',
  'Weekly retention must be between 0 and 104.':'Počet týdenních verzí musí být 0 až 104.',
  'Use schedule settings to change the backup policy.':'Pravidla změňte v nastavení plánu zálohování.'
});
function planSummary(canAdd){
  const c=state.config,p=policyFor(c);
  const title=t('Obsah záloh a výjimky','Included and excluded files');
  return `<section class="qb-schedule plan-summary" aria-label="${scheduleName()}">
    <details class="plan-scope" id="plan-scope">
      <summary title="${title}">
        <i>${icon('calendar',22)}</i>
        <span class="qb-copy"><span role="heading" aria-level="2">${t('Plán zálohování','Backup schedule')}</span>
          <small>${frequency(c)}<span class="qb-split"> · </span>${t('Denní verze','Daily copies')} ${p.keep_daily} · ${t('Týdenní verze','Weekly copies')} ${p.keep_weekly}</small>
        </span>
      </summary>
      <div class="qb-scope">
        <p>${t('Další záloha','Next backup')} · ${c.enabled?nextRun():t('Nenaplánováno','Not scheduled')}<br>
          ${t('Rezerva na každém cíli','Reserve per destination')} · ${amount(c.reserve_gb)} GB</p>
        <h3>${title}</h3>
        <p>${archiveScope()}</p><p>${sharedFolderScope()}</p><p>${esc(fileLayout())}</p>
        <p>${fileScope()} ${t('Tento plán nemění samostatný plán zálohování Home Assistantu.','This schedule leaves Home Assistant’s own backup schedule unchanged.')}</p>
        <p>${archiveRisk()}</p>
        ${canAdd?btn('pair-add','plus',addDriveName(),'soft','',settingsLocked()):''}
      </div>
    </details>
    ${btn('plan-edit','tune',t('Upravit plán','Edit schedule'),'plain','',!c.accepted||!pathsBy('target').length||settingsLocked())}
  </section>`;
}

function planRow({kind,source,target,active,latest,tools,notice=[],help=''}){
  const archive=kind==='archive',glyph={archive:'server',drive:'hdd',media:'album',share:'folder'}[kind];
  const [note,tone]=notice;
  const name=archive?'Home Assistant':sourceLabel(source);
  const detail=archive?t('Systémový archiv Home Assistantu (.tar)','Home Assistant system archive (.tar)'):source;
  // Only the catalog knows the final folder name when source names collide.
  const sub=archive?'Home_Assistant':latest?.folders?.[source];
  const dest=!target?t('Bez cíle','No destination'):sub||'Zalohy';
  const suffix=!archive&&sub?'<span class="qb-end"> / Aktualni</span>':'';
  const path=target+'/Zalohy/'+(sub?sub+'/'+(archive?'':'Aktualni/'):'');
  const label=active?t('Aktivní','Active'):t('Neaktivní','Inactive');
  // A poll can reorder targets. Restore the same route, never its old index.
  const id='qb-route-'+encodeURIComponent(source)+':'+encodeURIComponent(target);
  return `<details class="qb-line rule-row" id="${id}" name="backup-routes" data-kind="${kind}" data-source="${esc(source)}" data-target="${esc(target)}">
    <summary class="qb-route qb-cols" title="${esc(target?source+' → '+path:source)}">
      <span class="qb-from rule-source"><i class="qb-${glyph}">${icon(glyph,19)}</i><b>${esc(name)}</b></span>
      <span class="qb-arrow">${icon('arrow',18)}</span>
      <span class="qb-dest rule-dest">${icon('folder',17)}<span>${esc(dest)}${suffix}</span></span>
      <span class="qb-state rule-state${active&&!note?' is-on':''}"><span class="status${active&&!note?' on':''}">${label}</span></span>
      <span class="qb-arrowhead">${icon('right',18)}</span>
      ${note?`<small class="rule-note ${tone}">${esc(note)}</small>`:''}
    </summary>
    <section class="qb-detail">
      <div data-field="source"><span>${t('Zdroj','Source')}</span><bdi>${esc(detail)}</bdi></div>
      ${target?`<div data-field="path"><span>${sub?t('Úplná cesta','Full path'):t('Základní složka','Base folder')}</span><bdi dir="ltr">${esc(path)}</bdi></div>`:''}
      ${latest?`<div data-field="latest"><span>${t('Poslední záloha','Latest backup')}</span>${date(latest.time)}</div>`:''}
      ${target&&!sub?`<p>${t('Přesná cesta se zobrazí po první záloze tohoto zdroje.','The full path will appear after the first backup of this source.')}</p>`:''}
      ${help?`<p>${esc(help)}</p>`:''}
      <div class="qb-actions">${tools}</div>
    </section>
  </details>`;
}

function planSource(job,targetIndex){
  const {source,target}=job,i=state.jobs.indexOf(job);
  const kind=source==='/media'?'media':source==='/share'?'share':'drive';
  const folder=kind!=='drive',unavailable=folder&&!folderAvailable(source);
  const latest=target&&versionsFor(source,target)[0];
  const route=source+(target?' → '+target:'');
  let tools;
  if(i>=0){
    const toggle=job.enabled?t('Vypnout','Disable'):t('Zapnout','Enable');
    const edit=target?t('Upravit','Edit'):chooseDestination();
    tools=btn('pair-edit-'+i,target?'tune':'plus',edit,'soft',edit+' · '+route,settingsLocked());
    if(target)tools+=btn('pair-toggle-'+i,job.enabled?'pause':'play',toggle,'plain',toggle+' · '+route,settingsLocked()||unavailable&&!job.enabled);
    if(latest&&!folder)tools+=btn('pair-replace-'+i,'replace',replaceName(),'plain',replaceName()+' · '+route,busy()||!mount(target));
    tools+=btn('pair-remove-'+i,'remove',t('Odebrat','Remove'),'plain',t('Odebrat ze zálohování','Remove from backups')+' · '+route,settingsLocked());
  }else{
    const add=t('Zapnout','Enable');
    tools=btn('folder-'+kind+'-'+targetIndex,'play',add,'soft',add+' · '+route,
      settingsLocked()||unavailable||!mount(target)?.writable||state.targets[target]!=='ready');
  }
  return planRow({kind,source,target,active:!!target&&job.enabled,latest,tools,notice:driveNotice(job),
    help:folder?t('Soubory se ukládají samostatně mimo archiv .tar. Připojené disky, cíl zálohy a symbolické odkazy se vynechají.','Files are copied separately outside the .tar archive. Mounted drives, the backup destination and symbolic links are skipped.'):''});
}

function planTarget(target,i){
  const jobs=state.jobs.filter(j=>j.target===target);
  const active=jobs.some(j=>j.enabled);
  const entry=state.direct?.[target],lock=archiveLock(target),disk=mount(target);
  const phase=state.job.running&&['backup','rescue'].includes(state.job.action)&&state.job.target===target;
  const pending=state.targets[target]==='pending';
  const blocked=!disk?.writable||state.targets[target]!=='ready'||archiveBlocked(entry);
  const usbBlocked=entry?.transport==='usb'&&blocked;
  const notice=usbBlocked?[t('Zápis na USB není dostupný. SSD se nepoužije.','USB writing unavailable. No SSD fallback.'),'bad']:
    !disk?[disconnected(),'bad']:pending||entry?.mode==='pending'?[t('Čeká na ověření','Awaiting verification'),'wait']:
    blocked?[t('Zkontrolujte připojení a nastavení archivu.','Check the connection and archive settings.'),'bad']:[];
  const configure=t('Nastavit archiv','Configure archive');
  const archive=planRow({
    kind:'archive',source:'Home Assistant',target,active,notice,
    latest:state.history.find(r=>jobTarget(r)===target),
    help:active?t('Na tento disk se při každé záloze uloží jeden společný archiv Home Assistantu.','Each backup saves one shared Home Assistant archive on this drive.'):
      t('Bez zapnutého zdroje se na tento disk neukládá ani systémový archiv.','Enable a source to include the system archive on this drive.'),
    tools:btn('archive-open-'+i,'tune',configure,'soft',configure+' · Home Assistant → '+target+(lock?' · '+lock:''),!!lock||sending)
  });
  return `<article class="qb-card plan-target" data-target="${esc(target)}">
    <header class="qb-header">
      <div class="qb-disk">${icon('shield',25)}</div>
      <div class="qb-copy"><h2 title="${esc(target)}"><bdi>${esc(shortPath(target))}</bdi></h2>
        <small>${t('Zálohovací disk','Backup drive')}${Number.isFinite(disk?.free)?' · '+bytes(disk.free)+' '+t('volno','free'):''}${phase?' · '+t('Zálohuje se','Backing up'):''}</small>
      </div>
      ${btn('plan-add-'+i,'plus',addDriveName(),'soft',t('Přidat zdroj pro','Add source to')+' '+target,settingsLocked()||!disk?.writable)}
    </header>
    <div class="qb-labels qb-cols" aria-hidden="true"><span>${t('Zdroj','Source')}</span><span></span>
      <span>${t('Cílová složka','Destination folder')}</span><span>${t('Stav','Status')}</span></div>
    ${archive}
    ${jobs.filter(j=>!isLocalFolder(j.source)).map(job=>planSource(job,i)).join('')}
    ${sharedFolderPaths.map(source=>planSource(jobs.find(j=>j.source===source)||{source,target},i)).join('')}
  </article>`;
}

function planPage(){
  const targets=pathsBy('target'),waiting=state.jobs.filter(j=>!j.target);
  const add=btn('pair-add','plus',addDriveName(),'soft','',settingsLocked());
  return `<div class="qb-page">
    <div class="section-head primary-head"><h1>${planName()}</h1>${btn('drives','hdd',storageName(),'plain')}</div>
    ${storageNotices()}
    ${state.job.running&&!state.replacement?`<div class="plan-progress">
      <p>${t('Zálohování můžete upravit po dokončení úlohy.','You can edit backups once the current job finishes.')}</p>
      ${btn('home','clock',t('Zobrazit průběh','View progress'),'plain')}</div>`:''}
    ${state.job.action==='manage'&&state.job.status==='error'&&!targetWarningCovered(state.job.message,unavailableTargets())?report(localized(state.job.message),'danger'):''}
    ${targets.map(planTarget).join('')}
    ${waiting.length?`<article class="qb-card plan-waiting"><header class="qb-header">
      <div class="qb-copy"><h2>${t('Zdroje bez cíle','Sources without a destination')}</h2>
        ${!targets.length?`<small>${t('Nejdřív vyberte cíl. Potom můžete nastavit plán.','Choose a destination first, then set the schedule.')}</small>`:''}</div>${add}</header>
      ${waiting.map(job=>planSource(job)).join('')}</article>`:''}
    ${state.jobs.length?planSummary(!waiting.length):`<div class="no-drives"><p>${t('Přidejte první zdroj a vyberte disk, kam chcete zálohovat. S nastavením vám pomůže průvodce.','Add your first source and choose a backup drive. The setup guide can walk you through the steps.')}</p>
      ${add}${btn('wizard','tune',setupName(),'soft','',settingsLocked())}</div>`}
  </div>`;
}
let planBaseline;
function editPlan(){
  if(settingsLocked()||!state.config.accepted||!pathsBy('target').length)return;
  planBaseline=JSON.stringify(state.config);
  plan={...state.config,policy:{...policyFor(state.config)}};
  const policy=plan.policy;
  const number=(id,label,hint,min,max,value)=>`<div class="field"><label for="${id}">${label}<small>${hint}</small></label>
    <input id="${id}" type="number" step="1" min="${min}" max="${max}" required value="${value}"></div>`;
  modal(scheduleName(),`<div id="rule-editor">
    <p>${t('Platí pro všechny aktivní zdroje a cíle v Drive Backup.','Applied to all active sources and destinations in Drive Backup.')}</p>
    <div class="field"><label for="enabled">${t('Automatické zálohy','Automatic backups')}<small id="rule-next"></small></label>
      <input id="enabled" type="checkbox" role="switch" ${plan.enabled?'checked':''}></div>
    <fieldset id="rule-days"><legend>${t('Dny v týdnu','Days of the week')}</legend><div>
      ${everyDay.map(n=>`<label><input type="checkbox" value="${n}" aria-label="${weekday(n,true)}" ${policy.weekdays.includes(n)?'checked':''}><span>${weekday(n)}</span></label>`).join('')}
    </div></fieldset>
    <div class="field"><label for="schedule">${t('Spustit v','Start time')}<small>${t('Místní čas Home Assistantu','Home Assistant local time')}</small></label>
      <input id="schedule" type="time" required value="${esc(plan.schedule)}"></div>
    ${number('reserve_gb',t('Rezerva na každém cíli','Reserve per destination'),'1 – 1 000 GB',1,1000,plan.reserve_gb)}
    ${number('keep_daily',t('Denní verze','Daily copies'),t('Poslední záloha za den · 1 až 365','Last backup each day · 1 to 365'),1,365,policy.keep_daily)}
    ${number('keep_weekly',t('Týdenní verze','Weekly copies'),t('Poslední záloha za týden · 0 až 104','Last backup each week · 0 to 104'),0,104,policy.keep_weekly)}
    <small>${t('Jedna verze může splnit obě pravidla. Doplněk může odstraňovat starší verze souborové kopie. Poslední úplná kopie zůstává chráněná.','One version can satisfy both rules. The app can retire older file versions. The latest complete copy stays protected.')}</small>
    <label class="choice" id="rule-consent" hidden><input type="checkbox" id="rule-confirm"><span>${t('Rozumím, že při další záloze může dojít k odebrání starších verzí.','I understand older copies may be removed on the next backup.')}</span></label>
    <div id="rule-warning" role="status"></div></div>`,
    cancelButton()+`<button type="button" class="primary" data-go="save-plan" id="save-plan">${icon('check')}${t('Uložit plán','Save schedule')}</button>`);
  planControls();
}
function planControls(){
  if(!dlg.open||!$('#rule-editor'))return;
  const disabled=settingsLocked()||planBaseline!==JSON.stringify(state.config);
  const p=plan.policy,old=policyFor(state.config);
  const reduced=p.keep_daily<old.keep_daily||p.keep_weekly<old.keep_weekly||plan.reserve_gb>state.config.reserve_gb;
  $('#rule-consent').hidden=!reduced;
  $('#rule-days').disabled=!plan.enabled;
  $('#schedule').disabled=!plan.enabled;
  const invalid=!validPlan(plan)||!$('#keep_daily').validity.valid||!$('#keep_weekly').validity.valid;
  const reason=disabled?t('Stav se změnil. Před uložením znovu otevřete plán.','The state changed. Reopen the schedule before saving.'):
    !p.weekdays.length?localized('Select at least one weekday in ISO order (1–7).'):
    invalid?t('Zkontrolujte čas a rozsah hodnot.','Check the time and allowed ranges.'):
    plan.enabled&&(!state.jobs.some(j=>j.enabled&&j.target)||state.setup!=='ready')?t('Pro automatické zálohy nejprve zapněte zdroj a ověřte cíl.','Enable a source and verify the destination before scheduling backups.'):'';
  $('#rule-next').textContent=reason?'—':scheduledRun(plan,true);
  $('#rule-warning').textContent=reason;
  $('#save-plan').disabled=!!reason||reduced&&!$('#rule-confirm').checked;
}
function updatePlan(el){
  if(el.id==='enabled'){
    plan.enabled=el.checked;
    if(!plan.enabled){
      if(!plan.policy.weekdays.length){
        plan.policy.weekdays=policyFor(state.config).weekdays;
        for(const day of dlg.querySelectorAll('#rule-days input'))day.checked=plan.policy.weekdays.includes(Number(day.value));
      }
      if(!$('#schedule').validity.valid)plan.schedule=$('#schedule').value=state.config.schedule;
    }
  }else if(el.id==='schedule')plan.schedule=el.value;
  else if(el.closest('#rule-days'))plan.policy.weekdays=[...dlg.querySelectorAll('#rule-days input:checked')].map(n=>Number(n.value));
  else if(['keep_daily','keep_weekly','reserve_gb'].includes(el.id)){
    if(el.id==='reserve_gb')plan.reserve_gb=el.valueAsNumber;
    else plan.policy[el.id]=el.valueAsNumber;
    $('#rule-confirm').checked=false;
  }
  planControls();
}
