'use strict';
const $ = s => document.querySelector(s);
const safe = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let model, section='overview', editor=null, openCards=new Set(), pending=false, timer;
const lang=()=>model?.language || 'en';
const t=(en,cs)=>lang()==='cs'?cs:en;
const icons={offload:'M4 5h16v11H4z M8 20h8 M12 16v4',guards:'M12 3l8 3v6c0 5-5 8-8 9-3-1-8-4-8-9V6z M8 12l3 3 5-6',scripts:'M8 7l-5 5 5 5 M16 7l5 5-5 5 M14 4l-4 16',settings:'M4 6h7m4 0h5 M4 12h2m4 0h10 M4 18h10m4 0h2 M11 3v6 M7 9v6 M15 15v6',retry:'M4 10a8 8 0 1 1 1 8 M4 4v6h6',video:'M3 5h13v14H3z M16 10l5-3v10l-5-3',status:'M3 12h5l2-6 4 12 2-6h5'};
icons.pairing='M9 15l6-6 M8 17l-2 2a3.5 3.5 0 0 1-5-5l4-4a3.5 3.5 0 0 1 5 0 M14 14a3.5 3.5 0 0 0 5 0l3-3a3.5 3.5 0 0 0-5-5l-2 2';
Object.assign(icons,{
 overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 chevron:'M6 9l6 6 6-6',
 language:'M2 5h12 M8 2v3 M12 5Q10 13 3 16 M5 9q2 4 6 6 M12 21l5-12 5 12 M14 17h6',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v5l3 2',
 search:'M16 10a6 6 0 1 1-12 0 6 6 0 1 1 12 0 M15 15l6 6',
 link:'M8.5 14.5l7-7 M9 15.5l-1.6 1.6a3.1 3.1 0 0 1-4.4-4.4l3.3-3.3a3.1 3.1 0 0 1 4.4 0 M13.3 14.6a3.1 3.1 0 0 0 4.4 0l3.3-3.3a3.1 3.1 0 0 0-4.4-4.4L15 8.5',
 chip:'M5 5h14v14H5z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3 M10 9l5 3-5 3z',
 film:'M3 5h18v14H3z M7 5v14m10-14v14 M3 9h4m-4 6h4m10-6h4m-4 6h4',
 upload:'M12 16V4m-5 5 5-5 5 5 M4 17v3h16v-3',
 download:'M12 3v12m-5-5 5 5 5-5 M4 17v3h16v-3'
});
const icon=k=>'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+icons[k]+'"/></svg>';
Object.assign(icons,{routing:icons.film,history:icons.clock,device:icons.chip});
icons.help='M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M9 9a3 3 0 1 1 5 2.25c-1.2.9-2 1.15-2 2.75 M12 17v.15';
icons.guide='M5 4h14v16H5z M8 8l1 1 2-2 M13 8h3 M8 13l1 1 2-2 M13 13h3 M8 17h8';
icons.ai='M10 3 8 9l-6 2 6 2 2 7 2-7 6-2-6-2z M18 2v5m-2.5-2.5h5M19 15v6m-3-3h6';
const mainPages=['overview','offload','guards','scripts','settings','help'];
const offloadPages=['offload','ai','pairing','routing','history'];
let deviceTarget='';
const names=()=>({
 overview:t('Overview','Přehled'),offload:'Offloading',guards:t('Watchdog','Hlídač'),
 scripts:t('Custom scripts','Vlastní skripty'),settings:t('Add-on settings','Nastavení doplňku'),
 pairing:t('Devices and pairing','Zařízení a párování'),routing:t('Encoding rules','Pravidla kódování'),
 ai:t('AI tasks','AI úlohy'),history:t('History','Historie'),device:t('Device','Zařízení'),
 help:t('Help','Nápověda'),guide:t('Setup guide','Průvodce nastavením')
});
const btn=(a,label,cls='',attrs='')=>'<button type="button" class="'+cls+'" data-act="'+a+'" '+attrs+'>'+safe(label)+'</button>';
const idAttr=id=>'data-id="'+safe(id)+'"';
function jump(section,label,target='',cls=''){
 return '<button type="button" class="'+cls+'" data-section="'+section+'" data-target="'+safe(target)+'">'+safe(label)+'</button>';
}
const dt=sec=>sec?new Intl.DateTimeFormat(lang(),{dateStyle:'short',timeStyle:'medium'}).format(new Date(sec*1000)):'—';
const stats=rows=>'<dl class="stats">'+rows.map(([k,v])=>'<div><dt>'+safe(k)+'</dt><dd>'+safe(v)+'</dd></div>').join('')+'</dl>';
const head=(title,desc,action='')=>'<div class="heading"><div><h2>'+safe(title)+'</h2><p>'+safe(desc)+'</p></div>'+action+'</div>';
function toast(text){$('#toast').textContent=text; clearTimeout(timer); timer=setTimeout(()=>$('#toast').textContent='',7000);}
function message(key,result={}){
 if(key==='reachableFull'){
  const count=result.jobs+' / '+result.limit;
  return t('Connection and key verified. All slots are in use ('+count+'). Wait for a video to finish.',
   'Spojení i klíč jsou ověřené. Všechna místa jsou obsazená ('+count+'). Počkej na dokončení videa.');
 }
 const details={
  reachableDrained:t('Connection and key verified. New jobs are paused in Expander.','Spojení i klíč jsou ověřené. Příjem nových úloh je pozastavený v Expanderu.'),
  pairCode:t('Invalid code. Copy the complete pairing code from the computer again.','Neplatný údaj. Zkopíruj z počítače znovu celý párovací kód.'),
  sessionExpired:t('Your session expired. Reopen Immich Expander in Home Assistant and try again.','Relace vypršela. Otevři znovu Immich Expander v Home Assistantu a opakuj akci.'),
  requestTooLarge:t('The request is too large. Shorten the input or check the selected file.','Požadavek je příliš velký. Zkrať vstup nebo ověř vybraný soubor.'),
  requestTimeout:t('The request timed out. Check the connection and try again.','Vypršel čas pro odeslání. Zkontroluj spojení a zkus to znovu.')
 };
 if(Object.hasOwn(details,key))return details[key];
 const all={reachablePaused:t('Connected and authenticated. Check the client’s pause, idle and capacity settings.','Spojení i klíč jsou ověřené. Kodér nyní nepřijímá úlohy. Na PC ověř pozastavení, nečinnost a limit videí.'),saved:t('Saved','Uloženo'),invalid:t('Check the values and try again.','Zkontroluj zadané hodnoty.'),params:t('Parameters must be a JSON object with scalar values.','Parametry musí být objekt JSON s jednoduchými hodnotami.'),busy:t('Another script is running. Try again shortly.','Právě běží jiný skript. Zkus to za chvíli.'),actionFailed:t('Action failed. Check the installation, pairing code and prerequisites.','Akce selhala. Zkontroluj instalaci, párovací údaj a podmínky akce.'),offline:t('Computer unavailable. Check the client, network and firewall.','Počítač je nedostupný. Zkontroluj klienta, síť a firewall.'),reachable:t('Computer answered and the pairing key was verified.','Počítač odpověděl a párovací klíč byl ověřen.'),probeFail:t('Encoder authentication failed. Check pairing on the computer.','Ověření kodéru selhalo. Zkontroluj párování na počítači.'),setupDone:t('Tunnel prepared. Follow the Immich configuration step below.','Tunel připraven. Dále postupuj podle kroku pro nastavení Immichu.'),localDone:t('Local encoding selected.','Vybráno místní kódování.'),disableDone:t('Offloading paused.','Offloading pozastaven.'),resumeDone:t('Offloading enabled.','Offloading zapnut.'),removeDone:t('Tunnel files removed.','Soubory tunelu odebrány.'),network:t('Could not reach Immich Expander. Reload to reconnect.','Immich Expander neodpovídá. Obnov stránku.')};return Object.hasOwn(all,key)?all[key]:all.network;
}
const guardNames=()=>({
 recovery:t('Thumbnail recovery','Obnova miniatur'),
 video:t('Stuck video conversions','Zaseknuté převody videí'),
 retry:t('Retry failed jobs','Opakování neúspěšných úloh')
});
function stateName(code){return ({normal:t('Monitoring','Sledování'),observing:t('Observing the same jobs','Sleduji stejné úlohy'),'video-busy':t('Waiting for videos','Čekám na dokončení videí'),'backup-running':t('Backup in progress','Probíhá záloha'),'check-input':t('Check original files','Zkontroluj originály'),changed:t('Queue changed','Změna ve frontě'),'queue-progress-or-history-gap':t('Queue progressed or history incomplete','Posun fronty nebo chybějící historie'),verifying:t('Verifying recovery','Ověřuji obnovu'),recovered:t('Recovery verified','Obnova ověřena'),'check-worker':t('Worker needs attention','Zkontroluj pracovníky'),'probe-error':t('Check failed','Kontrola selhala'),'monitor-only':t('Actions disabled','Zásahy vypnuty'),'control-unavailable':t('Controller unavailable','Ovládání nedostupné')})[code]||'—';}
function card(id,title,summary,glyph,tint,toggle,body,overview=''){
 const open=openCards.has(id);
 return '<article class="card"><div class="cardhead"><button type="button" class="open" data-act="expand" '+idAttr(id)+' aria-expanded="'+open+'"><span class="glyph '+tint+'">'+icon(glyph)+'</span><span><strong>'+safe(title)+'</strong><small>'+safe(summary)+'</small></span><span class="chev" aria-hidden="true">'+icon('chevron')+'</span></button>'+toggle+'</div>'+overview+(open?'<div class="detail">'+body()+'</div>':'')+'</article>';
}
function sw(action,id,on,label){return '<button type="button" role="switch" class="toggle" aria-checked="'+!!on+'" aria-label="'+safe(label)+'" data-act="'+action+'" '+idAttr(id)+'></button>';}
const field=(label,control)=>'<label class="field">'+safe(label)+control+'</label>';
// Pairing and ordered video routes are rendered by pairing.js.
function guards(){
 let out=head(names().guards,t('Control automatic recovery and inspect the checks behind each action.','Nastav automatickou obnovu a prohlédni si kontroly, podle kterých hlídač zasahuje.'));
 for(const [id,title] of Object.entries(guardNames())){
 const cfg=model.guards?.[id], st=model.watchdogs?.[id]||{};
 if(!cfg)continue;
 if(id==='video'){out+=videoGuardCard(title,cfg,st);continue;}
 const fresh=Date.now()/1000-(st.seen||0)<180;
 const health=!st.seen?t('Waiting for the watchdog agent','Čeká na spojení s agentem'):!fresh?t('Agent heartbeat overdue','Agent dlouho neodpověděl'):stateName(st.state);
 out+=card(id,title,health+' · '+(st.seen?dt(st.seen):t('No reports yet','Zatím bez hlášení')),id==='retry'?'retry':'guards',id==='retry'?'gold':'mint',sw('guardSwitch',id,cfg.enabled,title),()=>{
 const recovery=id==='recovery';
 const explanation=recovery?t('After PostgreSQL restarts, the agent watches the same locked thumbnail jobs across every busy slot. Before restarting the Immich background workers once, it verifies the queue history and readable originals. A backup, active or queued video conversion, or a paused queue defers recovery. It then verifies a new worker and a completed thumbnail.','Po restartu PostgreSQL agent sleduje, zda stejné úlohy drží zámky všech obsazených slotů miniatur. Před jediným restartem pracovníků Immichu ověří historii fronty a čitelnost originálů. Při záloze, aktivním či čekajícím převodu videa nebo pozastavené frontě obnovu odloží. Nakonec ověří nový proces a dokončenou miniaturu.'):t('Every minute the agent checks failed jobs. After the cooldown it requeues an eligible job once and records the attempt on the job itself. Jobs with their own retries and forced bulk resets are skipped. Paused queues stay paused.','Agent každou minutu kontroluje neúspěšné úlohy. Po prodlevě vrátí vhodnou úlohu jednou do fronty a pokus zapíše přímo k ní. Vynechá úlohy s vlastním opakováním a vynucené hromadné resety. Pozastavené fronty zůstanou pozastavené.');
 const metrics=[[t('Last check','Poslední kontrola'),dt(st.seen)],[t('Reported mode','Režim hlášený agentem'),st.mode==='on'?t('Enabled','Zapnuto'):st.mode==='off'?t('Disabled','Vypnuto'):'—'],...(recovery?[[t('Active / queued','Aktivní / čekající'),st.active==null?'—':st.active+' / '+st.waiting],[t('Last recovery attempt','Poslední pokus o obnovu'),dt(st.last_attempt/1000)]]:[[t('Last requeued','Naposledy vráceno do fronty'),st.count??'—']])];
 return '<p>'+safe(explanation)+'</p>'+stats(metrics)+'<div class="row">'+field(recovery?t('Time without progress (minutes)','Doba bez posunu (minuty)'):t('Retry cooldown (minutes)','Prodleva před opakováním (minuty)'),'<input type="number" class="minutes" min="'+(recovery?5:1)+'" max="120" value="'+cfg.minutes+'">')+btn('guardSave',t('Save','Uložit'),'',idAttr(id))+'</div><details><summary>'+safe(t('Activity history','Historie činnosti'))+'</summary><div class="guard-events">'+((st.events||[]).slice().reverse().map(e=>'<div class="event"><time>'+safe(dt(e.at))+'</time><span>'+safe(stateName(e.state)+(e.count?' · '+e.count:'')+(e.error?' · '+e.error:''))+'</span></div>').join('')||'<p>'+safe(t('No events recorded.','Zatím bez událostí.'))+'</p>')+'</div></details><details><summary>'+safe(t('Where this runs','Kde hlídač běží'))+'</summary><p>'+safe(t('Immich Expander stores the policy and history. The agent in Advanced SSH & Web Terminal reads this policy each minute and performs the checks on the host. A missing heartbeat is shown above.','Immich Expander ukládá nastavení a historii. Agent v Advanced SSH & Web Terminal čte nastavení každou minutu a provádí kontroly. Výpadek spojení poznáš podle poslední kontroly.'))+'</p></details>';
 });
 }return out;
}
