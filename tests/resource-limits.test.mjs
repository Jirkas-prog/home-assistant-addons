import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Policies, validate } from '../resource_limits/policies.mjs';
import { MiB, limits, parseHostMemory } from '../resource_limits/engine.mjs';
import { strings } from '../resource_limits/web/strings.js';
import { counters, kernelPageSize, SwapHistory } from '../resource_limits/swap-activity.mjs';
import { AppMemory, memoryReading } from '../resource_limits/app-memory.mjs';
import { rankedApps } from '../resource_limits/web/ranking.js';
import { readRoute } from '../resource_limits/web/navigation.js';

test('links preserve the app list branch and address each settings page independently',()=>{
  assert.equal(readRoute('').view,'dashboard');
  assert.equal(readRoute('#apps/all').view,'apps');
  assert.equal(readRoute('#apps/rules').list,'rules');
  assert.deepEqual(readRoute('#apps/rules/example_app'),{section:'apps',view:'detail',list:'rules',slug:'example_app'});
  assert.equal(readRoute('#settings/general').view,'general');
  assert.equal(readRoute('#settings/swap').view,'host');
  assert.deepEqual(readRoute('#help'),{section:'help',view:'help'});
  assert.equal(readRoute('#unrecognized').view,'dashboard');
  assert.equal(readRoute('#apps/all/invalid%2Fname').view,'apps');
});

const rule = { ram: 1024, swap: 512 };
async function fixture(t) {
  const dir = await mkdtemp(join(tmpdir(),'memory-rules-'));
  t.after(() => rm(dir,{recursive:true,force:true}));
  const file = join(dir,'policies.json');
  const app = {slug:'test_example',id:'first',state:'running'};
  const cfg = {Memory:0,MemorySwap:0};
  const updates = [];
  const api = {
    apps:async () => [app],
    inspect:async () => ({ HostConfig:cfg, State:{Running:true} }),
    stats:async () => ({memory_stats:{usage:50*MiB}}),
    update:async (id,ram,swap) => {
      updates.push(id);
      cfg.Memory=ram*MiB; cfg.MemorySwap=(ram+swap)*MiB;
    }
  };
  const manager=new Policies(file,api); await manager.load();
  return {file,api,manager,app,cfg,updates};
}

test('editor values are distinct physical memory and additional swap',() => {
  assert.deepEqual(limits({HostConfig:{Memory:1024*MiB,MemorySwap:1536*MiB}}),rule);
  assert.equal(limits({HostConfig:{Memory:1024*MiB,MemorySwap:1024*MiB}}).swap,0);
  assert.throws(()=>validate({ram:0,swap:512}));
  assert.throws(()=>validate({ram:256,swap:-1}));
  assert.throws(()=>validate({ram:256,swap:0.5}));
});
test('policy survives manager restart and application replacement',async t=>{
  const {manager,app,file,api,cfg,updates}=await fixture(t);
  await manager.save(app.slug,rule);
  const restarted=new Policies(file,api);await restarted.load();
  await restarted.reconcile();
  assert.deepEqual(updates,['first']);
  app.id='replacement';cfg.Memory=0;cfg.MemorySwap=0;
  await restarted.reconcile();await restarted.reconcile();
  assert.deepEqual(updates,['first','replacement']);
  assert.equal(cfg.MemorySwap,1536*MiB);
  await restarted.forget(app.slug);
  const final=new Policies(file,api);await final.load();assert.equal(final.rules.size,0);
});
test('failed update is visible and retried using durable desired state',async t=>{
  const {manager,app,file,api}=await fixture(t);
  const update=api.update;
  api.update=async()=>{throw Error('offline');};
  await assert.rejects(manager.save(app.slug,rule),{code:'saved_pending'});
  const restarted=new Policies(file,api);await restarted.load();
  api.update=update;
  await restarted.reconcile();
  assert.equal(restarted.errors.size,0);assert.deepEqual(restarted.rules.get(app.slug),rule);
});
test('unsafe downsize is rejected before recording intent',async t=>{
  const {manager,app,updates}=await fixture(t);
  await assert.rejects(manager.save(app.slug,{ram:40,swap:0}),{code:'in_use'});
  assert.equal(manager.rules.size,0);assert.equal(updates.length,0);
});
test('unknown apps cannot be modified and simultaneous edits stay ordered',async t=>{
  const {manager,app,updates}=await fixture(t);
  await assert.rejects(manager.save('core',rule),{code:'missing'});
  await Promise.all([manager.save(app.slug,rule),manager.save(app.slug,{ram:800,swap:0})]);
  assert.deepEqual(manager.rules.get(app.slug),{ram:800,swap:0});assert.equal(updates.length,2);
});
test('invalid saved file fails closed',async t=>{
  const {file,api}=await fixture(t);
  await writeFile(file,'{}');await assert.rejects(new Policies(file,api).load());
});
test('both interface languages include all actions and errors',()=>{
  assert.deepEqual(Object.keys(strings.cs).sort(),Object.keys(strings.en).sort());
});

