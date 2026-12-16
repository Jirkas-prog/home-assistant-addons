'use strict';
// node --test video_tunnel/test_devices.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

function fixture(){
 const peer={name:'PC <office>',address:'192.0.2.10:5050',limit:3,drain:false};
 const row={slug:'demo_immich',installed:true,enabled:true,order:['pc'],localLimit:2,totalLimit:5};
 const state={peers:{pc:peer},encoders:[row],language:'en'};
 const document={addEventListener(){},querySelector(){return null;}};
 const app=vm.createContext({document,AbortSignal,setInterval(){},clearInterval(){},showOnline(){},state});
 for(const script of ['app.js','pairing.js','devices.js','rules.js']){
  vm.runInContext(fs.readFileSync(path.join(__dirname,script),'utf8'),app,{filename:script});
 }
 vm.runInContext('model=state;',app);
 return {app,row,peer,state,document};
}

function panel(target){
 const fields={};
 return {dataset:{target},querySelector(key){
  return fields[key]??={textContent:'',innerHTML:'',querySelector(){return null;}};
 }};
}
const fresh={stale:false,activity:{videos:[]}};
const live={state:'connected',healthy:true,ready:true,jobs:1,streams:1,activitySynced:true};

test('Device selectors scope actions and place statistics before tasks and history',()=>{
 const {app,state}=fixture();
 const html=app.deviceDetail('peer-pc');
 assert.match(html,/PC &lt;office&gt;/);
 for(const action of ['setDrain','savePeerLimit','editPeer','probePeer','samplePeer','forgetPeer']){
  assert.ok(html.includes('data-act="'+action+'" data-id="pc"'),action);
 }
 assert.match(html,/min="1" max="8" value="3" class="peer-limit"/);
 assert.ok(html.indexOf('data-averages')<html.indexOf('data-tasks'));
 assert.ok(html.indexOf('data-tasks')<html.indexOf('data-history'));
 assert.doesNotMatch(app.deviceDetail('peer-__proto__'),/<article/);
 assert.doesNotMatch(app.deviceDetail('local-uninstalled'),/saveLocal/);
 state.language='cs';
 assert.match(app.deviceDetail('peer-pc'),/Uložit limit/);
});

test('An authenticated computer does not imply a usable route or an available slot',()=>{
 const {app,row,peer}=fixture();
 const read=s=>app.deviceReading(app.selectedDevice('peer-pc'),{...live,...s},fresh);
 assert.equal(read({}).available,true);
 for(const s of [{localDrain:true},{remoteDrain:true},{ready:false},{jobs:3},{streams:3},{state:'offline'},{healthy:false}]){
  assert.equal(read(s).available,false,JSON.stringify(s));
 }
 assert.equal(read({localDrain:true}).state,'Paused on computer');
 assert.equal(read({jobs:3}).state,'At capacity');
 peer.drain=true;
 assert.equal(read({}).available,false);
 peer.drain=false;
 for(const key of ['enabled','installed']){
  row[key]=false;
  assert.equal(read({}).available,false);
  row[key]=true;
 }
 row.order=[];
 assert.equal(read({}).available,false);
 assert.match(app.deviceDetail('peer-pc'),/Not assigned/);
});

test('Overview, detail and routing all use the same verified occupancy, including busy clients',()=>{
 const {app,row,peer,document}=fixture();
 vm.runInContext(fs.readFileSync(path.join(__dirname,'overview.js'),'utf8'),app);
 document.querySelectorAll=()=>[];
 const item={dataset:{host:'pc'},querySelector:()=>item};
 const fleet={querySelectorAll:field=>field==='[data-host]'?[item]:[]};
 peer.limit=2;
 for(const [jobs,streams] of [[1,2],[0,2],[2,1],[undefined,2],[2,undefined],[2,2]]){
  const reading={...live,jobs,streams,ready:false};
  const payload={peers:{pc:reading},encoders:{[row.slug]:{counts:{pc:1}}}};
  app.paintOverview(fleet,payload);
  assert.match(item.innerHTML,/At capacity.*2 \/ 2/);
  assert.equal((item.innerHTML.match(/class="used"/g)||[]).length,2);
  const device=app.deviceReading(app.selectedDevice('peer-pc'),reading,fresh);
  assert.equal(device.state,'At capacity');
  assert.equal(device.count,2);
  assert.equal(device.available,false);
  assert.equal(device.direct,true);
  assert.equal(device.link.jobs,'2 / 2');
  assert.equal(app.policyStatus(row,'pc',payload).count,2);
 }
 assert.equal(app.peerOccupancy({...live,jobs:0,streams:0}),0);
 assert.equal(app.peerOccupancy({...live,state:'stale',streams:2}),null);
 assert.equal(app.peerOccupancy({...live,healthy:false,streams:2}),null);
 assert.equal(app.peerOccupancy({...live,jobs:NaN,streams:-2}),null);
 assert.equal(app.peerDisplay({...live,state:'offline',streams:2,localJobs:1},peer).count,1);
});

