import {strings} from './strings.js';
import {drawActivity} from './activity.js';
import {rankedApps} from './ranking.js';
const $ = id => document.getElementById(id);
let lang = localStorage.getItem('memoryManagerLanguage') || (navigator.language.startsWith('cs') ? 'cs':'en');
if (!strings[lang]) lang = 'en';
let state, active, selectedTab='apps', loading=false, busy=false;
let measurements=new Map(), lastSample=null, sampleFailed=false, sampling=false;
const t = key => strings[lang][key] || strings[lang].internal;
function notice(id, msg) { $(id).textContent=msg; $(id).hidden=!msg; }
function format(bytes) {
  if (bytes == null) return t('omitted');
  const large = bytes >= 1024**3;
  return new Intl.NumberFormat(lang,{maximumFractionDigits:large ? 2 : 0}).format(bytes / 1024**(large?3:2)) + (large?' GiB':' MiB');
}
const limit = n => n == null ? t('default') : format(n*1024**2);
function configuredMiB(value) {
  const match = /^(\d+)([kmgt]?)(?:i?b)?$/i.exec(value || '');
  if (!match) return null;
  return Number(match[1]) * ({'':1, k:1024, m:1024**2, g:1024**3, t:1024**4}[match[2].toLowerCase()]) / 1024**2;
}
async function request(path,data) {
  const options = data === undefined ? {} : { method:'POST',headers:{'Content-Type':'application/json','X-Manager-Request':'1'},body:JSON.stringify(data) };
  const res = await fetch('./api/' + path,{...options,cache:'no-store'});
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || 'unavailable');
  }
  return res.json();
}
function render() {
  $('lang').value=lang; document.documentElement.lang=lang; document.title=t('title');
  document.querySelectorAll('[data-i]').forEach(el => {el.textContent=t(el.dataset.i);});
  $('filter').placeholder=t('find'); $('filter').setAttribute('aria-label',t('find')); $('close').setAttribute('aria-label',t('closed'));
  document.querySelectorAll('[data-tab]').forEach(el => {
    const current=selectedTab===el.dataset.tab;
    el.setAttribute('aria-current',current?'page':'false'); $(el.dataset.tab).hidden=!current;
  });
  if (!state) return;
  $('ram').textContent=format(state.host.available)+' / '+format(state.host.ram);
  $('swap').textContent=format(state.host.swapUsed)+' / '+format(state.host.swap);
  const target=configuredMiB(state.configured);
  const pendingBoot = target !== null && Math.abs(state.host.swap / 1024**2 - target) >= 1;
  document.querySelector('[data-i="hostTarget"]').textContent=t(pendingBoot ? 'afterRestart':'hostTarget');
  $('configured').textContent=state.configured===null?t('omitted'):target===null?t('automatic'):limit(target);
  drawActivity(state.activity,lang,t);
  $('hostForm').querySelector('button').disabled=busy || !state.writable;
  if (document.activeElement!==$('size') && !$('size').dataset.dirty) $('size').value=target ?? Math.round(state.host.swap / 1024**2);
  notice('setup',state.writable?'':t('setup')+' '+(state.user || '—'));
  const term=$('filter').value.toLocaleLowerCase();
  const timestamp=lastSample ? new Date(lastSample.sampledAt).toLocaleTimeString(lang) : '';
  const measured=timestamp ? t('ramSample')+' '+timestamp : '';
  $('sampleTime').textContent=sampleFailed ? [t('sampleFailed'),measured].filter(Boolean).join(' ') : measured || t('readingApps');
  $('sampleTime').title=lastSample
    ? t('sampleDuration')+' '+lastSample.durationMs+' ms · '+t('managerCpu')+' '+lastSample.managerCpuMs+' ms' : '';
  const focusedSlug = $('rows').contains(document.activeElement) ? document.activeElement.dataset.slug : null;
  const frag=document.createDocumentFragment();
  const visible = state.apps.filter(app => (!$('managedOnly').checked || app.rule)
    && (app.name+' '+app.slug).toLocaleLowerCase().includes(term));
  for (const {app,used,limit:cap,ratio} of rankedApps(visible,measurements,$('sort').value)) {
    const row=document.createElement('tr');
    const status=app.rule ? (app.error || app.rule.ram!==app.actual?.ram || app.rule.swap!==app.actual?.swap ? t('pending'):t('managed')) : t('none');
    row.insertCell().textContent=app.name;
    const cell=row.insertCell();
    cell.className='memory-cell';
    const amount=document.createElement('strong');
    amount.textContent=used!=null ? format(used) : ['created','exited','dead'].includes(app.state) ? t('stopped') : '—';
    cell.append(amount);
    if (ratio!==null) {
      const bar=document.createElement('progress');
      bar.max=1;bar.value=Math.min(ratio,1);bar.setAttribute('aria-hidden','true');
      const remaining=document.createElement('small');
      remaining.textContent=Math.round(ratio*100)+' % · '+format(Math.max(0,cap-used))+' '+t('headroom');
      cell.append(bar,remaining);
    }
    for (const val of [app.actual?limit(app.actual.ram):'—',app.actual?limit(app.actual.swap):'—',status]) {
      const col=row.insertCell(); col.textContent=val;
    }
    const button=document.createElement('button');button.textContent=t('edit');button.dataset.slug=app.slug;button.onclick=()=>openApp(app);row.insertCell().append(button);frag.append(row);
  }
  if (!frag.childNodes.length) {
    const tr=document.createElement('tr');tr.insertCell().textContent=state.dockerError?t('noDocker'):t('empty');tr.cells[0].colSpan=6;frag.append(tr);
  }
  $('rows').replaceChildren(frag);
  if (focusedSlug) $('rows').querySelector('[data-slug="'+CSS.escape(focusedSlug)+'"]')?.focus({preventScroll:true});
}
async function refreshMeasurements() {
  if (sampling || selectedTab!=='apps') return;
  sampling=true;
  try {
    const batch=await request('memory');
    measurements=new Map(batch.apps.map(app=>[app.slug,app]));
    lastSample=batch;sampleFailed=false;
  } catch {sampleFailed=true;}
  finally {sampling=false;render();}
}
async function refresh() {
  if (loading) return;
  loading=true;
  try {
    state=await request('state');render();
    if (!active && !state.dockerError) void refreshMeasurements();
    if (active) await refreshUsage(active);
  } catch(e) {
    if (state) {state.activity={status:'unavailable',points:[]};drawActivity(state.activity,lang,t);}
    notice('status',t(e.message));
  } finally {loading=false;}
}
async function openApp(app) {
  active=app.slug; $('appName').textContent=app.name;
  $('appId').textContent=app.slug;
  $('appRam').value=app.rule?.ram ?? app.actual?.ram ?? '';
  $('appSwap').value=app.rule?.swap ?? app.actual?.swap ?? '';
  $('saveRule').disabled=!state.writable || app.state==='absent';$('forget').hidden=!app.rule || !state.writable;
  notice('ruleError',app.error?t(app.error):'');$('usage').textContent='';
  $('detail').showModal();
  await refreshUsage(app.slug);
}
async function refreshUsage(slug) {
  try {
    const live=await request('usage/'+slug);
    if (active!==slug) return;
    const app = state.apps.find(item=>item.slug===slug);
    $('usage').textContent=t('usage')+' · '+format(live.usage)+' / '+format(live.swap)
      +(live.inactiveFile==null ? '' : ' · '+t('inactiveFile')+' '+format(live.inactiveFile))
      +(app?.oom?' · '+t('lastOom'):'');
  } catch { if(active===slug) $('usage').textContent=t('usage')+' · '+t('omitted'); }
}
async function act(action, dialog=false) {
  if (busy) return;
  busy=true;
  try {
    await action();
    if (dialog) $('detail').close();
    delete $('size').dataset.dirty;
    notice('status',t('saved'));await refresh();
  } catch(e) {notice(dialog?'ruleError':'status',t(e.message));}
  finally {busy=false;render();}
}
$('detail').addEventListener('close',()=>{active=null;});
$('close').onclick=()=>$('detail').close();
$('lang').onchange=()=>{lang=$('lang').value;localStorage.setItem('memoryManagerLanguage',lang);render();};
$('filter').oninput=render; $('size').oninput=()=>{$('size').dataset.dirty='1';};
const savedSort=localStorage.getItem('memoryManagerSort');
$('sort').value=['name','ratio','used'].includes(savedSort) ? savedSort : 'used';
$('sort').onchange=()=>{localStorage.setItem('memoryManagerSort',$('sort').value);render();};
$('managedOnly').checked=localStorage.getItem('memoryManagerRulesOnly')==='true';
$('managedOnly').onchange=()=>{
  localStorage.setItem('memoryManagerRulesOnly',String($('managedOnly').checked));render();
};
new ResizeObserver(()=>{if(state) drawActivity(state.activity,lang,t);}).observe($('swapChart'));
document.addEventListener('visibilitychange',()=>{if(!document.hidden && !busy)void refresh();});
document.querySelectorAll('[data-tab]').forEach(el => el.onclick=()=>{
  selectedTab=el.dataset.tab;render();
  if(selectedTab==='apps') void refreshMeasurements();
});
$('ruleForm').onsubmit=e=>{e.preventDefault();void act(()=>request('rule/'+active,{ram:$('appRam').valueAsNumber, swap:$('appSwap').valueAsNumber}),true);};
$('forget').onclick=()=>{if(confirm(t('forgetAsk')))void act(()=>request('forget/'+active,{}),true);};
$('hostForm').onsubmit=e=>{e.preventDefault();if(confirm(t('hostAsk')))void act(()=>request('host',{size:$('size').valueAsNumber}));};
render();void refresh();setInterval(()=>{if(!document.hidden && !busy)void refresh();},15000);
