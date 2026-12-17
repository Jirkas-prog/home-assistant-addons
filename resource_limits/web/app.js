import {strings} from './strings.js';
import {drawActivity} from './activity.js';
import {rankedApps} from './ranking.js';
import {readRoute} from './navigation.js';

const $ = id => document.getElementById(id);
// Ingress may run in a frame without persistent storage.
const preferences = new Map();
function preference(key) {
  if (preferences.has(key)) return preferences.get(key);
  try { return localStorage.getItem(key); } catch { return null; }
}
function remember(key, value) {
  preferences.set(key, value);
  try { localStorage.setItem(key, value); } catch { /* use the in-memory preference */ }
}
let lang = preference('memoryManagerLanguage');
if (lang !== 'en' && lang !== 'cs') lang = navigator.language.startsWith('cs') ? 'cs' : 'en';
let state, route = readRoute(location.hash);
let refreshTask = null, busy = false, sampling = false, sampleFailed = false;
let measurements = new Map(), lastSample = null;
let editorSlug = null, live = null, ruleMessage = '', statusMessage = '', connectionError = '';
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

function currentApp() {
  return state?.apps.find(app => app.slug === route.slug);
}

function renderNavigation() {
  const {section,view,list,slug} = route;
  $('branches').hidden = section === 'dashboard';
  $('branchTitle').textContent = t(section === 'settings' ? 'settings' : 'apps');
  const preferred = preference('memoryManagerRulesOnly') === 'true' ? 'rules' : 'all';
  $('appsTab').hash = '#apps/'+(list || preferred);
  for (const link of document.querySelectorAll('[data-section]')) {
    if (link.dataset.section === section) link.setAttribute('aria-current',view === 'dashboard' ? 'page' : 'location');
    else link.removeAttribute('aria-current');
  }
  for (const page of document.querySelectorAll('[data-view]')) page.hidden = page.id !== view;
  const parentHash = section === 'apps' ? '#apps/'+list : '#settings/'+(view === 'host' ? 'swap' : 'general');
  for (const item of document.querySelectorAll('[data-branch]')) {
    item.hidden = item.dataset.branch !== section;
    const link = item.firstElementChild;
    const current = !item.hidden && link.hash === parentHash;
    link.classList.toggle('ancestor',current && !!slug);
    if (current && !slug) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
    const child = item.querySelector('ul');
    if (!current || !slug) { child?.remove(); continue; }
    let leaf = child?.querySelector('a');
    if (!leaf) {
      const ul=document.createElement('ul'), li=document.createElement('li');
      leaf=document.createElement('a'); leaf.setAttribute('aria-current','page');
      li.append(leaf); ul.append(li); item.append(ul);
    }
    leaf.href=parentHash+'/'+slug; leaf.textContent=currentApp()?.name || slug;
  }
  const title = view === 'detail' ? (currentApp()?.name || slug)
    : view === 'apps' ? t(list === 'rules' ? 'savedRules' : 'allApps') : t(view);
  $('pageTitle').textContent=title;
  document.title=title+' · '+t('title');
  if (slug) $('backList').hash=parentHash;
}

function renderDashboard() {
  const {available,ram,swapUsed,swap} = state.host;
  for (const [prefix,usage,total,label] of [['ram',available,ram,'availableRam'],['swap',swapUsed,swap,'usedSwap']]) {
    $(prefix).textContent=format(usage);
    $(prefix+'Total').textContent=t('ofTotal')+' '+format(total);
    const meter=$(prefix+'Meter');
    meter.hidden=!total;
    meter.value=total ? usage/total : 0;
    meter.setAttribute('aria-label',t(label));
    meter.setAttribute('aria-valuetext',format(usage)+' '+t('ofTotal')+' '+format(total));
  }
  drawActivity(state.activity,lang,t);
}

function ruleStatus(app) {
  if (!app.rule) return t('noRule');
  const pending=app.error || app.rule.ram!==app.actual?.ram || app.rule.swap!==app.actual?.swap;
  return t(pending ? 'pending' : 'managed');
}

