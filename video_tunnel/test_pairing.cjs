'use strict';
// node --test video_tunnel/test_pairing.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

function browser(){
 const timers=new Set();
 const context=vm.createContext({
  document:{addEventListener(){},querySelectorAll:()=>[]},
  clearInterval:id=>timers.delete(id),
  setInterval:(_,ms)=>{timers.add(ms);return ms;},
  timers, lang:()=> 'en', t:en=>en, safe:String, idAttr:String, btn:action=>action,
  model:{peers:{}}, section:'pairing', showOnline(){}
 });
 vm.runInContext(fs.readFileSync(path.join(__dirname,'pairing.js'),'utf8'),context);
 return context;
}

function sample(){
 return {videos:[{id:'one',name:'clip.mp4',duration:100,position:30,elapsed:20,eta:70,canSkip:true}],
  history:[],averages:[],coverage:10};
}

test('Overview separates automation status from video progress and targets a single device',async()=>{
 const app=browser();
 for(const file of ['app.js','automations.js','overview.js']){
  vm.runInContext(fs.readFileSync(path.join(__dirname,file),'utf8'),app);
 }
 vm.runInContext(`model={language:'en',encoders:[{slug:'home',installed:true,order:['unit']}],
  peers:{unit:{name:'Encoder',address:'192.0.2.2:5050'}},guards:{},
  scripts:{demo:{name:'Schedule',enabled:true,interval:10}}}`,app);
 const main=app.overview(),offload=app.overview(true);
 assert.match(main,/data-target="local-home"/);
 assert.match(main,/data-target="peer-unit"/);
 assert.ok(main.indexOf('id="fleet"')<main.indexOf('id="automations"'));
 assert.match(main,/data-target="demo"/);
 assert.doesNotMatch(main,/data-jobs|Video progress|data-global/);
 assert.match(offload,/data-jobs="home"/);
 assert.doesNotMatch(offload,/id="automations"/);
 assert.equal(app.jobCount({counts:{unit:2}},'unit'),2);
 assert.equal(app.jobCount({counts:{}},'@local'),0);
 assert.equal(app.jobCount({stale:true},'unit'),null);
 const fleet={},requests=[];
 app.document.querySelector=()=>fleet;
 app.paintOverview=()=>{};
 app.AbortSignal=AbortSignal;
 app.fetch=async url=>{requests.push(url);return {ok:true,json:async()=>({})};};
 for(const page of ['overview','pairing','offload']){
  vm.runInContext("section='"+page+"'",app);
  await app.refreshOverview();
 }
 assert.deepEqual(requests,['api/summary','api/summary','api/overview']);
});

test('Offloading escapes file and receiver labels and freezes stale estimates',()=>{
 const app=browser();
 for(const file of ['app.js','devices.js','overview.js']){
  vm.runInContext(fs.readFileSync(path.join(__dirname,file),'utf8'),app);
 }
 vm.runInContext("model={language:'en',encoders:[],peers:{unit:{name:'<test>'}}}",app);
 const item=sample();
 Object.assign(item.videos[0],{name:'a&b<script>.mp4',peer:'unit'});
 const current=app.jobRows({activity:item,stale:false});
 assert.match(current,/a&amp;b&lt;script&gt;/);
 assert.match(current,/&lt;test&gt;/);
 assert.match(current,/About 1:10 left/);
 assert.match(current,/skipVideo/);
 const frozen=app.jobRows({activity:item,stale:true,age:8});
 assert.match(frozen,/8 s/);
 assert.match(frozen,/30 %/);
 assert.doesNotMatch(frozen,/About|1:10|skipVideo/i);
 assert.doesNotMatch(app.jobRows({activity:{videos:[]},stale:false}),/progress|mp4/);
});

test('A desktop timeout does not hide a current Immich record',()=>{
 const app=browser();
 const data=sample();
 const html=app.videoRows(data,false);
 assert.match(html,/clip\.mp4/);
 assert.match(html,/30 %/);
 const display=app.peerDisplay({state:'offline',activity:data},{limit:4});
 assert.equal(display.jobs,'1 / 4');
 assert.equal(display.state,'Unreachable');
 assert.equal(display.send,'—');
 assert.equal(display.available,false);
 assert.match(display.diagnostics,/Immich/);
});

test('Missing readings freeze progress, remove skip and ETA, then expire',()=>{
 const app=browser(), panel={}, data=sample();
 app.progressSnapshot(panel,data,false,1000);
 const lost=app.progressSnapshot(panel,null,true,10000);
 assert.equal(lost.age,9);
 const html=app.videoRows(lost.activity,false,lost.stale,lost.age);
 assert.match(html,/read only/);
 assert.match(html,/9 s ago/);
 assert.match(html,/30 %/);
 assert.doesNotMatch(html,/skipVideo|remaining|1:10/);
 assert.equal(app.progressSnapshot(panel,{stale:true,videos:[]},false,15000).activity,data);
 assert.equal(app.progressSnapshot(panel,data,true,46000).activity,null);
 assert.equal(app.progressSnapshot({},null,true,15000).activity,null);
});

test('An authoritative empty list replaces the cached video for all later retries',()=>{
 const app=browser(), panel={};
 app.progressSnapshot(panel,sample(),false,0);
 const empty=app.progressSnapshot(panel,{videos:[]},false,4000);
 assert.equal(empty.stale,false);
 assert.equal(app.progressSnapshot(panel,null,true,5000).activity.videos.length,0);
});

test('Full, waiting, paused and retrying are independent of authentication',()=>{
 const app=browser(), peer={limit:3};
 const reading={state:'connected',healthy:true,jobs:3,ready:false,verifiedAgeSec:0,rttMs:67,activitySynced:false};
 const full=app.peerDisplay(reading,peer);
 assert.equal(full.state,'Connected');
 assert.equal(full.ready,'At capacity');
 assert.equal(full.available,false);
 assert.match(full.diagnostics,/0 s ago.*67 ms.*not confirmed/);
 assert.equal(app.peerDisplay({...reading,jobs:1},peer).ready,'Not accepting jobs');
 assert.equal(app.peerDisplay({...reading,localDrain:true},peer).ready,'Finishing jobs');
 assert.equal(app.peerDisplay({state:'stale',retrying:true},peer).state,'Retrying…');
 assert.doesNotMatch(app.peerEncoder({codec:'nvenc'}),/NVENC/);
});

test('Only one timer runs and overview delegates to its own API',async()=>{
 const app=browser();
 app.startRefresh('15');
 assert.deepEqual([...app.timers],[15000]);
 app.startRefresh(0);
 assert.deepEqual([...app.timers],[3000]);
 let calls=0;
 app.section='overview';
 app.refreshOverview=async()=>{calls++;};
 await Promise.all([app.refreshPeers(),app.refreshPeers()]);
 assert.equal(calls,1);
});

test('A page change does not wait on a pending refresh or accept its late response',async()=>{
 const app=browser();
 let resolve, paints=0;
 app.AbortSignal=AbortSignal;
 app.fetch=()=>new Promise(done=>{resolve=done;});
 app.section='history';
 app.document.querySelectorAll=()=>[{dataset:{global:'immich'}}];
 app.paintHistory=()=>paints++;
 const old=app.refreshPeers();
 app.startRefresh(30);
 app.fetch=async()=>({ok:true,json:async()=>({})});
 await app.refreshPeers();
 assert.equal(paints,1);
 resolve({ok:true,json:async()=>({})});
 await old;
 assert.equal(paints,1);
});
