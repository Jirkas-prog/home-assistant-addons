import { test } from 'node:test';
import assert from 'node:assert/strict';
import {clockIn,hm,position,scheduledToday,intervals} from '../www/workflow-timers/clock.js';
import {readView,rememberView} from '../www/workflow-timers/switcher.js';
import {readFileSync} from 'node:fs';
import {t} from '../www/workflow-timers/i18n.js';
test('the three views and four switchers have English labels',()=>{
 for(const file of ['workflow-timers.js','views.js','switcher.js','organizer.js']){
  const source=readFileSync(new URL('../www/workflow-timers/'+file,import.meta.url),'utf8');
  for(const [,key] of source.matchAll(/\bt\(['"]([^'"]+)['"]/g))assert.notEqual(t('en',key),key,key);
 }
});
test('unknown layouts and disabled browser storage always have a safe fallback',()=>{
 const original=globalThis.localStorage;
 try{
  Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:()=>'<img>',setItem:()=>{throw Error('private browsing')}}});
  assert.equal(readView(),'timeline');assert.doesNotThrow(()=>rememberView('dial'));
 }finally{Object.defineProperty(globalThis,'localStorage',{configurable:true,value:original})}
});
test('midnight and dates follow the Home Assistant clock',()=>{
 const clock=clockIn('Europe/Prague',new Date('2026-06-16T22:04:00Z'));
 assert.equal(hm(clock.now),'00:04');assert.equal(clock.today,'2026-06-17');
 assert.equal(scheduledToday({weekdays:['wed'],start_date:clock.today,end_date:clock.today},clock),true);
 assert.equal(scheduledToday({weekdays:['mon']},clock),false);
 assert.deepEqual(intervals(1200,100),[[0,100],[1200,1440]]);
 assert.deepEqual(intervals(1400,0),[[1400,1440]]);assert.deepEqual(intervals(undefined,500),[]);
});
test('solar event positions apply the offset once and identify estimates',()=>{
 const clock=clockIn('Europe/Prague',new Date('2026-06-17T12:04:00Z'));
 const s={timeslots:[{start:'sunset-00:30:00'},{start:'sunrise+00:20:00'}],timestamps:['2026-06-17T18:44:00Z',null]};
 assert.deepEqual(position(s,0,clock),{minute:1244,estimate:false});
 assert.deepEqual(position(s,1,clock,{next_rising:'2026-06-18T02:52:00Z'}),{minute:312,estimate:true});
 assert.deepEqual(position(s,1,clock),{});
});