test('Local-only mode keeps one slot, resume displays exactly the restored limit',()=>{
 const {app,row}=fixture();
 const html=()=>app.deviceDetail('local-demo_immich');
 row.enabled=false;
 assert.match(html(),/min="1" max="8" value="2" class="local-limit"/);
 assert.doesNotMatch(html(),/setLocalAdmission|probePeer/);
 row.enabled=true;
 assert.match(html(),/setLocalAdmission" data-id="demo_immich" data-limit="0"/);
 row.localLimit=0;
 assert.match(html(),/data-limit="2">Resume with limit 2/);
 app.rememberLocalLimit(row.slug,4);
 app.rememberLocalLimit(row.slug,0);
 assert.match(html(),/data-limit="4">Resume with limit 4/);
 row.savedLocalLimit=6;
 assert.match(html(),/data-limit="6">Resume with limit 6/);
 const local=app.selectedDevice('local-demo_immich');
 const reading=app.deviceReading(local,{}, {stale:false,activity:{videos:[{}]}});
 assert.equal(reading.state,'Finishing jobs');
 assert.equal(reading.available,false);
});

test('A disabled assignment stays paired, finishes running work and can remain enabled elsewhere',()=>{
 const {app,row,state}=fixture();
 row.disabled=['pc'];
 const device=()=>app.selectedDevice('peer-pc');
 const read=jobs=>app.deviceReading(device(),{...live,jobs,streams:jobs},fresh);
 assert.equal(app.devicePolicy(device()),'Disabled in encoding rules');
 assert.equal(read(1).state,'Finishing jobs');
 assert.equal(read(0).state,'Disabled in encoding rules');
 assert.equal(read(0).available,false);
 assert.equal(device().plans.length,1);
 const second={...row,slug:'second_immich',disabled:[],issue:true};
 state.encoders.push(second);
 assert.equal(app.devicePolicy(device()),'Check configuration');
 assert.equal(read(0).available,false);
 second.issue=false;
 assert.equal(app.devicePolicy(device()),'Enabled');
 assert.equal(read(0).available,true);
});

test('Overview never shows a disabled computer as ready while a different one is enabled',()=>{
 const {app,row,document}=fixture();
 vm.runInContext(fs.readFileSync(path.join(__dirname,'overview.js'),'utf8'),app);
 document.querySelectorAll=()=>[];
 const item={dataset:{host:'pc'},querySelector:()=>item};
 const fleet={querySelectorAll:field=>field==='[data-host]'?[item]:[]};
 const draw=jobs=>app.paintOverview(fleet,{peers:{pc:{...live,jobs,streams:jobs}},encoders:{}});
 row.disabled=['pc'];
 draw(0);
 assert.match(item.innerHTML,/Disabled in encoding rules/);
 assert.doesNotMatch(item.innerHTML,/status good|Ready/);
 draw(1);
 assert.match(item.innerHTML,/Finishing jobs/);
 row.disabled=[];
 draw(0);
 assert.match(item.innerHTML,/status good.*Ready/);
});

test('Local data never includes another computer, and gaps preserve read-only information',async()=>{
 const {app,document}=fixture();
 const root=panel('local-demo_immich');
 document.querySelector=()=>root;
 const clip={peer:'@local',name:'local.mp4',id:'001',position:3,duration:20,eta:24,canSkip:true};
 const other={...clip,peer:'pc',name:'remote.mp4'};
 const history=[clip,other].map(v=>({...v,elapsed:20,engine:'demo',ended:100,result:'Done',attempts:[]}));
 let data={videos:[clip,other],history,averages:[],coverage:0};
 app.fetch=async url=>{
  assert.equal(url,'api/local?slug=demo_immich');
  return {ok:true,json:async()=>data};
 };
 await app.refreshDevice();
 const tasks=()=>root.querySelector('[data-tasks]').innerHTML;
 assert.equal(root.querySelector('[data-count]').textContent,1);
 assert.match(tasks(),/local\.mp4/);
 assert.doesNotMatch(tasks(),/remote\.mp4/);
 assert.doesNotMatch(root.querySelector('[data-history]').innerHTML,/remote\.mp4/);
 data={stale:true};
 await app.refreshDevice();
 assert.match(tasks(),/local\.mp4/);
 assert.doesNotMatch(tasks(),/skipVideo|Est. remaining/);
 assert.equal(root.querySelector('[data-count]').textContent,'—');
 data={videos:[],history:[],averages:[],coverage:0};
 await app.refreshDevice();
 assert.doesNotMatch(tasks(),/local\.mp4/);
 assert.equal(root.querySelector('[data-count]').textContent,0);
});

test('An older response cannot overwrite a more recent reading or another device',async()=>{
 const {app,document}=fixture();
 let root=panel('peer-pc');
 document.querySelector=()=>root;
 const reads=[];
 app.fetch=url=>{
  assert.equal(url,'api/live');
  return new Promise(resolve=>reads.push(jobs=>resolve({ok:true,json:async()=>({pc:{...live,jobs,activity:fresh.activity}})})));
 };
 const first=app.refreshDevice(),second=app.refreshDevice();
 reads[1](2);await second;
 reads[0](1);await first;
 assert.equal(root.querySelector('[data-count]').textContent,2);
 const third=app.refreshDevice(),previous=root;
 root=panel('local-demo_immich');
 reads[2](3);await third;
 assert.equal(previous.querySelector('[data-count]').textContent,2);
 assert.equal(root.querySelector('[data-count]').textContent,'');
});
