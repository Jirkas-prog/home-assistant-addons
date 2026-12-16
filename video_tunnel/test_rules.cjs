'use strict';
// node --test video_tunnel/test_rules.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

function fixture(){
 const row={slug:'demo_immich',installed:true,enabled:true,order:['pc','server'],localLimit:2,totalLimit:7};
 const peers={
  pc:{name:'Computer',address:'192.0.2.10:5050',limit:3,drain:false},
  server:{name:'Server',address:'192.0.2.11:5050',limit:2,drain:false}
 };
 const state={language:'en',encoders:[row],peers};
 const values=new Map();
 const localStorage={getItem:k=>values.get(k)??null,setItem:(k,v)=>values.set(k,String(v)),removeItem:k=>values.delete(k)};
 const document={addEventListener(){},querySelector(){return null;}};
 const app=vm.createContext({state,localStorage,document,setInterval(){},clearInterval(){},AbortSignal});
 for(const script of ['app.js','pairing.js','devices.js','overview.js','rules.js']){
  vm.runInContext(fs.readFileSync(path.join(__dirname,script),'utf8'),app,{filename:script});
 }
 vm.runInContext('model=state;',app);
 const live={state:'connected',healthy:true,ready:true,jobs:1,streams:1,activitySynced:true};
 const summary={peers:{pc:{...live},server:{...live}},encoders:{[row.slug]:{counts:{pc:1,server:1}}},limits:{[row.slug]:7}};
 return {app,row,state,summary};
}

test('Old plans keep the Pi last and moving it in either direction preserves PC assignments',()=>{
 const {app,row}=fixture();
 const plan=app.rulePlan(row);
 const seq=p=>Array.from(app.planSequence(p));
 assert.equal(plan.mode,'both');
 assert.equal(plan.localPosition,0);
 assert.deepEqual(seq(plan),['pc','server','@local']);
 const middle=app.moveEncoder(plan,'@local',-1);
 assert.deepEqual(seq(middle),['pc','@local','server']);
 assert.equal(middle.localPosition,2);
 const first=app.moveEncoder(middle,'pc',1);
 assert.deepEqual(seq(first),['@local','pc','server']);
 const req=app.routingRequest(row,first);
 assert.deepEqual({...req,order:[...req.order]},{
  action:'routing',slug:row.slug,order:['pc','server'],enabled:true,localPosition:1,localLimit:2
 });
 assert.deepEqual(seq(app.rulePlan({...row,...req})),seq(first));
 assert.deepEqual(seq(app.moveEncoder(first,'@local',1)),seq(middle));
 assert.equal(app.moveEncoder(middle,'@local',1).localPosition,0);
 assert.deepEqual(seq(plan),['pc','server','@local']);
 assert.deepEqual(row.order,['pc','server']);
});

test('Modes use the intended encoders and calculate configured capacity independently of temporary pauses',()=>{
 const {app,row,state}=fixture();
 state.peers.pc.drain=true;
 assert.equal(app.planCapacity(app.rulePlan(row)),7);
 const local=app.rulePlan({...row,enabled:false});
 assert.equal(local.mode,'local');
 assert.equal(app.planCapacity(local),2);
 assert.deepEqual([...app.planSequence(local)],['@local']);
 const localReq=app.routingRequest(row,local);
 assert.equal(localReq.enabled,false);
 assert.equal(localReq.localLimit,2);
 assert.deepEqual([...localReq.order],row.order);
 const remote=app.rulePlan({...row,localLimit:0});
 assert.equal(remote.mode,'remote');
 assert.ok(remote.localLimit>0);
 assert.equal(app.planCapacity(remote),5);
 assert.deepEqual([...app.planSequence(remote)],row.order);
 const swapped=app.moveEncoder(remote,'server',-1);
 const remoteReq=app.routingRequest(row,swapped);
 assert.equal(remoteReq.enabled,true);
 assert.equal(remoteReq.localLimit,0);
 assert.deepEqual([...remoteReq.order],['server','pc']);
 for(const mode of ['both','remote']){
  assert.throws(()=>app.routingRequest(row,{...remote,mode,order:[]}));
 }
});

