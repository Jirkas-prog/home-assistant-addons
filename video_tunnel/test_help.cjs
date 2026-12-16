'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

function page(language='en'){
 const ctx=vm.createContext({
  document:{getElementById:()=>({addEventListener(){}})},
  calls:[],post:async data=>ctx.calls.push(data),navigate:key=>ctx.dest=key
 });
 const run=source=>vm.runInContext(source,ctx);
 for(const name of ['app','companion','help'])run(fs.readFileSync(path.join(__dirname,name+'.js'),'utf8'));
 ctx.state={language,encoders:[],peers:{}};
 run('model=state');
 return {ctx,run};
}

for(const locale of ['en','cs']){
 test(locale+' guide works before pairing, escapes names and shows all five steps',()=>{
  const {ctx,run}=page(locale);
  assert.equal(run('guideActive()'),false);
  assert.equal(run('guideReminder()'),'');
  assert.match(run('guidePage()'),/reloadApp/);
  ctx.state.encoders.push({slug:'<test>'});
  ctx.state.peers.demo={name:'<test>'};
  for(let i=0;i<5;i++){
   ctx.state.guideStep=i;
   const html=run('guidePage()');
   assert.equal((html.match(/aria-current="step"/g)||[]).length,1);
   assert.ok(html.includes('data-step="'+i+'" aria-current="step"'));
   assert.doesNotMatch(html,/<test>|undefined/);
   if(i===0||i===2)assert.match(html,/&lt;test&gt;/);
   if(i===1)assert.match(html,/<details class="companion" open>/);
   if(i===3)assert.match(html,/\/config\/video-tunnel\/route\.py/);
   assert.match(run('guideReminder()'),/data-section="guide"/);
  }
  assert.equal(run('section="guide";guideReminder()'),'');
 });
 test(locale+' help cards have valid icons, destinations and dedicated error messages',()=>{
  const {run}=page(locale);
  const ids=new Set();
  for(const [id,glyph,title,summary,steps,target] of run('helpTopics()')){
   assert.ok(!ids.has(id)&&title&&summary&&steps.length>1);
   ids.add(id);
   assert.ok(run('icons['+JSON.stringify(glyph)+']'));
   assert.ok(run('names()['+JSON.stringify(target)+']'));
   run('openCards.add("help-'+id+'")');
  }
  assert.ok(ids.size>=8);
  assert.doesNotMatch(run('helpPage()'),/undefined/);
  for(const err of ['pairCode','sessionExpired','requestTooLarge','requestTimeout']){
   assert.notEqual(run('message("'+err+'")'),run('message("network")'));
  }
 });
}
test('full capacity and an explicit pause produce different connection feedback',()=>{
 for(const locale of ['en','cs']){
  const {run}=page(locale);
  const full=run('message("reachableFull",{jobs:4,limit:4})');
  assert.match(full,/4 \/ 4/);
  assert.notEqual(full,run('message("reachableDrained")'));
  assert.notEqual(run('message("reachableDrained")'),run('message("reachablePaused")'));
 }
});
test('guide navigation saves only a step, never a pairing, route or job',async()=>{
 const {ctx,run}=page();
 await run('changeGuideStep({dataset:{step:"3"}})');
 assert.equal(ctx.dest,'guide');
 assert.equal(ctx.state.guideStep,3);
 await run('changeGuideStep({dataset:{step:"end"}})');
 assert.equal(ctx.dest,'overview');
 assert.equal(ctx.state.guideStep,null);
 assert.deepEqual(JSON.parse(JSON.stringify(ctx.calls)),[{action:'guideStep',step:3},{action:'guideStep',step:null}]);
});
