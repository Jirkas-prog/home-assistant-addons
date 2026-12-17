import '../www/workflow-timers/workflow-timers.js?v=1.2.3';
import {buildSchedule,DAYS,localDate,SKIP,GROUP} from '../www/workflow-timers/model.js';
const states={
 'light.aquarium':{state:'on',attributes:{friendly_name:'Osvětlení akvária'}},
 'switch.air_pump':{state:'off',attributes:{friendly_name:'Vzduchování'}},
 'light.hall':{state:'off',attributes:{friendly_name:'Světla v chodbě'}},
 'light.porch':{state:'on',attributes:{friendly_name:'Světlo u dveří'}},
 'switch.workshop':{state:'off',attributes:{friendly_name:'Zásuvka v dílně'}},
 'fan.bathroom':{state:'unavailable',attributes:{friendly_name:'Ventilátor'}},
 'cover.shades':{state:'closed',attributes:{friendly_name:'Rolety'}},
 'light.0x00158d000000a1b2':{state:'off',attributes:{friendly_name:'Obývák · stojací lampa'}},
 'sun.sun':{state:'above_horizon',attributes:{next_rising:'2030-06-17T02:52:00Z',next_setting:'2030-06-17T19:14:00Z'}},
};
try{Object.assign(states,JSON.parse(localStorage.getItem('workflow-timers-demo-helpers') || '{}'));}catch{}
// Optional large fictional inventory for checking selection and search behavior.
if(new URLSearchParams(location.search).has('many')){
 for(let i=1;i<=400;i++)states['light.0x'+(0x100000+i).toString(16)]={state:'off',attributes:{friendly_name:'Zkušební světlo '+i}};
}
function plan(name,ids,on,off,days=DAYS,enabled=true){const p=buildSchedule({name,days,date:'',on,off,targets:ids.map(id=>({id,on:{},off:{}}))});const id=crypto.randomUUID();return {...p,schedule_id:id,entity_id:'switch.schedule_'+id,enabled,timestamps:[]};}
const at=time=>({mode:'time',time,offset:0});
const seed=()=>[
 plan('Akvárium · ranní světlo',['light.aquarium'],at('07:00'),at('09:00')),
 plan('Akvárium · vzduchování',['switch.air_pump'],at('12:00'),at('12:15')),
 plan('Chodba · večerní světla',['light.hall','light.porch'],{mode:'sunset',offset:-20,time:'18:00'},at('22:30')),
 plan('Dílna · pracovní ráno',['switch.workshop'],at('06:00'),at('08:15'),DAYS.slice(0,5),false),
 plan('Koupelna · odvětrání',['fan.bathroom'],at('18:00'),at('18:30')),
 plan('Rolety · víkend',['cover.shades'],at('08:30'),{mode:'sunset',offset:15,time:'19:00'},DAYS.slice(5)),
];
import { orderedGroups } from '../www/workflow-timers/organizer.js?v=1.2.3';
let schedules, savedLayout=[], devices={};
try { devices=JSON.parse(localStorage.getItem('workflow-timers-demo-devices')||'{}'); } catch {}
try { savedLayout=JSON.parse(localStorage.getItem('workflow-timers-demo-layout')||'[]'); } catch {}
const layout=()=>orderedGroups(schedules,savedLayout).map(([name,items])=>({name,ids:items.map(s=>s.schedule_id)}));
try{schedules=JSON.parse(localStorage.getItem('workflow-timers-demo'));}catch{}
if(!Array.isArray(schedules)){schedules=seed();schedules[1].tags.push(SKIP+localDate('Europe/Prague'));}
const listeners=new Set();
function save(){localStorage.setItem('workflow-timers-demo',JSON.stringify(schedules));listeners.forEach(fn=>fn());}
const hass={language:navigator.language,states,config:{time_zone:'Europe/Prague'},user:{is_admin:true},connection:{subscribeEvents:async fn=>{listeners.add(fn);return ()=>listeners.delete(fn);}},
 async callWS(msg){
   if(msg.type==='input_boolean/create'){
     const base=msg.name.normalize('NFD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^a-z0-9]+/g,'_').replace(/^_|_$/g,'') || 'prepinac';
     let id=base,n=2;while(states['input_boolean.'+id])id=base+'_'+n++;
     states['input_boolean.'+id]={state:'off',attributes:{friendly_name:msg.name}};
     localStorage.setItem('workflow-timers-demo-helpers',JSON.stringify(Object.fromEntries(Object.entries(states).filter(([id])=>id.startsWith('input_boolean.')))));
     return {id,name:msg.name};
   }
   if(msg.type==='config/entity_registry/list')return Object.keys(states).filter(id=>id.startsWith('input_boolean.')).map(id=>({platform:'input_boolean',unique_id:id.split('.')[1],entity_id:id}));
   if(msg.type==='scheduler/workflow_info')return {devices:{...devices},layout:layout(),version:'1.2.3',today:localDate('Europe/Prague'),time_zone:'Europe/Prague'};
   if(msg.type==='scheduler/workflow_usage')return {'light.aquarium':2,'switch.air_pump':1,'light.hall':3};
   if(msg.type==='scheduler/workflow_device'){
     const next={...devices,[msg.entity_id]:msg.include};
     localStorage.setItem('workflow-timers-demo-devices',JSON.stringify(next));
     devices=next;
     listeners.forEach(fn=>fn());
     return {...devices};
   }
   if(msg.type==='scheduler/workflow_layout'){
     if (JSON.stringify(layout())!==JSON.stringify(msg.before)) throw {code:'layout_conflict'};
     for (const {name,ids} of msg.layout) for (const id of ids) {
       const plan=schedules.find(s=>s.schedule_id===id);
       plan.tags=plan.tags.filter(tag=>!tag.startsWith(GROUP));
       if(name)plan.tags.push(GROUP+name);
     }
     savedLayout=structuredClone(msg.layout);
     localStorage.setItem('workflow-timers-demo-layout',JSON.stringify(savedLayout));
     save();return {success:true};
   }
   if(msg.type==='scheduler')return structuredClone(schedules);
   const s=schedules.find(s=>s.schedule_id===msg.schedule_id);
   if(msg.type==='scheduler/item')return structuredClone(s);
   if(msg.type==='scheduler/workflow_skip'){s.tags=s.tags.filter(t=>!t.startsWith(SKIP));if(msg.skip)s.tags.push(SKIP+localDate('Europe/Prague'));save();return {success:true};}
   throw Error('Unknown demo request');
 },
 async callService(domain,action,{entity_id}){
    const schedule=schedules.find(s=>s.entity_id===entity_id);
    if(schedule){schedule.enabled=action==='turn_on';save();return;}
    if(!states[entity_id]||!entity_id.startsWith(domain+'.'))throw Error('Unknown demo target');
    states[entity_id].state=({turn_on:'on',turn_off:'off',open_cover:'open',close_cover:'closed'})[action];
    listeners.forEach(fn=>fn());
 },
 async callApi(method,url,payload){
   if(url==='scheduler/add'){const id=crypto.randomUUID();schedules.push({...payload,schedule_id:id,entity_id:'switch.schedule_'+id,enabled:true,timestamps:[]});}
   else if(url==='scheduler/edit'){const i=schedules.findIndex(s=>s.schedule_id===payload.schedule_id);schedules[i]={...schedules[i],...payload};}
   else if(url==='scheduler/remove')schedules=schedules.filter(s=>s.schedule_id!==payload.schedule_id);
   else throw Error('Unknown demo endpoint');
   save();return {success:true};
 }
};
let card=document.querySelector('workflow-timers-card');
if(new URLSearchParams(location.search).has('panel')){const panel=document.createElement('workflow-timers-panel');card.replaceWith(panel);card=panel;}
card.setConfig({view_switcher:new URLSearchParams(location.search).get('switcher')});card.demoMode=true;card.hass=hass;
function translatePreview(){const cs=card.language==='cs';document.documentElement.lang=card.language;document.title=cs?'WorkFlow Časovače — interaktivní demo':'WorkFlow Timers — interactive demo';document.querySelector('#demo-notice').textContent=cs?'INTERAKTIVNÍ DEMO · Ukázková zařízení, žádné spojení s domácností. Změny se ukládají jen v tomto prohlížeči.':'INTERACTIVE DEMO · Fictional devices, no connection to a home. Changes are stored only in this browser.';document.querySelector('#reset').textContent=cs?'Obnovit ukázku':'Reset demo';}
card.addEventListener('workflow-language-changed',translatePreview);translatePreview();
document.querySelector('#reset').onclick=()=>{localStorage.removeItem('workflow-timers-demo-devices');localStorage.removeItem('workflow-timers-demo-layout');localStorage.removeItem('workflow-timers-demo');localStorage.removeItem('workflow-timers-demo-helpers');location.reload();};
