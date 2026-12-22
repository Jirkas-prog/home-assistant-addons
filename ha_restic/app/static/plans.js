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
  return `<section class="plan-summary" aria-label="${t('Uložená pravidla','Saved rules')}">
    ${item('calendar',t('Spouštění','Schedule'),frequency(c))}
    ${item('clock',t('Příští spuštění','Next run'),c.enabled?nextRun():t('Nenaplánováno','Not scheduled'))}
    ${item('history',t('Denní / týdenní verze','Daily / weekly copies'),`${p.keep_daily} / ${p.keep_weekly}`)}
    ${item('shield',t('Rezerva na každém cíli','Reserve per destination'),amount(c.reserve_gb)+' GB')}
  </section>`;
}
function planSource(job){
  const i=state.jobs.indexOf(job);
  const [label,style]=driveState(job);
  const path=job.target, source=esc(job.source);
  const latest=path&&versionsFor(job.source,path)[0];
  const edit=path?t('Upravit','Edit'):t('Vybrat cíl','Choose destination');
  const toggle=job.enabled?t('Pozastavit','Pause'):t('Obnovit zálohování','Resume backups');
  const copy=path&&versionsFor(job.source,path)[0];
  const root=rootFolder(copy,job.source);
  const destination=path?`<strong>${fileLabel()}</strong><small>${root?esc(root)+'Aktualni/':esc(path)+'/Zalohy/'}</small>`:
    `<strong>${waitName()}</strong><small>${t('Zatím se nezálohuje','Not backed up yet')}</small>`;
  return `<div class="rule-row">
    <div class="rule-source disk1">${icon('hdd',21)}<div><strong>${esc(shortPath(job.source))}</strong><small>${source}</small></div></div>
    ${icon('arrow',18)}<div class="rule-dest">${destination}</div>
    <div class="rule-state"><small class="status ${style}">${label}</small>
      ${latest?`<small>${t('Naposledy','Last run')} · ${date(latest.time)}</small>`:''}</div>
    <div class="pair-tools">
      ${path?btn('pair-toggle-'+i,job.enabled?'pause':'play','','',toggle+' · '+job.source,settingsLocked()):''}
      ${btn('pair-edit-'+i,path?'edit':'plus',path?'':edit,'plain',edit+' · '+job.source,settingsLocked())}
      ${btn('pair-remove-'+i,'remove','','',t('Odebrat ze zálohování','Remove from backups')+' · '+job.source,settingsLocked())}
    </div></div>`;
}
function planTarget(target,i){
  const jobs=state.jobs.filter(j=>j.target===target);
  const active=jobs.filter(j=>j.enabled);
  const entry=state.direct?.[target], lock=archiveLock(target), disk=mount(target);
  const unavailable=!disk?.writable||state.targets[target]!=='ready'||archiveBlocked(entry);
  const phase=state.job.running&&state.job.action==='backup'&&state.job.target===target;
  const status=phase?t('Zálohuje se','Backing up'):!active.length?pausedName():unavailable?t('Cíl není připraven','Destination not ready'):frequency(state.config);
  const path=esc(target);
  return `<article class="plan-target">
    <header>
      <div class="rule-source disk2">${icon('shield',24)}<div><h2>${esc(shortPath(target))}</h2>
      <small>${path}${disk?' · '+bytes(disk.free)+' '+t('volno','free'):''}</small></div></div>
      <span class="status ${unavailable?'bad':active.length?'on':''}">${status}</span>
      ${btn('plan-add-'+i,'plus',t('Přidat zdroj','Add source'),'plain','',settingsLocked())}
    </header>
    <div class="rule-row">
      <div class="rule-source disk0">${icon('server',21)}<div><strong>Home Assistant</strong><small>${t('Systém, aplikace a databáze','System, apps and database')}</small></div></div>
      ${icon('arrow',18)}<div class="rule-dest"><strong>${t('Archiv .tar','Archive .tar')}</strong><small>${path}/Zalohy/Home_Assistant/</small></div>
      <div class="rule-state"><small class="status ${archiveBlocked(entry)?'bad':entry?.mode==='direct'?'on':'wait'}">${archiveMode(entry)}</small></div>
      <div class="rule-tools">${btn('archive-open-'+i,'tune',t('Zápis','Storage'),'plain',lock||t('Způsob zápisu archivu','Archive storage')+' · '+target,!!lock||sending)}</div>
    </div>
    ${jobs.map(planSource).join('')}
    <footer>${icon('info',16)}<span>${!active.length?t('Bez aktivního zdroje se na tento cíl neukládá ani systémový archiv.','With no active source, the system archive is also paused for this destination.'):
      t('Každý zdroj má vlastní složku pod Zalohy/. Pro celý cíl vznikne jeden archiv Home Assistantu.','Each source has its own folder under Zalohy/. Each destination gets one Home Assistant archive.')}</span></footer>
  </article>`;
}
function planPage(){
  if(state.replacement)return '';
  const targets=pathsBy('target'), waiting=state.jobs.filter(job=>!job.target);
  const title=t('Co a kam se zálohuje','What goes where');
  return `<div class="section-head primary-head"><h1>${planName()}</h1>
    ${btn('plan-edit','tune',t('Upravit pravidla','Edit rules'),'primary','',!targets.length||!state.config.accepted||settingsLocked())}</div>
    ${state.warning?report(localized(state.warning),'danger'):''}
    ${state.job.running?report(t('Změny budou dostupné po dokončení úlohy. Probíhající zálohu sledujte v Přehledu.','Editing is available once the job finishes. Follow the current backup in Overview.')):''}
    ${state.job.action==='manage'&&state.job.status==='error'?report(localized(state.job.message),'danger'):''}
    ${planSummary()}
    <div class="section-head"><h2>${title}</h2>${btn('pair-add','plus',t('Přidat zálohu','Add backup'),'soft','',settingsLocked())}</div>
    ${targets.map(planTarget).join('')}
    ${waiting.length?`<article class="plan-target">${waiting.map(planSource).join('')}</article>`:''}
    ${state.jobs.length?'':`<div class="no-drives"><p>${t('Zvolte zdroj dat a disk, kam chcete uložit zálohu.','Choose a data source and the drive to store the backup.')}</p>${btn('wizard','tune',setupName(),'plain','',busy())}</div>`}
    <details class="plan-scope" id="plan-scope"><summary>${t('Obsah záloh a výjimky','Included and excluded files')}</summary>
      <p>${archiveScope()}</p><p>${esc(fileLayout())}</p>
      <p>${fileScope()} ${t('Pravidla nemění samostatný plán zálohování Home Assistantu.','These rules leave Home Assistant’s own backup schedule unchanged.')}</p>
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
  modal(t('Pravidla zálohování','Backup rules'),`<div id="rule-editor">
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
    cancelButton()+`<button type="button" class="primary" data-go="save-plan" id="save-plan">${icon('check')}${t('Uložit pravidla','Save rules')}</button>`);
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
  const reason=disabled?t('Stav se změnil. Před uložením znovu otevřete pravidla.','The state changed. Reopen the rules before saving.'):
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
