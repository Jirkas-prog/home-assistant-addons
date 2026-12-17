'use strict';
// node --test video_tunnel/test_automations.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const now=1_800_000_000;
function dashboard(language='en',fallback={}){
 const document={addEventListener(){},querySelector(){return {addEventListener(){}};}};
 const app=vm.createContext({document,fallback,language});
 for(const name of ['app.js','shell.js','automations.js']){
  vm.runInContext(fs.readFileSync(path.join(__dirname,name),'utf8'),app,{filename:name});
 }
 vm.runInContext('model={...fallback,language}; Date.now=()=>'+(now*1000),app);
 return app.automationSummary;
}

function guard(overrides={}){
 return {enabled:true,mode:'on',seen:now-5,state:'normal',active:2,waiting:10,minutes:15,...overrides};
}

test('Policy and last observations are separate, with links to the correct settings',()=>{
 const html=dashboard()({
  guards:{recovery:guard(),retry:guard({count:0,minutes:3})},
  scripts:{daily:{name:'Daily',enabled:true,interval:30,at:now-10,ok:true}},
 });
 assert.match(html,/data-section="guards" data-target="recovery"/);
 assert.match(html,/data-section="guards" data-target="retry"/);
 assert.match(html,/data-section="scripts" data-target="daily"/);
 assert.match(html,/Monitoring · Active 2 · Queued 10/);
 assert.match(html,/Requeued 0/);
 assert.match(html,/Retry delay 3 min/);
 assert.match(html,/Last run succeeded/);
 assert.match(html,/Interval 30 min/);
 assert.match(html,/Last check <time datetime="/);
 assert.doesNotMatch(html,/role="switch"|data-act=|<input|\bRunning\b/);
});

test('Disabled, never checked, overdue, failed and pending agent settings are distinct',()=>{
 const summary=dashboard();
 const show=props=>summary({guards:{recovery:guard(props)},scripts:{}});
 assert.match(show({enabled:false,mode:'off'}),/Automatic actions disabled/);
 assert.match(show({seen:null}),/Waiting for the first check/);
 assert.match(show({seen:now-180}),/Agent heartbeat overdue/);
 assert.doesNotMatch(show({seen:now-180}),/Monitoring|auto-result good/);
 assert.match(show({state:'probe-error'}),/Check failed/);
 assert.match(show({mode:'off'}),/Agent still reports disabled/);
 assert.match(show({enabled:false,mode:'on'}),/Agent still reports enabled/);
 assert.match(show({state:'unknown'}),/Unknown agent state/);
 assert.match(show({seen:now+1000}),/Check the system clock/);
 assert.match(show({}),/No Lua scripts yet/);
});

test('Script failures are visible even below the three-item cutoff, paused scripts come last',()=>{
 const scripts={};
 scripts.stopped={name:'Paused scheduler',interval:5,enabled:false,ok:false,at:now};
 for(let i=0;i<5;i++)scripts['task'+i]={name:'Task '+i,enabled:true,interval:5};
 scripts.failed={name:'Failed',enabled:true,interval:5,at:now-30,ok:false};
 const html=dashboard()({guards:{},scripts});
 assert.equal((html.match(/class="auto-row"/g)||[]).length,3);
 assert.match(html,/View all \(7\)/);
 assert.match(html,/Enabled 6 \/ 7/);
 assert.match(html,/Last run failed/);
 assert.match(html,/No runs recorded/);
 assert.doesNotMatch(html,/Paused scheduler/);
 assert.ok(html.indexOf('data-target="failed"')<html.indexOf('data-target="task0"'));
});

test('No telemetry does not turn cached settings or a previous result into a health claim',()=>{
 const configured={guards:{recovery:guard()},scripts:{sync:{enabled:true,name:'Synchronize',at:now-1,ok:true}}};
 const render=dashboard('en',configured);
 for(const sample of [null,undefined,{}, {guards:null,scripts:null}]){
  const html=render(sample);
  assert.match(html,/Synchronize/);
  assert.match(html,/Status unavailable/);
  assert.doesNotMatch(html,/Last run succeeded|Monitoring|auto-result good|auto-policy|No Lua scripts yet/);
 }
 assert.match(render({guards:{},scripts:{}}),/No Lua scripts yet/);
 assert.doesNotMatch(render({guards:{},scripts:{}}),/Synchronize/);
});

test('Czech labels, safe identifiers, escaped names and invalid dates',()=>{
 const scripts={'x" autofocus onfocus="bad':{name:'<img src=x onerror=bad> & "Watch"',interval:1,at:Infinity,enabled:false}};
 const html=dashboard('cs')({guards:{retry:guard({state:'probe-error'})},scripts});
 assert.match(html,/Vlastní skripty/);
 assert.match(html,/Kontrola selhala/);
 assert.match(html,/Vypnuto/);
 assert.match(html,/Zatím bez záznamu/);
 assert.match(html,/&lt;img src=x onerror=bad&gt; &amp; &quot;Watch&quot;/);
 assert.doesNotMatch(html,/<img|data-target="x" autofocus|Invalid Date|undefined|NaN/);
});

test('Video guard compares encoder matches without presenting a stale mismatch as current',()=>{
 const summary=dashboard();
 const show=props=>summary({guards:{video:guard({active:7,matched:5,unknown:0,routing:0,suspects:2,state:'observing',...props})},scripts:{}});
 const html=show({});
 assert.match(html,/data-section="guards" data-target="video"/);
 assert.match(html,/Immich active 7 · With encoder 5 · With router 0 · Without encoder or router 2 · Under observation 2/);
 assert.match(show({routing:2,suspects:0}),/With encoder 5 · With router 2/);
 assert.match(html,/Observation period 15 min/);
 assert.doesNotMatch(html,/auto-result good|Retry delay|data-act=/);
 assert.match(show({state:'draining'}),/New video jobs on hold/);
 assert.match(show({state:'paused'}),/Video queue paused/);
 assert.doesNotMatch(show({seen:now-180}),/Immich active 7|auto-result good/);
 assert.match(show({state:'normal',matched:7,suspects:0}),/auto-result good/);
 assert.match(show({mode:'off',enabled:true}),/Agent still reports disabled/);
 assert.match(show({state:'probe-error'}),/auto-result issue/);
 assert.match(show({state:'__proto__'}),/Unknown agent state/);
});

function guardPage(language,item,enabled=true,minutes=19,retryStalled=false){
 const context=vm.createContext({language,item,enabled,minutes,retryStalled});
 for(const name of ['app.js','automations.js']){
  vm.runInContext(fs.readFileSync(path.join(__dirname,name),'utf8'),context,{filename:name});
 }
 return vm.runInContext('Date.now=()=>'+(now*1000)+';model={language,guards:{video:{enabled,minutes,retryStalled}},watchdogs:{video:item}};openCards.add("video");guards()',context);
}

test('Midstream recovery shows the safety threshold and restart behavior',()=>{
 for(const locale of ['en','cs']){
  const off=guardPage(locale,guard());
  assert.match(off,/aria-checked="false"[^>]+data-act="guardRetry"/);
  const on=guardPage(locale,guard(),true,1,true);
  assert.match(on,/aria-checked="true"[^>]+data-act="guardRetry"/);
  assert.match(on,locale==='en'?/at least 5 minutes/:/nejméně 5 minut/);
  assert.match(on,locale==='en'?/from the beginning/:/od začátku/);
  assert.doesNotMatch(on,/before the first frame|před prvním snímkem/i);
 }
});

test('Video observation supports whole minutes from 1 to 120 and defaults to 15 for invalid settings',()=>{
 for(const locale of ['en','cs']){
  for(const value of [1,2,4,5,120,0,1.5,121,null]){
   const html=guardPage(locale,guard(),true,value);
   const expected=[1,2,4,5,120].includes(value)?value:15;
   assert.ok(html.includes('min="1" max="120" step="1" required value="'+expected+'"'));
   assert.match(html,locale==='en'?/Observation period \(1–120 minutes\)/:/Doba sledování \(1–120 minut\)/);
   assert.match(html,locale==='en'?/first check shows.+throughout the observation period/:/první kontrola ukáže.+po celou nastavenou dobu sledování/);
  }
 }
});

test('Router activity is distinct from an unidentified job and a stalled encode',()=>{
 const report=guard({active:7,matched:4,routing:3,unknown:0,suspects:0,state:'normal'});
 assert.doesNotMatch(guardPage('en',report),/no confirmed encoder/);
 assert.match(guardPage('en',{...report,routing:2}),/no confirmed encoder/);
 assert.match(guardPage('cs',report),/U směrovače<\/dt><dd>3/);
 assert.match(guardPage('en',{...report,routing:null}),/With the router<\/dt><dd>—/);
});

test('First sample exposes only known unmatched slots and does not diagnose a stall',()=>{
 const first=guard({active:7,matched:3,routing:1,unknown:1,suspects:0,state:'normal'});
 const overview=dashboard()({guards:{video:first},scripts:{}});
 assert.match(overview,/Without encoder or router 2 · Unidentified 1/);
 assert.doesNotMatch(overview,/auto-result good/);
 const html=guardPage('cs',first);
 assert.match(html,/Bez kodéru a směrovače jsou obsazená 2 místa/);
 assert.match(html,/Hlídač ověřuje, zda se úlohy zasekly/);
 assert.doesNotMatch(html,/drží zaseknut/);
 for(const invalid of [{seen:now-180},{seen:now+61},{seen:null},{unknown:undefined},{routing:null},{unknown:-1},{active:3},{matched:0.5}]){
  const check=guardPage('en',{...first,...invalid});
  assert.doesNotMatch(check,/Without encoder or router|no confirmed encoder|held by stalled|NaN/);
 }
});

test('Drain explains the live wait in both languages and keeps incomplete evidence distinct',()=>{
 const report=guard({state:'draining',active:7,matched:4,routing:0,unknown:0,suspects:3});
 const html=guardPage('cs',report);
 assert.match(html,/3 místa drží zaseknuté úlohy\. Čekám na dokončení 4 běžících převodů/);
 assert.match(html,/Restart pracovníků by je přerušil\. Po obnově se příjem videí zapne automaticky/);
 assert.match(guardPage('en',report),/3 slots are held by stalled jobs\. Waiting for 4 active conversions to finish/);
 const one={...report,active:3,matched:1,routing:1,suspects:1};
 assert.match(guardPage('cs',one),/1 místo drží zaseknutá úloha\. Čekám na dokončení 1 běžícího převodu/);
 assert.match(guardPage('en',one),/Waiting for 1 active conversion to finish.+Waiting for the router/);
 assert.match(guardPage('cs',{...report,active:5,matched:0,suspects:5}),/5 míst drží zaseknuté úlohy\. Ověřuji, zda je bezpečné/);
 for(const change of [{unknown:1},{routing:null},{suspects:2},{suspects:null},{active:2},{mode:'off'},{seen:now-181}]){
  assert.doesNotMatch(guardPage('en',{...report,...change}),/held by stalled jobs|A stalled job holds/);
 }
 for(const change of [{seen:now-180},{seen:now+61},{mode:'off'}]){
  assert.doesNotMatch(guardPage('cs',{...report,...change}),/Čekám na dokončení 4|Po obnově se příjem/);
 }
});

test('database restart evidence is distinct from completed video outputs',()=>{
 const item=guard({active:7,matched:4,suspects:3,via_output:0,via_database:2,state:'awaiting-evidence'});
 assert.match(guardPage('en',item),/Log \/ MP4 \/ database restart.+?1 \/ 0 \/ 2/);
 assert.match(guardPage('cs',item),/Protokol \/ MP4 \/ restart databáze.+?1 \/ 0 \/ 2/);
 assert.match(guardPage('cs',item),/fronta zatím běží/);
 assert.match(guardPage('cs',item),/ověřil čitelnost originálu/);
 assert.doesNotMatch(guardPage('cs',item),/ověřil neměnný soubor/);
 const files={...item,via_database:0,via_output:2};
 assert.match(guardPage('en',files),/stable MP4 with a video track/);
 assert.doesNotMatch(guardPage('en',files),/report found a database restart/);
 assert.doesNotMatch(guardPage('en',{...files,via_output:4}),/stable MP4 with a video track/);
 assert.match(guardPage('en',{...item,via_database:undefined}),/3 \/ 0 \/ 0/);
});

for(const locale of ['en','cs'])test(locale+' video guard shows actions, evidence and bounded manual observation without exposing raw report markup',()=>{
 const html=guardPage(locale,guard({active:7,matched:5,suspects:2,jobs:'343, 921',observed_seconds:681,events:[
  {at:now-12,state:'recovering',jobs:'<bad>',error:'<img src=x>'},{at:now-5,state:'observing',jobs:'343,921'}
 ],error:'<script>bad</script>',last_attempt:(now-900)*1000,verified_at:(now-300)*1000}));
 assert.match(html,/role="switch" class="toggle" aria-checked="true"[^>]+data-act="guardSwitch" data-id="video"/);
 assert.match(html,/data-act="guardSave" data-id="video"/);
 assert.match(html,/data-act="guardRefresh" data-id="video"/);
 assert.match(html,/min="1" max="120" step="1" required value="19"/);
 assert.match(html,/#343, #921/);
 assert.match(html,/11 min 21 s/);
 assert.match(html,locale==='en'?/With an encoder/:/S běžícím kodérem/);
 assert.match(html,locale==='en'?/running conversions finish/:/doběhnout rozpracované převody/);
 assert.doesNotMatch(html,/<script>|<img|<bad>|undefined|Invalid Date|NaN/);
 assert.match(html,/&lt;img src=x&gt;/);
 const missed=guardPage(locale,{seen:Infinity,events:false,matched:'undefined',active:-1,waiting:NaN},false);
 assert.match(missed,/aria-checked="false"/);
 assert.doesNotMatch(missed,/Invalid Date|NaN|undefined|auto-result good/);
});
