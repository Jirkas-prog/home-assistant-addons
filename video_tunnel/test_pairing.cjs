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

test('input, output and local software failures have distinct labels in both languages',()=>{
 const app=browser();
 for(const lang of [0,1]){
  app.t=(...texts)=>texts[lang];
  const codes=['SourceMissing','SourceUnavailable','DestinationUnavailable','ClientMissing','LocalEncoderMissing','FileNotFoundError'];
  const labels=codes.map(code=>app.reasonText(code));
  assert.equal(new Set(labels).size,codes.length);
  assert.ok(labels.every(label=>label&&!codes.includes(label)));
  assert.match(labels[0],lang?/původní video/:/Original video/);
 }
});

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
 assert.doesNotMatch(main,/data-jobs|Video progress|data-global|fleet-hour/);
 assert.match(offload,/All devices · last 60 minutes/);
 assert.ok(offload.indexOf('id="fleet-hour"')<offload.indexOf('id="fleet"'));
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

test('Hourly total adds installed plans once, ages out partial readings and refreshes to zero',()=>{
 const app=browser();
 for(const file of ['app.js','overview.js'])vm.runInContext(fs.readFileSync(path.join(__dirname,file),'utf8'),app);
 vm.runInContext("model={language:'cs',encoders:[{slug:'home',installed:true},{slug:'second',installed:true},{slug:'old'}]}",app);
 const panel={querySelector:()=>null};
 const readings={home:{completedLastHour:201},second:{completedLastHour:3},old:{completedLastHour:8}};
 app.paintHourly(panel,readings,1000);
 assert.match(panel.innerHTML,/204<\/b> videí\/h/);
 readings.second.stale=true;
 app.paintHourly(panel,readings,5000);
 assert.match(panel.innerHTML,/204.*Poslední známý součet/);
 app.paintHourly(panel,{home:readings.home},46000);
 assert.match(panel.innerHTML,/Čekám na data/);
 readings.second={completedLastHour:0};
 readings.home.completedLastHour=0;
 app.paintHourly(panel,readings,47000);
 assert.match(panel.innerHTML,/0<\/b> videí\/h/);
 vm.runInContext("model.language='en'",app);
 readings.home.completedLastHour=1;
 app.paintHourly(panel,readings,48000);
 assert.match(panel.innerHTML,/1<\/b> video\/h/);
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

function queueFixture(language){
 const app=browser();
 for(const file of ['app.js','devices.js','overview.js']){
  vm.runInContext(fs.readFileSync(path.join(__dirname,file),'utf8'),app);
 }
 app.locale=language;
 vm.runInContext("model={language:locale,encoders:[],peers:{unit:{name:'Encoder <A>'},two:{name:'Encoder B'}}}",app);
 return app;
}
for(const locale of ['en','cs'])test(locale+' watchdog wait reasons are visible on fresh data',()=>{
 const app=queueFixture(locale);
 const video={...sample().videos[0],peer:'unit',handoff:'NeedAlternative'};
 const data={videos:[video],waiting:[{id:'next',name:'other.mp4',reason:'RecoveryPriority',elapsed:2}]};
 const label=locale==='en'?/another compatible encoder/:/jiný kompatibilní kodér/;
 const html=app.jobRows({activity:data,stale:false});
 assert.match(html,label);
 assert.match(html,locale==='en'?/20 seconds/:/20 sekund/);
 assert.doesNotMatch(app.jobRows({activity:data,stale:true,age:8}),label);
 video.handoff='VerifyEncoder';
 assert.match(app.jobRows({activity:data,stale:false}),locale==='en'?/is paused/:/nemá pauzu/);
});
for(const locale of ['en','cs'])test(locale+' active transfers stay separate from routing waits and failed attempts',()=>{
 const app=queueFixture(locale);
 const active={...sample().videos[0],peer:'unit'};
 const waits=[
  {id:'two',name:'clip.mp4',elapsed:71,reason:'AtCapacity',peer:'unit',failures:[
   {id:'unit',reason:'AtCapacity'},
   {id:'two',name:'Encoder B',reason:'EncoderExit:1',detail:'VaapiDevice',tries:2}]},
  {id:'three',name:'<image>.mp4',elapsed:6,reason:'SoloBusy'}
 ];
 const data={videos:[active],waiting:[active,...waits,waits[0]]};
 const html=app.jobRows({activity:data,stale:false});
 assert.match(html,locale==='en'?/Active conversions <b>1/:/Aktivní převody <b>1/);
 assert.match(html,locale==='en'?/Waiting for an encoder <b>2/:/Čekají na kodér <b>2/);
 assert.equal((html.match(/class="job-waiting"/g)||[]).length,2);
 assert.equal((html.match(/data-act="skipVideo"/g)||[]).length,1);
 assert.equal((html.match(/<progress /g)||[]).length,1);
 assert.equal((html.match(/EncoderExit:1/g)||[]).length,1);
 assert.match(html,/VA-API/);
 assert.match(html,locale==='en'?/2 attempts/:/2 pokusy/);
 assert.match(html,/1:11/);
 assert.match(html,/Encoder &lt;A&gt;/);
 assert.match(html,/&lt;image&gt;\.mp4/);
 assert.doesNotMatch(html,/<image>|undefined|NaN|AtCapacity|SoloBusy/);
 assert.equal(app.jobCount(data,'unit'),1);
 const frozen=app.jobRows({activity:data,stale:true,age:8});
 assert.match(frozen,/8 s/);
 assert.doesNotMatch(frozen,/skipVideo/);
});
test('Unknown, empty and stale waiting telemetry have different displays and lifetimes',()=>{
 const app=queueFixture('en'),panel={};
 const current={videos:[],waiting:[{id:'one',name:'pending.mp4',elapsed:12,reason:'Offline'}]};
 const unknown=app.jobRows({activity:{videos:[],waiting:null}});
 assert.match(unknown,/Waiting for an encoder <b>—/);
 assert.match(unknown,/Waiting records are unavailable/);
 assert.match(app.jobRows(app.progressSnapshot(panel,current,false,1000)),/pending\.mp4/);
 assert.match(app.jobRows(app.progressSnapshot(panel,null,true,10000)),/Last known status/);
 assert.doesNotMatch(app.jobRows(app.progressSnapshot(panel,null,true,46000)),/pending\.mp4/);
 const empty=app.jobRows(app.progressSnapshot(panel,{videos:[],waiting:[]},false,47000));
 assert.match(empty,/Waiting for an encoder <b>0/);
 assert.doesNotMatch(empty,/pending\.mp4|records are unavailable/);
});
test('A diagnostic stays attached to its attempt in the waiting list and the saved history',()=>{
 const app=queueFixture('en');
 const failure={id:'unit',name:'Encoder <A>',reason:'EncoderExit:1',detail:'OutOfMemory',tries:2};
 const waiting={id:'wait',peer:'unit',name:'video.mkv',reason:failure.reason,failures:[failure]};
 const row={name:'video.mkv',engine:'Encoder B',elapsed:22,ended:1,result:'WaitTimeout',attempts:[failure]};
 for(const html of [app.waitingRow(waiting),app.conversionHistory([row])]){
  assert.equal((html.match(/Not enough memory/g)||[]).length,1);
  assert.match(html,/EncoderExit:1/);
  assert.match(html,/2 attempts/);
  assert.doesNotMatch(html,/<A>|undefined/);
 }
 assert.match(app.conversionHistory([row]),/Timed out waiting/);
 assert.match(app.attemptText({reason:'EncoderExit:1'}),/No detailed cause/);
 assert.doesNotMatch(app.attemptText({...failure,detail:'<secret log>'}),/secret/);
 const raw=app.waitingRow({...waiting,reason:'<bad>',failures:[{...failure,reason:'<bad>'}]});
 assert.doesNotMatch(raw,/<bad>/);
 assert.match(raw,/&lt;bad&gt;/);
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
