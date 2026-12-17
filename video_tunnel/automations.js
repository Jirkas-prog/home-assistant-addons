'use strict';

const guardCount=value=>Number.isSafeInteger(value)&&value>=0;
const guardTime=value=>Number.isFinite(value)&&value>0&&value<=8640000000000;
function videoState(code){
 const labels={
  observing:t('Checking unfinished jobs','Ověřuji neuzavřené úlohy'),
  'awaiting-evidence':t('Checking other jobs before pausing intake','Ověřuji ostatní úlohy, fronta zatím běží'),
  draining:t('New video jobs on hold while encoders finish','Nové převody pozastaveny, běžící videa se dokončují'),
  paused:t('Video queue paused','Fronta videí je pozastavená'),
  cooldown:t('Waiting after a recovery attempt','Prodleva po pokusu o obnovu'),
  'video-busy':t('Waiting for active conversions to finish','Čekám na dokončení aktivních převodů'),
  'monitor-only':t('Monitoring only','Pouze sledování')
 };
 if(Object.hasOwn(labels,code))return labels[code];
 const state=stateName(code);
 return typeof state==='string'&&state!=='—'?state:t('Unknown agent state','Neznámý stav agenta');
}
function videoGuardStatus(item){
 const now=Date.now()/1000;
 if(!guardTime(item.seen))return ['notice',t('Waiting for the first check','Čekám na první kontrolu')];
 if(item.seen>now+60)return ['notice',t('Check the system clock','Zkontroluj systémový čas')];
 if(now-item.seen>=180)return ['notice',t('Agent heartbeat overdue','Agent dlouho neodpověděl')];
 if(['on','off'].includes(item.mode)&&item.enabled!==(item.mode==='on')){
  return ['notice',item.enabled?t('Agent still reports disabled','Agent zatím hlásí vypnuto'):t('Agent still reports enabled','Agent zatím hlásí zapnuto')];
 }
 const state=videoState(item.state);
 const issue=['check-input','check-worker','probe-error','control-unavailable'].includes(item.state);
 const ok=['normal','recovered'].includes(item.state)&&item.mode==='on'&&!item.suspects;
 const tone=issue?'issue':!item.enabled?'off':ok?'good':'notice';
 const summary=[state];
 if(!item.enabled&&item.state!=='monitor-only')summary.unshift(t('Automatic actions disabled','Automatické zásahy vypnuty'));
 if(guardCount(item.active)&&guardCount(item.matched)){
  summary.push(t('Immich active ','Aktivní v Immichu ')+item.active,t('With encoder ','S kodérem ')+item.matched);
  if(guardCount(item.routing))summary.push(t('With router ','U směrovače ')+item.routing);
 }
 if(guardCount(item.suspects)&&item.suspects)summary.push(t('Under observation ','Sledované ')+item.suspects);
 return [tone,summary.join(' · ')];
}
function videoGuardCard(title,cfg,st){
 const [tone,status]=videoGuardStatus({...st,enabled:cfg.enabled});
 const stamp=guardTime(st.seen)?dt(st.seen):t('No reports yet','Zatím bez hlášení');
 const minutes=Number.isInteger(cfg.minutes)&&cfg.minutes>=5&&cfg.minutes<=120?cfg.minutes:15;
 const count=value=>guardCount(value)?value:'—';
 const when=value=>guardTime(value)?dt(value>1e11?value/1000:value):'—';
 const jobList=value=>typeof value==='string'&&/^\d+(,\s*\d+)*$/.test(value)?value.split(',').map(x=>'#'+x.trim()).join(', '):'';
 const observed=guardCount(st.observed_seconds)?Math.floor(st.observed_seconds/60)+' min '+st.observed_seconds%60+' s':'—';
 const source=t('Advanced SSH & Web Terminal checks the video queue and sends reports to Expander. Refresh reads the latest report without starting a recovery.',
  'Agent v Advanced SSH & Web Terminal kontroluje frontu videí a posílá hlášení do Expanderu. Načtení hlášení nespouští obnovu.');
 const notes=t('The agent compares active Immich jobs with running encoders. The router can wait for a slot, test a connection or finish a transfer. These jobs are protected from recovery. See Offloading for individual wait reasons.',
  'Hlídač porovnává aktivní úlohy Immichu se skutečnými převody. Směrovač může čekat na volné místo, ověřovat spojení nebo dokončovat přenos. Tyto úlohy jsou před obnovou chráněné. Důvody čekání jednotlivých videí najdeš v Offloadingu.');
 const steps=[
  t('A job must still hold a lock after encoding, with no matching conversion during the whole observation period. The agent checks the success log or verifies a stable final MP4 created during this attempt, including its video track and duration.',
   'Úloha musí po celou dobu sledování držet zámek bez běžícího převodu. Hlídač ověří úspěch v protokolu nebo neměnný výsledný soubor MP4 z tohoto pokusu včetně obrazové stopy a délky.'),
  t('If PostgreSQL restarted within 90 seconds of a job starting, the agent can also verify a stalled job before encoding. The original must stay readable and unchanged. All jobs without an encoder or router must pass the checks before intake pauses.',
   'Pokud se PostgreSQL znovu spustilo do 90 sekund od začátku úlohy, hlídač ověří i úlohu bez hotového videa. Originál musí zůstat čitelný a beze změny. Příjem pozastaví až po ověření všech úloh bez kodéru a směrovače.'),
  t('Before recovery, it temporarily stops dispatching new video jobs and lets running conversions finish. A backup or a manually paused queue defers recovery.',
   'Před obnovou dočasně zastaví přidělování nových videí a nechá doběhnout rozpracované převody. Při záloze nebo ručně pozastavené frontě obnovu odloží.'),
  t('Monitoring continues with actions off. When enabled, the agent can act on a confirmed stall. It resumes intake after 30 minutes without a drop in active jobs or two hours in total, then waits an hour before trying again.',
   'Sledování pokračuje i s vypnutými zásahy. Po zapnutí může hlídač reagovat na už potvrzené zaseknutí. Pokud 30 minut neubude žádná aktivní úloha nebo čekání dosáhne dvou hodin, obnoví příjem a další pokus odloží o hodinu.'),
  t('After a final check it restarts the Immich background workers, restores the queue and verifies recovery. Other background work can pause briefly. It never clears the queue or deletes original files.',
   'Po závěrečné kontrole restartuje pracovníky Immichu, obnoví stav fronty a ověří výsledek. Ostatní úlohy na pozadí se mohou na chvíli přerušit. Hlídač nemaže frontu ani originály.')
 ];
 const history=()=> (Array.isArray(st.events)?st.events:[]).filter(Boolean).slice(-40).reverse().map(e=>
  '<div class="event"><time>'+safe(when(e.at))+'</time><span>'+safe([videoState(e.state),jobList(e.jobs),e.error].filter(Boolean).join(' · '))+'</span></div>'
 ).join('')||'<p>'+safe(t('No events recorded.','Zatím bez událostí.'))+'</p>';
 const report=()=>{
  const counts=[
   [t('Active in Immich','Aktivní v Immichu'),count(st.active)],
   [t('With an encoder','S běžícím kodérem'),count(st.matched)],
   [t('With the router','U směrovače'),count(st.routing)],
   [t('Under observation','Sledované úlohy'),count(st.suspects)],
   [t('Queued in Immich','Čekající v Immichu'),count(st.waiting)]
  ];
  const details=[
   ...(guardCount(st.suspects)&&st.suspects&&guardCount(st.via_output)&&guardCount(st.via_database??0)
       &&st.suspects>=st.via_output+(st.via_database??0)?
       [[t('Log / MP4 / database restart','Protokol / MP4 / restart databáze'),
         [st.suspects-st.via_output-(st.via_database??0),st.via_output,st.via_database??0].join(' / ')]]:[]),
   [t('Last check','Poslední kontrola'),stamp],
   [t('Reported mode','Režim hlášený agentem'),st.mode==='on'?t('Enabled','Zapnuto'):st.mode==='off'?t('Monitor only','Pouze sledování'):'—'],
   [t('Last recovery attempt','Poslední pokus o obnovu'),when(st.last_attempt)],
   [t('Last verified recovery','Poslední ověřená obnova'),when(st.verified_at)]
  ];
  const evidence=st.suspects||jobList(st.jobs)?
   '<div class="video-evidence"><strong>'+safe(t('Job IDs','Čísla úloh'))+' '+safe(jobList(st.jobs)||'—')+'</strong><span>'+safe(t('Observed for ','Doba sledování ')+observed)+'</span></div>':'';
  const delayed=!guardTime(st.seen)||Date.now()/1000-st.seen>=180||st.seen>Date.now()/1000+60;
  const advice=delayed?t('Check the agent in Advanced SSH & Web Terminal. Any numbers shown are from its last report.',
    'Ověř agenta v Advanced SSH & Web Terminal. Zobrazené počty pocházejí z posledního dostupného hlášení.'):
   st.state==='draining'?t('Leave the queue as it is while running conversions finish.','Nech běžící převody doběhnout. Do fronty teď nemusíš zasahovat.'):
   guardCount(st.active)&&guardCount(st.matched)&&st.active>st.matched+(guardCount(st.routing)?st.routing:0)+(st.suspects||0)?t('Some jobs have no confirmed encoder or completion record. They cannot trigger a restart.','U některých úloh chybí potvrzení běžícího kodéru nebo dokončení. Samy o sobě restart nespustí.'):
   tone==='issue'?t('Review the activity history and the agent before intervening.','Před ručním zásahem zkontroluj historii činnosti a stav agenta.'):
   !cfg.enabled&&st.mode==='off'?t('Automatic recovery is off. You can still inspect the reports.','Automatická obnova je vypnutá. Hlášení si můžeš dál prohlížet.'):'';
  return '<div class="video-readings">'+(advice?'<div class="auto-result '+tone+'">'+safe(advice)+'</div>':'')+stats(counts)+evidence+
   (st.error?'<p class="danger">'+safe(st.error)+'</p>':'')+stats(details)+'</div>';
 };
 return card('video',title,status+' · '+stamp,'film','',sw('guardSwitch','video',cfg.enabled,title),()=>
  '<div class="video-guard"><p>'+safe(notes)+'</p>'+report()+
  '<div class="row">'+field(t('Observation period (5–120 minutes)','Doba sledování (5–120 minut)'),
   '<input class="minutes" type="number" min="5" max="120" step="1" required value="'+minutes+'">')+
  btn('guardSave',t('Save','Uložit'),'primary',idAttr('video'))+btn('guardRefresh',t('Refresh report','Načíst hlášení'),'',idAttr('video'))+'</div>'+
  '<p class="video-source">'+safe(source)+'</p><details><summary>'+safe(t('What automatic recovery does','Jak automatická obnova probíhá'))+'</summary><ol>'+
  steps.map(step=>'<li>'+safe(step)+'</li>').join('')+'</ol></details><details><summary>'+safe(t('Activity history','Historie činnosti'))+'</summary>'+
  '<div class="guard-events">'+history()+'</div></details></div>');
}


