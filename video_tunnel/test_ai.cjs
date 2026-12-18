'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

function example(language='en'){
 const peers={
  a:{name:'<test>',ready:true,state:'ready',limit:3,active:1,tasks:['clip','ocr'],byTask:{clip:1}},
  b:{name:'Other',ready:false,state:'offline',tasks:[]},
 };
 const task=()=>({enabled:true,parallel:['a'],backup:['b'],limits:{a:2,b:1},series:[2,4,0,1],active:1,perMinute:2,completed:3,failed:1});
 const data={enabled:true,installed:true,linked:true,writable:true,peers,tasks:{clip:task(),face:task(),ocr:task()}};
 const app=vm.createContext({document:{querySelector:()=>({addEventListener(){}})},data,language});
 const run=source=>vm.runInContext(source,app);
 for(const name of ['app','ai'])run(fs.readFileSync(path.join(__dirname,name+'.js'),'utf8'));
 run(`model={language,encoders:[{slug:'example',installed:true}]};aiNavigate();aiState.value=data`);
 return {data,run};
}

test('Device rows keep their buttons and update live counts after closing the editor',()=>{
 const {run,data}=example();
 const row={dataset:{peer:'a'},innerHTML:''};
 data.row=row;
 run('aiUpdateDevices({querySelectorAll:()=>[data.row]},data)');
 assert.match(row.innerHTML,/1 \/ 3/);
 Object.assign(data.peers.a,{limit:6,active:2,byTask:{face:1,clip:1},tasks:['clip','face','ocr']});
 run('aiUpdateDevices({querySelectorAll:()=>[data.row]},data)');
 assert.match(row.innerHTML,/2 \/ 6/);
 assert.doesNotMatch(row.innerHTML,/<button/);
});

for(const locale of ['en','cs']){
 test(`${locale} UI offers exactly three independently switchable AI tasks and escapes device labels`,()=>{
  const {run,data}=example(locale);
  const html=run('aiPage()');
  assert.equal((html.match(/data-ai="toggle"/g)||[]).length,3);
  assert.equal((html.match(/class="ai-trend"/g)||[]).length,3);
  assert.match(html,/&lt;test&gt;/);
  assert.doesNotMatch(html,/<test>|undefined|NaN|Infinity|@local/);
  assert.match(html,locale==='en'?/Smart search/:/Chytré vyhledávání/);
  assert.match(html,locale==='en'?/Face detection/:/Detekce obličejů/);
  assert.match(html,/OCR/);
  data.tasks.ocr.series=[null,0];
  data.tasks.ocr.perMinute=null;
  data.tasks.ocr.enabled=false;
  const empty=run(`aiCard('ocr',data)`);
  assert.match(empty,/ai-sampling/);
  assert.match(empty,/aria-checked="false"/);
  assert.doesNotMatch(empty,/ai-trend|NaN|undefined/);
 });
 test(`${locale} disabled routes, missing permissions and changed URLs stay distinct`,()=>{
  const {data,run}=example(locale);
  assert.match(run('aiConnection(data)'),/data-ai="restore"/);
  data.installed=false;
  assert.match(run('aiConnection(data)'),/data-ai="restore" disabled/);
  data.enabled=false;
  assert.match(run('aiConnection(data)'),/data-ai="connect"/);
  for(const field of ['linked','writable']){
   data[field]=false;
   const body=run('aiConnection(data)');
   assert.doesNotMatch(body,/data-ai="connect"/);
   assert.match(body,/data-section="routing"/);
   data[field]=true;
  }
  run('aiState.stale=true');
  assert.match(run('aiConnection(data)'),/data-ai="connect" disabled/);
  for(const code of ['aiUnlinked','aiConflict','aiReadOnly','aiInvalid','aiNoWorker','aiFailed']){
   assert.notEqual(run(`aiMessage('${code}')`),run('message("network")'));
  }
 });
}
test('Draft changes cannot mutate readings or post model metadata, local routes or queue limits',()=>{
 const {data,run}=example();
 data.tasks.face.limits.unknown=6;
 data.tasks.ocr.malformed='unrelated';
 const original=JSON.stringify(data);
 run(`aiState.key='clip';aiEdit();aiMove(aiState.draft.clip,'b','parallel','a');aiMove(aiState.draft.clip,'a','off')`);
 const plan=JSON.parse(run('JSON.stringify(aiState.draft)'));
 assert.equal(JSON.stringify(data),original);
 assert.deepEqual(Object.keys(plan),['clip','face','ocr']);
 assert.deepEqual(plan.clip,{enabled:true,parallel:['b'],backup:[],limits:{b:1}});
 assert.deepEqual(plan.face,{enabled:true,parallel:['a'],backup:['b'],limits:{a:2,b:1}});
 assert.deepEqual(plan.ocr,plan.face);
 run(`aiMove(aiState.draft.clip,'a','backup');aiMove(aiState.draft.clip,'b','backup','a')`);
 assert.equal(run("aiState.draft.clip.backup.join()"),'b,a');
});
test('Operators can plan an offline device but cannot enable a task explicitly blocked by its client',()=>{
 const {run}=example();
 const body=run(`aiDetail(data,'face')`);
 const role=id=>body.match(new RegExp('<select data-ai-mode data-peer="'+id+'"[^>]*>(.*?)</select>'))[1];
 assert.match(role('a'),/value="parallel" selected disabled/);
 assert.doesNotMatch(role('b'),/disabled/);
 assert.match(body,/Original Immich ML service/);
 assert.doesNotMatch(body,/data-peer="@local"|<test>/);
});

