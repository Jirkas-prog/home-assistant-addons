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
function planSummary(){
  const c=state.config,p=policyFor(c);
  const item=(iconName,label,value)=>`<div>${icon(iconName,19)}<span>${label}</span><strong>${value}</strong></div>`;
  return `<section class="plan-summary" aria-label="${scheduleName()}">
    <header><h2>${scheduleName()}</h2>
      ${btn('plan-edit','tune',t('Upravit plán','Edit schedule'),'plain','',!c.accepted||!pathsBy('target').length||settingsLocked())}</header>
    ${item('calendar',t('Automatické zálohy','Automatic backups'),frequency(c))}
    ${item('clock',t('Další záloha','Next backup'),c.enabled?nextRun():t('Nenaplánováno','Not scheduled'))}
    ${item('history',t('Denní / týdenní verze','Daily / weekly copies'),`${p.keep_daily} / ${p.keep_weekly}`)}
    ${item('shield',t('Rezerva na každém cíli','Reserve per destination'),amount(c.reserve_gb)+' GB')}
  </section>`;
}

// Keep the route visible even before the first copy. Folder names are assigned
// on the destination and may differ from the source name after a collision.
function planRow({kind,source,target,name,detail,destination,active,tools,recovery='',notice=[]}){
  const archive=kind==='archive',drive=kind==='drive';
  const [note,tone]=notice;
  const label=active?t('Aktivní','Active'):t('Neaktivní','Inactive');
  return `<div class="rule-row" data-kind="${kind}" data-source="${esc(source)}" data-target="${esc(target)}">
    <div class="rule-source disk${drive?1:0}">
      ${icon(archive?'server':drive?'hdd':'folder',21)}
      <div><strong><bdi>${esc(name)}</bdi></strong><small>${detail}</small></div>
    </div>
    ${icon('arrow',18)}
    <div class="rule-dest"><strong><bdi>${target?esc(shortPath(target)):t('Bez cíle','No destination')}</bdi></strong>
      <small><bdi dir="ltr">${esc(destination)}</bdi></small></div>
    <div class="rule-state"><small class="status ${active&&!note?'on':''}">${label}</small>
      ${note?`<small class="rule-note ${tone}">${esc(note)}</small>`:''}</div>
    <div class="rule-tools">${tools}</div>
    ${recovery}
  </div>`;
}

function planSource(job,targetIndex){
  const {source,target}=job,i=state.jobs.indexOf(job);
  const kind=source==='/media'?'media':source==='/share'?'share':'drive';
  const folder=kind!=='drive',included=i>=0;
  const name=sourceLabel(source);
  const unavailable=folder&&!folderAvailable(source);
  const latest=target&&versionsFor(source,target)[0];
  const root=rootFolder(latest,source);
  const destination=!target?t('Vyberte zálohovací disk','Choose a backup drive'):root?root+'Aktualni/':target+'/Zalohy/';
  const route=source+(target?' → '+target:'');
  let tools;
  if(included){
    const toggle=job.enabled?t('Vypnout','Disable'):t('Zapnout','Enable');
    const edit=target?t('Upravit','Edit'):chooseDestination();
    tools=(target?btn('pair-toggle-'+i,job.enabled?'pause':'play',toggle,'plain',toggle+' · '+route,settingsLocked()||unavailable&&!job.enabled):'')+
      btn('pair-edit-'+i,target?'edit':'plus',edit,'plain',edit+' · '+route,settingsLocked())+
      btn('pair-remove-'+i,'remove',t('Odebrat','Remove'),'plain',t('Odebrat ze zálohování','Remove from backups')+' · '+route,settingsLocked());
  }else{
    const add=t('Zapnout','Enable');
    tools=btn('folder-'+kind+'-'+targetIndex,'play',add,'plain',add+' · '+route,
      settingsLocked()||unavailable||!mount(target)?.writable||state.targets[target]!=='ready');
  }
  const recovery=latest&&!folder?`<div class="pair-recovery">
    <small>${icon('history',16)}${t('Poslední záloha','Latest backup')} · ${date(latest.time)}</small>
    ${btn('pair-replace-'+i,'replace',replaceName(),'plain',replaceName()+' · '+route,busy()||!mount(target))}
  </div>`:'';
  const detail=`${folder?'Home Assistant':t('Datový disk','Data drive')} · <bdi dir="ltr">${esc(source)}</bdi>`;
  return planRow({kind,source,target,name,detail,destination,active:!!target&&job.enabled,
    notice:driveNotice(job),tools,recovery});
}