test('container usage includes cache and zero is a valid sample',()=>{
  assert.deepEqual(memoryReading({memory_stats:{usage:500,stats:{inactive_file:120}}}),
    {usage:500,inactiveFile:120,swap:null});
  assert.deepEqual(memoryReading({memory_stats:{usage:0,stats:{total_inactive_file:0,total_swap:0}}}),
    {usage:0,inactiveFile:0,swap:0});
  assert.deepEqual(memoryReading({}),{usage:null,inactiveFile:null,swap:null});
  assert.equal(memoryReading({memory_stats:{usage:2,stats:{inactive_file:3}}}).inactiveFile,null);
});

test('concurrent viewers share a bounded batch, including individual failures',async()=>{
  let time=0, statsCalls=0, ongoing=0, peak=0;
  const apps=['a','b','c','d'].map(id=>({slug:id,id,state:id==='d'?'exited':'running'}));
  const data=new AppMemory({
    apps:async()=>apps,
    stats:async id=>{
      ++statsCalls; ++ongoing; peak=Math.max(peak,ongoing);
      await new Promise(resolve=>setImmediate(resolve)); --ongoing;
      if (id==='b') throw Error('stopped');
      return {memory_stats:{usage:42,stats:id==='a'?{total_swap:13}:{}}};
    }
  },()=>time);
  const [first,second]=await Promise.all([data.snapshot(),data.snapshot()]);
  assert.equal(first,second);assert.equal(peak,2);assert.equal(statsCalls,3);
  assert.equal(first.apps.length,3);assert.equal(first.apps.find(row=>row.slug==='b').usage,null);
  assert.equal(first.apps.find(row=>row.slug==='a').swap,13);
  assert.equal(first.apps.find(row=>row.slug==='b').swap,null);
  assert.equal(first.apps.find(row=>row.slug==='c').swap,null);
  time=11999;assert.equal(await data.snapshot(),first);
  time=12000;assert.notEqual(await data.snapshot(),first);assert.equal(statsCalls,6);
});

test('rank by actual bytes or configured ceiling, excluding stale container readings',()=>{
  const apps=['a','b','c','d'].map(slug=>({slug,name:slug,instance:slug,state:'running',actual:{ram:slug==='a'?100:4}}));
  const samples=new Map([
    ['a',{instance:'a',usage:30*MiB}],['b',{instance:'b',usage:3*MiB}],
    ['c',{instance:'old',usage:100*MiB}],['d',{instance:'d',usage:0}]
  ]);
  const byUse=rankedApps(apps,samples,'used');
  assert.deepEqual(byUse.map(row=>row.app.slug),['a','b','d','c']);
  const byLimit=rankedApps(apps,samples,'ratio');
  assert.equal(byLimit[0].app.slug,'b');assert.equal(byLimit[0].ratio,.75);
  assert.equal(byLimit.at(-1).used,null);
  apps[0].actual.ram=null;
  assert.equal(rankedApps(apps,samples,'name')[0].ratio,null);
});

test('host swap rates use the kernel page size and actual elapsed time',()=>{
  const auxv=Buffer.alloc(32);
  auxv.writeBigUInt64LE(6n);auxv.writeBigUInt64LE(16384n,8);
  const size=kernelPageSize(auxv);
  assert.equal(size,16384);
  assert.throws(()=>kernelPageSize(Buffer.alloc(16)));
  assert.throws(()=>counters('pswpin 1'));
  const series=new SwapHistory();
  series.record(counters('pswpin 12\npswpout 2\n'),1000,size);
  assert.equal(series.snapshot(1000).status,'sampling');
  series.record(counters('pswpin 16\npswpout 2\n'),17000,size);
  assert.deepEqual(series.snapshot(17000).points,[{ageMs:0,read:4096,write:0}]);
});

test('missing samples, long gaps and counter resets never produce a false rate',()=>{
  const series=new SwapHistory();
  const sample=(n,time)=>series.record({read:n,write:n},time,4096);
  sample(0,0);sample(15,15000);
  series.record(null,30000,4096);
  assert.equal(series.snapshot(30000).status,'unavailable');
  sample(17,45000); sample(2,60000);
  assert.equal(series.snapshot(60000).status,'sampling');
  sample(20,100000);
  assert.equal(series.snapshot(100000).points.length,1);
  sample(21,115000);
  assert.equal(series.snapshot(115000).points.length,2);
  assert.equal(series.snapshot(720000).points.length,0);
});