function renderList() {
  const term=$('filter').value.toLocaleLowerCase();
  const measured=lastSample ? t('ramSample')+' '+new Date(lastSample.sampledAt).toLocaleTimeString(lang) : '';
  $('sampleTime').textContent=sampleFailed ? [t('sampleFailed'),measured].filter(Boolean).join(' ') : measured || t('readingApps');
  $('sampleTime').hidden=state.dockerError;
  $('sampleTime').title=lastSample
    ? t('sampleDuration')+' '+lastSample.durationMs+' ms · '+t('managerCpu')+' '+lastSample.managerCpuMs+' ms' : '';
  const focusedSlug = $('rows').contains(document.activeElement) ? document.activeElement.dataset.slug : null;
  const frag=document.createDocumentFragment();
  const visible = state.apps.filter(app => (route.list!=='rules' || app.rule)
    && (app.name+' '+app.slug).toLocaleLowerCase().includes(term));
  for (const {app,used,limit:cap,ratio} of rankedApps(visible,measurements,$('sort').value)) {
    const row=document.createElement('tr');
    const name=row.insertCell();
    const link=document.createElement('a');
    link.textContent=app.name; link.href='#apps/'+route.list+'/'+app.slug; link.dataset.slug=app.slug;
    name.append(link);
    if (app.rule) {
      const badge=document.createElement('small'); badge.textContent=t('rule')+' · '+ruleStatus(app); name.append(badge);
    }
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
    for (const key of ['ram','swap']) {
      const col=row.insertCell(); col.className='extra'; col.textContent=app.actual ? limit(app.actual[key]) : '—';
    }
    frag.append(row);
  }
  if (!frag.childNodes.length) {
    const tr=document.createElement('tr'), cell=tr.insertCell();
    cell.textContent=state.dockerError?t('noDocker'):t('empty'); cell.colSpan=4; frag.append(tr);
  }
  $('rows').replaceChildren(frag);
  if (focusedSlug) $('rows').querySelector('[data-slug="'+CSS.escape(focusedSlug)+'"]')?.focus({preventScroll:true});
}

function renderDetail() {
  const app=currentApp();
  $('detailBody').hidden=!app;
  notice('missing',app ? '' : t(state?.dockerError ? 'noDocker' : state ? 'missing' : 'loading'));
  if (!app) return;
  if (editorSlug!==app.slug) {
    editorSlug=app.slug;
    $('appRam').value=app.rule?.ram ?? app.actual?.ram ?? '';
    $('appSwap').value=app.rule?.swap ?? app.actual?.swap ?? '';
  }
  $('appId').textContent=app.slug;
  $('usageRam').textContent=live ? format(live.usage) : '—';
  $('usageSwap').textContent=live ? format(live.swap) : '—';
  $('cacheRow').hidden=live?.inactiveFile==null;
  $('cache').textContent=format(live?.inactiveFile);
  $('oom').hidden=!app.oom;
  $('actualLimits').textContent=app.actual ? limit(app.actual.ram)+' / '+limit(app.actual.swap) : t('omitted');
  $('policyStatus').textContent=ruleStatus(app);
  const editable=state.writable && app.state!=='absent' && !busy;
  for (const id of ['saveRule','appRam','appSwap']) $(id).disabled=!editable;
  $('forget').hidden=!app.rule || !state.writable;
  $('forget').disabled=busy;
  const error=ruleMessage || app.error;
  notice('ruleError',error ? t(error) : '');
}

function renderHost() {
  const target=configuredMiB(state.configured);
  const pending=target!==null && Math.abs(state.host.swap/1024**2-target)>=1;
  $('activeSwap').textContent=format(state.host.swap);
  $('targetLabel').textContent=t(pending ? 'afterRestart':'hostTarget');
  $('configured').textContent=state.configured===null ? t('omitted') : target===null ? t('automatic') : limit(target);
  $('hostForm').querySelector('button').disabled=busy || !state.writable;
  $('size').disabled=busy || !state.writable;
  if (document.activeElement!==$('size') && !$('size').dataset.dirty) $('size').value=target ?? Math.round(state.host.swap/1024**2);
}