function planTarget(target,i){
  const jobs=state.jobs.filter(j=>j.target===target);
  const active=jobs.some(j=>j.enabled);
  const entry=state.direct?.[target],lock=archiveLock(target),disk=mount(target);
  const phase=state.job.running&&['backup','rescue'].includes(state.job.action)&&state.job.target===target;
  const pending=state.targets[target]==='pending';
  const blocked=!disk?.writable||state.targets[target]!=='ready'||archiveBlocked(entry);
  const usbBlocked=entry?.transport==='usb'&&blocked;
  const status=phase?t('Zálohuje se','Backing up'):!disk?disconnected():
    pending?t('Čeká na ověření','Awaiting verification'):!active?t('Neaktivní','Inactive'):
    blocked?t('Záloha není připravená','Backup not ready'):t('Připraveno','Ready');
  const configure=t('Nastavit','Configure');
  const notice=usbBlocked?[t('Zápis na USB není dostupný. SSD se nepoužije.','USB writing unavailable. No SSD fallback.'),'bad']:
    !disk?[disconnected(),'bad']:pending||entry?.mode==='pending'?[t('Čeká na ověření','Awaiting verification'),'wait']:
    blocked?[t('Zkontrolujte připojení a nastavení archivu.','Check the connection and archive settings.'),'bad']:[];
  const archive=planRow({
    kind:'archive',source:'Home Assistant',target,name:'Home Assistant',
    detail:t('Systémová záloha · archiv .tar','System backup · .tar archive'),
    destination:target+'/Zalohy/Home_Assistant/',
    active,notice,
    tools:btn('archive-open-'+i,'tune',configure,'plain',configure+' · Home Assistant → '+target+(lock?' · '+lock:''),!!lock||sending)
  });
  return `<article class="plan-target" data-target="${esc(target)}">
    <header>
      <div class="rule-source disk2">${icon('shield',24)}<div>
        <h2><bdi>${esc(shortPath(target))}</bdi></h2>
        <small><bdi dir="ltr">${esc(target)}</bdi>${disk?' · '+bytes(disk.free)+' '+t('volno','free'):''}</small>
      </div></div>
      <span class="status ${pending?'wait':!disk||blocked&&active?'bad':active?'on':''}">${status}</span>
      ${btn('plan-add-'+i,'plus',t('Přidat zdroj','Add source'),'plain',t('Přidat zdroj pro','Add source to')+' '+target,settingsLocked()||!disk?.writable)}
    </header>
    ${archive}
    ${jobs.filter(j=>!isLocalFolder(j.source)).map(job=>planSource(job,i)).join('')}
    ${sharedFolderPaths.map(source=>planSource(jobs.find(j=>j.source===source)||{source,target},i)).join('')}
    <footer>${icon('info',16)}<span>${active?
      t('Na tento disk se při každé záloze uloží jeden společný archiv Home Assistantu.','Each backup saves one shared Home Assistant archive on this drive.'):
      t('Bez zapnutého zdroje se na tento disk neukládá ani systémový archiv.','Enable a source to include the system archive on this drive.')}</span></footer>
  </article>`;
}

function planPage(){
  const targets=pathsBy('target'),waiting=state.jobs.filter(j=>!j.target);
  return `<div class="section-head primary-head"><h1>${planName()}</h1>
    ${btn('pair-add','plus',addDriveName(),'primary','',settingsLocked())}</div>
    ${state.warning?report(localized(state.warning),'danger'):''}
    ${state.job.running&&!state.replacement?`<div class="plan-progress">
      <p>${t('Zálohování můžete upravit po dokončení úlohy.','You can edit backups once the current job finishes.')}</p>
      ${btn('home','clock',t('Zobrazit průběh','View progress'),'plain')}</div>`:''}
    ${state.job.action==='manage'&&state.job.status==='error'?report(localized(state.job.message),'danger'):''}
    ${state.jobs.length?planSummary():''}
    ${targets.length?`<div class="plan-intro"><h2>${t('Co a kam se zálohuje','Sources and destinations')}</h2>
      <p>${sharedFolderScope()} ${t('Datové disky přidejte samostatně.','Add data drives separately.')}</p>
    </div>`:''}
    ${targets.map(planTarget).join('')}
    ${waiting.length?`<article class="plan-waiting"><header><h2>${t('Zdroje bez cíle','Sources without a destination')}</h2>
      ${!targets.length?`<small>${t('Nejdřív vyberte cíl. Potom můžete nastavit plán.','Choose a destination first, then set the schedule.')}</small>`:''}</header>
      ${waiting.map(job=>planSource(job)).join('')}</article>`:''}
    ${state.jobs.length?'':`<div class="no-drives"><p>${t('Přidejte první zdroj a vyberte disk, kam chcete zálohovat. S nastavením vám pomůže průvodce.','Add your first source and choose a backup drive. The setup guide can walk you through the steps.')}</p>
      ${btn('wizard','tune',setupName(),'soft','',settingsLocked())}</div>`}
    <details class="plan-scope" id="plan-scope"><summary>${t('Obsah záloh a výjimky','Included and excluded files')}</summary>
      <p>${archiveScope()}</p><p>${esc(fileLayout())}</p>
      <p>${fileScope()} ${t('Tento plán nemění samostatný plán zálohování Home Assistantu.','This schedule leaves Home Assistant’s own backup schedule unchanged.')}</p>
      <p>${archiveRisk()}</p></details>`;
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