for(const locale of ['en','cs']){
 test(`${locale} device usage reports the effective total and every reason for a lower limit`,()=>{
  const {run,data}=example(locale),p=data.peers.a;
  Object.assign(p,{configuredLimit:6,taskLimit:4,effectiveLimit:3,byTask:{clip:2,ocr:1}});
  const body=run('aiDevices(data)');
  assert.match(body,/<b>3 \/ 3<\/b>/);
  assert.match(body,locale==='en'?/Busy/:/Vytíženo/);
  assert.match(body,locale==='en'?/Task limits total 6/:/Součet limitů úloh 6/);
  assert.match(body,locale==='en'?/Shared PC limit 3/:/Společný limit PC 3/);
  assert.match(body,locale==='en'?/Disabled on PC · Face detection/:/Na PC vypnuto · Detekce obličejů/);
  assert.match(body,/<b>0 \/ 0<\/b>/);
  assert.match(body,locale==='en'?/Task limits total 3 · Offline/:/Součet limitů úloh 3 · Nedostupné/);
 });
 test(`${locale} enabled assignments bound capacity even when the shared PC limit is higher`,()=>{
  const {run,data}=example(locale);
  const p=data.peers.a;
  Object.assign(p,{limit:8,active:1,state:'busy',tasks:['clip','face','ocr']});
  data.tasks.ocr.enabled=false;
  data.tasks.face.parallel=[];
  const body=run('aiDevices(data)');
  assert.match(body,/<b>1 \/ 2<\/b>/);
  assert.match(body,locale==='en'?/Ready/:/Připraveno/);
  assert.doesNotMatch(body,/1 \/ 8|Na PC vypnuto|Disabled on PC/);
  data.tasks.clip.enabled=false;
  p.active=0;p.byTask={};
  assert.match(run('aiDevices(data)'),locale==='en'?/Unassigned/:/Nezapojeno/);
 });
}

