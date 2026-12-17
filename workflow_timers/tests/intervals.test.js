import {test} from 'node:test';
import assert from 'node:assert/strict';
import {buildSchedule,toDraft,editable,service} from '../www/workflow-timers/model.js';
import {orderedGroups,moveItem,removeGroup} from '../www/workflow-timers/organizer.js';
const at=time=>({mode:'time',time,offset:0});
const draft=()=>({...toDraft(),name:'Aquarium',targets:[{id:'light.pond',on:{brightness_pct:45},off:{}},{id:'cover.pond',on:{},off:{},onEnabled:false}],extra:[{on:at('12:00'),off:at('13:00')},{on:at('17:00'),off:at('20:00')}]});
test('multiple pairs preserve all parameters, skip tags and conditions',()=>{
  const d=draft();d.conditions=[{entity_id:'input_boolean.holiday',match_type:'is',value:'off'}];
  const s=buildSchedule(d);
  s.tags.push('workflow-skip:2026-12-17','custom');
  assert.equal(s.timeslots.length,6);
  assert.deepEqual(buildSchedule(toDraft(s),s),s);
  const copy=toDraft(s);copy.targets[0].on.brightness_pct=70;
  assert.equal(s.timeslots[0].actions[0].service_data.brightness_pct,45);
  assert.equal(buildSchedule(copy,s).timeslots[4].actions[0].service_data.brightness_pct,70);
  assert.equal(service('cover.x',false),'cover.close_cover');
  assert.equal(service('input_boolean.x',true),'input_boolean.turn_on');
  s.timeslots[4].actions[0].service_data={brightness_pct:10};
  assert.equal(editable(s),false);
});
test('overlap, night boundaries and order of single-date actions',()=>{
  const d=draft();d.extra[1].on.time='12:30';assert.throws(()=>buildSchedule(d),/překrývají/);
  d.extra[1].on.time='22:00';d.extra[1].off.time='07:30';assert.throws(()=>buildSchedule(d),/překrývají/);
  d.extra[1].off.time='05:00';assert.equal(buildSchedule(d).timeslots.length,6);
  d.extra[1]={on:at('05:00'),off:at('06:00')};d.date='2030-01-01';
  assert.equal(buildSchedule(d).timeslots[0].start,'05:00:00');
  d.extra[0].off.time='09:00';assert.throws(()=>buildSchedule(d),/jiný čas/);
});
test('layout reconciles removed timers, transfers and empty groups',()=>{
  const groups=[{name:'a',ids:['0','1']},{name:'b',ids:[]},{name:'c',ids:['2']}];
  moveItem(groups,0,0,1,0);moveItem(groups,2,null,0,0);removeGroup(groups,1);
  assert.deepEqual(groups,[{name:'c',ids:['2']},{name:'b',ids:['0']},{name:'',ids:['1']}]);
  const entries=orderedGroups([{schedule_id:'0',tags:['workflow-group:c']},{schedule_id:'1',tags:[]}],groups);
  assert.deepEqual(entries.map(([n,s])=>[n,s.map(x=>x.schedule_id)]),[['c',['0']],['b',[]],['',['1']]]);
});