test('Invalid edits cannot silently replace the saved plan or add a device twice',()=>{
 const {app,row}=fixture();
 const plan=app.rulePlan(row);
 for(const change of [
  {mode:'unexpected'},{order:['pc','pc']},{order:['pc','missing']},{order:['@local','server']},
  {localLimit:0},{localLimit:1.5},{localLimit:9},{localPosition:-1},{localPosition:3},{localPosition:1.5}
 ]){
  assert.throws(()=>app.routingRequest(row,{...plan,...change}));
 }
 assert.deepEqual([...app.planSequence(app.moveEncoder(plan,'pc',-1))],['pc','server','@local']);
 assert.deepEqual([...app.planSequence(app.moveEncoder(plan,'@local',1))],['pc','server','@local']);
 assert.deepEqual([...app.planSequence(app.moveEncoder(plan,'missing',1))],['pc','server','@local']);
});

test('Readiness checks assignment in this installation, both pause sources and stream saturation',()=>{
 const {app,row,state,summary}=fixture();
 const check=()=>app.policyStatus(row,'pc',summary);
 assert.equal(check().ready,true);
 assert.equal(check().count,1);
 assert.ok(check().text);
 const live=summary.peers.pc;
 for(const flags of [{localDrain:true},{remoteDrain:true},{ready:false},{healthy:false},{state:'offline'},{jobs:3},{streams:3}]){
  summary.peers.pc={...live,...flags};
  assert.equal(check().ready,false,JSON.stringify(flags));
 }
 assert.equal(check().count,1,'A busy stream is not an extra video');
 summary.peers.pc=live;
 state.peers.pc.drain=true;
 assert.equal(check().ready,false);
 state.peers.pc.drain=false;
 state.encoders.push({...row,slug:'second_immich'});
 row.enabled=false;
 assert.equal(check().ready,false);
 row.enabled=true;
 row.order=['server'];
 assert.equal(check().ready,false);
});

test('Live estimate follows saved priority and skips full, paused or unknown devices',()=>{
 const {app,row,state,summary}=fixture();
 assert.match(app.nextEncoder(row,summary),/Computer$/);
 row.localPosition=1;
 assert.match(app.nextEncoder(row,summary),/Raspberry Pi$/);
 summary.encoders[row.slug].counts['@local']=2;
 assert.match(app.nextEncoder(row,summary),/Computer$/);
 state.peers.pc.drain=true;
 summary.peers.server={state:'connected',healthy:true,jobs:1,ready:true};
 assert.match(app.nextEncoder(row,summary),/Server$/);
 summary.peers.server.ready=false;
 assert.doesNotMatch(app.nextEncoder(row,summary),/Server|Raspberry Pi|Computer/);
 assert.equal(app.nextEncoder(row,null),'');
});

test('Local capacity uses all installations and does not infer a free slot from missing telemetry',()=>{
 const {app,row,state,summary}=fixture();
 const check=()=>app.policyStatus(row,'@local',summary);
 assert.equal(check().count,0);
 assert.equal(check().ready,true);
 summary.encoders[row.slug].counts['@local']=1;
 assert.equal(check().ready,true);
 state.encoders.push({...row,slug:'second_immich'});
 summary.encoders.second_immich={counts:{'@local':1}};
 assert.equal(check().count,2);
 assert.equal(check().ready,false);
 summary.encoders.second_immich={stale:true};
 assert.equal(check().ready,false);
 delete summary.encoders.second_immich;
 state.encoders.pop();
 row.localLimit=0;
 assert.equal(check().ready,false);
 row.localLimit=2;
 row.enabled=false;
 assert.equal(check().ready,true);
 summary.encoders[row.slug]={stale:true};
 assert.equal(check().ready,false);
 delete summary.encoders[row.slug];
 summary.encoders.other={counts:{}};
 assert.equal(check().ready,false);
});