// These are links to the editors. The overview never changes policy or runs scripts.
function automationSummary(data){
 const now=Date.now()/1000;
 const labels=names(),watchdogs=guardNames();
 const timestamp=guardTime;
 const count=guardCount;
 const minutes=value=>count(value)&&value>0?value+' min':'';
 const enabled=t('Enabled','Zapnuto'),disabled=t('Disabled','Vypnuto');
 const unavailable=t('Status unavailable','Stav není dostupný');

 function check(id,item){
  if(id==='video')return videoGuardStatus(item);
  const reported=timestamp(item.seen);
  if(reported&&['on','off'].includes(item.mode)&&item.enabled!==(item.mode==='on')&&now-item.seen<180){
   return ['notice',item.enabled?t('Agent still reports disabled','Agent zatím hlásí vypnuto'):t('Agent still reports enabled','Agent zatím hlásí zapnuto')];
  }
  if(!item.enabled)return ['off',t('Automatic actions disabled','Automatické zásahy vypnuty')];
  if(!reported)return ['notice',t('Waiting for the first check','Čekám na první kontrolu')];
  if(now-item.seen>=180)return ['notice',t('Agent heartbeat overdue','Agent dlouho neodpověděl')];
  if(item.seen>now+60)return ['notice',t('Check the system clock','Zkontroluj systémový čas')];
  const state=Object.hasOwn(item,'state')&&typeof item.state==='string'?stateName(item.state):'—';
  if(typeof state!=='string'||state==='—')return ['notice',t('Unknown agent state','Neznámý stav agenta')];
  if(['check-input','check-worker','probe-error','control-unavailable'].includes(item.state))return ['issue',state];
  if(!['normal','recovered'].includes(item.state))return ['notice',state];
  let detail='';
  if(id==='recovery'&&count(item.active)&&count(item.waiting)){
   detail=t('Active ','Aktivní ')+item.active+t(' · Queued ',' · Čekající ')+item.waiting;
  }else if(id==='retry'&&count(item.count)){
   detail=t('Requeued ','Vráceno do fronty ')+item.count;
  }
  return ['good',[state,detail].filter(Boolean).join(' · ')];
 }

 function lastRun(item){
  if(!timestamp(item.at))return ['neutral',t('No runs recorded','Zatím bez záznamu o spuštění')];
  if(item.ok===false)return ['issue',t('Last run failed','Poslední běh selhal')];
  if(item.ok===true)return [item.enabled?'good':'off',t('Last run succeeded','Poslední běh byl úspěšný')];
  return ['neutral',t('Last result unknown','Poslední výsledek není známý')];
 }

 function row(section,id,item,fresh){
  const guard=section==='guards';
  const name=guard?watchdogs[id]:item.name;
  const [tone,status]=fresh?(guard?check(id,item):lastRun(item)):['notice',unavailable];
  const time=guard?item.seen:item.at;
  const schedule=minutes(guard?item.minutes:item.interval);
  const timing=guard?(id==='video'?t('Observation period','Doba sledování'):id==='recovery'?t('Inactivity threshold','Doba bez posunu'):t('Retry delay','Prodleva před opakováním')):t('Interval','Interval');
  const stamp=fresh&&timestamp(time)?'<span>'+safe(guard?t('Last check','Poslední kontrola'):t('Last run','Poslední běh'))+
   ' <time datetime="'+new Date(time*1000).toISOString()+'">'+safe(dt(time))+'</time></span>':'';
  const interval=fresh&&schedule?'<span>'+safe(timing+' '+schedule)+'</span>':'';
  const badge=fresh?'<span class="auto-policy '+(item.enabled?'on':'off')+'">'+safe(item.enabled?enabled:disabled)+'</span>':'';
  return '<button type="button" class="auto-row" data-section="'+section+'" data-target="'+safe(id)+'">'+
   '<span class="auto-summary"><span class="auto-title"><strong dir="auto" title="'+safe(name)+'">'+safe(name)+'</strong>'+badge+'</span>'+
   '<span class="auto-result '+tone+'">'+safe(status)+'</span>'+
   (stamp||interval?'<span class="auto-timing">'+icon('clock')+stamp+interval+'</span>':'')+
   '</span>'+icon('chevron')+'</button>';
 }

 function panel(section){
  const guard=section==='guards';
  const source=data?.[section];
  const fresh=!!source&&typeof source==='object'&&!Array.isArray(source);
  const items=fresh?source:model?.[section]||{};
  const entries=Object.entries(items).filter(([id,item])=>item&&typeof item==='object'&&(!guard||Object.hasOwn(watchdogs,id)));
  const total=entries.length;
  const on=entries.filter(([,item])=>item.enabled===true).length;
  if(!guard&&fresh){
   // Put failed schedules first. Keep equal priorities stable between refreshes.
   const priority=item=>item.enabled?(timestamp(item.at)&&item.ok===false?0:1):2;
   entries.sort((a,b)=>priority(a[1])-priority(b[1]));
  }
  const visible=entries.slice(0,3);
  const counter=fresh&&total?'<span class="auto-count">'+safe(enabled+' '+on+' / '+total)+'</span>':'';
  let rows=visible.map(([id,item])=>row(section,id,item,fresh)).join('');
  if(!total){
   const text=!fresh?unavailable:guard?t('No watchdogs configured','Žádný hlídač není nastavený'):t('No Lua scripts yet.','Zatím tu nejsou žádné Lua skripty.');
   rows='<p class="auto-empty">'+safe(text)+'</p>';
  }
  const link=total>visible.length?t('View all','Zobrazit vše')+' ('+total+')':t('Manage','Spravovat');
  return '<section class="auto-panel" aria-labelledby="auto-'+section+'"><div class="subheading">'+
   '<h3 id="auto-'+section+'">'+icon(section)+safe(labels[section])+'</h3>'+counter+jump(section,link)+'</div>'+
   '<div class="auto-rows">'+rows+'</div></section>';
 }
 return '<div class="auto-panels">'+panel('guards')+panel('scripts')+'</div>';
}
