import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Policies, validate } from '../resource_limits/policies.mjs';
import { MiB, limits } from '../resource_limits/engine.mjs';
import { strings } from '../resource_limits/web/strings.js';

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