function quickEditor(locale){
 const state=example(locale);
 state.run(`
  const fields=new Map();
  function fieldFor(selector){
   if(!fields.has(selector))fields.set(selector,{
    querySelector:fieldFor,focus(){},showModal(){this.open=true;},close(){this.open=false;},
    setAttribute(){},removeAttribute(){}
   });
   return fields.get(selector);
  }
  document.querySelector=fieldFor;
  document.querySelectorAll=()=>[];
  aiPaint=()=>{};
  const writes=[];
  const copy=v=>JSON.parse(JSON.stringify(v));
  let remote=copy(data);
  aiGet=async()=>copy(remote);
  post=async payload=>{
   writes.push(copy(payload));
   for(const name of aiKeys)Object.assign(remote.tasks[name],payload.tasks[name]);
   return {message:'aiSaved'};
  };
  showOnline=toast=()=>{};
  const press=(ai,key)=>aiClick({dataset:{ai,key,peer:'a'}});
 `);
 return state;
}
for(const locale of ['en','cs']){
 test(`${locale} quick settings save all three rules once, preserving other priorities and global switches`,async()=>{
  const {run}=quickEditor(locale);
  run(`
   data.tasks.face.enabled=false;
   data.tasks.clip.parallel=['b','a'];data.tasks.clip.backup=[];
   data.tasks.ocr.parallel=['b'];data.tasks.ocr.backup=[];delete data.tasks.ocr.limits.a;
   Object.assign(data.peers.a,{configuredLimit:9,effectiveLimit:3,taskLimit:9});
   remote=copy(data);
   aiQuickOpen('a');
  `);
  const summary=()=>run("fieldFor('.ai-quick-summary').innerHTML");
  const rows=run("fieldFor('.ai-quick-rows').innerHTML");
  assert.match(rows,locale==='en'?/Off for all devices/:/Globálně vypnuto/);
  assert.match(rows,locale==='en'?/Add in parallel/:/Zapojit paralelně/);
  assert.match(run("fieldFor('#ai-quick').innerHTML"),/data-section="device" data-target="peer-a"/);
  assert.match(summary(),/<b>2<\/b>/);
  await run("press('quickMore','face')");
  await run("press('quickAdd','ocr')");
  await run("press('quickMore','ocr')");
  assert.match(summary(),/<b>4<\/b>/);
  assert.match(summary(),/<b>3<\/b>/);
  await run("press('save')");
  const [body]=JSON.parse(run("JSON.stringify(writes)"));
  assert.equal(run("writes.length"),1);
  assert.equal(body.action,'ai-plan');
  assert.equal(body.slug,'example');
  assert.deepEqual(body.tasks.clip,{enabled:true,parallel:['b','a'],backup:[],limits:{a:2,b:1}});
  assert.deepEqual(body.tasks.face,{enabled:false,parallel:['a'],backup:['b'],limits:{a:3,b:1}});
  assert.deepEqual(body.tasks.ocr,{enabled:true,parallel:['b','a'],backup:[],limits:{b:1,a:2}});
  assert.equal(run("fieldFor('#ai-quick').open"),false);
 });
}
test('Quick editor retains drafts during a conflict, blocks the write and allows cancellation',async()=>{
 const {run}=quickEditor('en');
 await run("press('quick')");
 await run("press('quickOff','clip')");
 run("remote.tasks.ocr.limits.b=2");
 await run("press('save')");
 assert.equal(run("writes.length"),0);
 assert.equal(run("aiState.draft.clip.parallel.length"),0);
 assert.equal(run("fieldFor('[data-ai=save]').disabled"),true);
 assert.match(run("fieldFor('[role=alert]').textContent"),/Cancel and reopen/);
 await run("press('discard')");
 assert.equal(run("aiState.draft"),null);
 assert.equal(run("aiState.value.tasks.ocr.limits.b"),2);
});
test('Quick editor enforces each task limit and cancels without changing the saved plan',async()=>{
 const {run,data}=quickEditor('en');
 const saved=JSON.stringify(data);
 await run("press('quick')");
 for(let i=0;i<10;i++)await run("press('quickMore','clip')");
 assert.equal(run("aiState.draft.clip.limits.a"),8);
 for(let i=0;i<10;i++)await run("press('quickLess','clip')");
 assert.equal(run("aiState.draft.clip.limits.a"),1);
 await run("press('discard')");
 assert.equal(run("writes.length"),0);
 assert.equal(JSON.stringify(data),saved);
});