test('host utilization uses available RAM, and missing readings never become 100% usage',()=>{
  const series=new SwapHistory();
  const sample=(at,text)=>series.record(null,at,undefined,parseHostMemory(text));
  sample(0,'MemTotal: 8192 kB\nMemFree: 512 kB\nMemAvailable: 3072 kB\nSwapTotal: 300 kB\nSwapFree: 200 kB');
  sample(15000,'MemTotal: 8192 kB\nMemAvailable: 0 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB');
  sample(30000,'MemTotal: 8192 kB\nSwapTotal: 512 kB');
  sample(45000,'MemTotal: 8192 kB\nMemAvailable: 8192 kB\nSwapTotal: 512 kB\nSwapFree: 512 kB');
  sample(60000,'MemTotal: 4096 kB\nMemAvailable: 8192 kB\nSwapTotal: 512 kB\nSwapFree: 513 kB');
  const {activity,utilization}=series.charts('10',60000);
  assert.equal(activity.status,'unavailable');
  assert.equal(activity.points.length,0);
  assert.deepEqual(utilization.points,[
    {ageMs:60000,ram:62.5,swap:33.33},
    {ageMs:45000,ram:100,swap:null},
    {ageMs:30000,ram:null,swap:null},
    {ageMs:15000,ram:0,swap:0},
    {ageMs:0,ram:null,swap:null}
  ]);
});

test('percentage and rate histories survive independent read failures and counter resets',()=>{
  const series=new SwapHistory();
  const host={ram:800,available:200,swap:250,swapUsed:250};
  series.record({read:15,write:30},0,4096,host);
  series.record({read:30,write:30},15000,4096,null);
  series.record(null,30000,4096,host);
  series.record({read:60,write:30},45000,4096,host);
  series.record({read:0,write:0},60000,4096,host);
  series.record({read:0,write:15},75000,4096,host);
  const {activity,utilization}=series.charts('60',75000);
  assert.deepEqual(activity.points,[
    {ageMs:60000,read:4096,write:0},
    {ageMs:0,read:0,write:4096}
  ]);
  assert.deepEqual(utilization.points[1],{ageMs:60000,ram:null,swap:null});
  assert.equal(utilization.points.filter(p=>p.ram===75 && p.swap===100).length,5);
});

test('one in-memory history supports 10 min, 1 h and 6 h with time and sample bounds',()=>{
  const series=new SwapHistory(), interval=15000;
  const host={ram:8,available:4,swap:6,swapUsed:3};
  const end=1700*interval;
  for(let i=0;i<=1700;i++)series.record({read:i,write:2*i},i*interval,4096,host);
  assert.equal(series.points.length,1441);
  for(const [query,minutes] of [['10',10],['60',60],['360',360],[null,10],['-1',10],['9999',10]]){
    const data=series.charts(query,end);
    for (const chart of [data.activity,data.utilization]) {
      assert.equal(chart.windowMs,minutes*60000);
      assert.equal(chart.intervalMs,interval);
      assert.equal(chart.points.length,minutes*4+1);
      assert.equal(chart.points[0].ageMs,chart.windowMs);
      assert.equal(chart.points.at(-1).ageMs,0);
    }
  }
  assert.ok(JSON.stringify(series.charts('360',end)).length<175000);
  assert.equal(new SwapHistory().charts('360',end).utilization.points.length,0);
  series.record(null,end+360*60000+1,4096,host);
  assert.equal(series.points.length,1);
  for(let i=0;i<2000;i++)series.record(null,end+360*60000+2+i,4096,host);
  assert.equal(series.points.length,1441);
});

test('both locales distinguish read-only access, active swap, planned swap and navigation labels',()=>{
  for (const [locale,readOnly,active,next] of [
    ['en','read-only','Active capacity','Size for next boot'],
    ['cs','pouze pro čtení','Aktivní kapacita','Velikost pro příští start']
  ]) {
    const terms=strings[locale];
    assert.ok(terms.readOnly.includes(readOnly));
    assert.equal(terms.activeSwap,active);
    assert.equal(terms.nextBoot,next);
    for(const key of ['mainNav','sectionNav','internal','unavailable','backList'])
      assert.ok(terms[key]?.trim(),locale+' '+key);
    assert.notEqual(terms.readOnly,terms.canEdit);
  }
  assert.notEqual(strings.cs.internal,strings.en.internal);
  assert.notEqual(strings.cs.mainNav,strings.en.mainNav);
});

test('the panel, both language controls and all help topics are localized',async()=>{
  const html=await readFile(new URL('../resource_limits/web/index.html',import.meta.url),'utf8');
  const keys=new Set(Array.from(html.matchAll(/data-(?:i|aria|placeholder)="([^"]+)"/g),m=>m[1]));
  for (const prefix of ['start','rule','graph','issues']) {
    for (const suffix of ['Help','Lead','Body','More']) keys.add(prefix+suffix);
  }
  for (const id of ['quickLang','lang']) {
    const control=html.split('<select id="'+id+'"')[1].split('</select>')[0];
    assert.deepEqual(Array.from(control.matchAll(/option value="([^"]+)"/g),m=>m[1]),['auto','en','cs']);
  }
  for (const key of [...keys,'languageSaved','sessionOnly','disableSwap','forgetAsk','hostAsk','invalid','noDocker']) {
    for (const locale of ['cs','en']) assert.ok(strings[locale][key]?.trim(),locale+' '+key);
  }
});