function render() {
  document.documentElement.lang=lang;
  $('lang').value=lang;
  document.querySelectorAll('[data-i]').forEach(el => {el.textContent=t(el.dataset.i);});
  document.querySelectorAll('[data-aria]').forEach(el => el.setAttribute('aria-label',t(el.dataset.aria)));
  renderNavigation();
  const message=connectionError || statusMessage;
  notice('status',message ? t(message) : '');
  $('readonly').hidden=!state || state.writable || !['host','detail'].includes(route.view);
  if (route.view==='detail') {renderDetail(); return;}
  if (!state) return;
  switch (route.view) {
    case 'dashboard': renderDashboard(); break;
    case 'apps': renderList(); break;
    case 'general': $('accessMode').textContent=state.writable ? t('canEdit') : t('setup')+' '+(state.user || '—'); break;
    case 'host': renderHost(); break;
  }
}

async function refreshMeasurements() {
  if (sampling || state?.dockerError) return;
  sampling=true;
  try {
    const batch=await request('memory');
    measurements=new Map(batch.apps.map(app=>[app.slug,app]));
    lastSample=batch; sampleFailed=false;
  } catch {sampleFailed=true;}
  finally {sampling=false; if (route.view==='apps' && state) renderList();}
}
let detailRequest=0;
async function refreshUsage(slug) {
  const id=++detailRequest;
  let reading;
  try {reading=await request('usage/'+slug);}
  catch {reading={usage:null,swap:null};}
  if (route.slug!==slug || id!==detailRequest) return;
  live=reading; renderDetail();
}
function refreshView() {
  if (!state) return;
  if (route.view==='apps') void refreshMeasurements();
  if (route.view==='detail' && currentApp()) void refreshUsage(route.slug);
}
async function loadState() {
  try {state=await request('state'); connectionError=''; render(); refreshView();}
  catch(e) {
    connectionError=e.message;
    if (state) state.activity={status:'unavailable',points:[]};
    render();
  }
}
function refresh() {
  if (!refreshTask) refreshTask=loadState().finally(()=>{refreshTask=null;});
  return refreshTask;
}
async function act(action, appSlug) {
  if (busy) return;
  busy=true; ruleMessage=''; statusMessage=''; render();
  try {
    await action();
    await refreshTask;
    if (appSlug && route.slug===appSlug) editorSlug=null;
    if (!appSlug) delete $('size').dataset.dirty;
    statusMessage='saved';
    await refresh();
  } catch(e) {
    if (appSlug && appSlug===route.slug) ruleMessage=e.message;
    else statusMessage=e.message;
  } finally {busy=false; render();}
}

window.addEventListener('hashchange',()=>{
  route=readRoute(location.hash);
  if (route.section==='apps') remember('memoryManagerRulesOnly',String(route.list==='rules'));
  editorSlug=null; live=null; ruleMessage=''; statusMessage='';
  render(); refreshView();
  $('pageTitle').focus({preventScroll:true});
  window.scrollTo(0,0);
});
$('lang').onchange=()=>{
  lang=$('lang').value;
  remember('memoryManagerLanguage',lang);
  render();
};
$('filter').oninput=()=>{if (state) renderList();};
$('size').oninput=()=>{$('size').dataset.dirty='1';};
const savedSort=preference('memoryManagerSort');
$('sort').value=['name','ratio','used'].includes(savedSort) ? savedSort : 'used';
$('sort').onchange=()=>{remember('memoryManagerSort',$('sort').value); if (state) renderList();};
new ResizeObserver(()=>{if (state && route.view==='dashboard') drawActivity(state.activity,lang,t);}).observe($('swapChart'));
document.addEventListener('visibilitychange',()=>{if(!document.hidden && !busy)void refresh();});
$('ruleForm').onsubmit=e=>{
  e.preventDefault();
  const slug=route.slug, ram=$('appRam').valueAsNumber, swap=$('appSwap').valueAsNumber;
  void act(()=>request('rule/'+slug,{ram,swap}),slug);
};
$('forget').onclick=()=>{
  const slug=route.slug;
  if(confirm(t('forgetAsk')))void act(()=>request('forget/'+slug,{}),slug);
};
$('hostForm').onsubmit=e=>{
  e.preventDefault();
  const size=$('size').valueAsNumber;
  if(confirm(t('hostAsk')))void act(()=>request('host',{size}));
};
render();
void refresh();
setInterval(()=>{if(!document.hidden && !busy)void refresh();},15000);
