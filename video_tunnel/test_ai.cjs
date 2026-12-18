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
