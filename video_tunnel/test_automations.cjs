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
