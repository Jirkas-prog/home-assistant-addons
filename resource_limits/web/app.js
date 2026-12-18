import {strings} from './strings.js';
import {drawActivity, drawUtilization} from './activity.js';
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
  try { localStorage.setItem(key, value); return true; } catch { return false; }
}
let languageSetting = preference('memoryManagerLanguage');
if (!['cs','en'].includes(languageSetting)) languageSetting='auto';
const resolveLanguage = () => languageSetting==='auto'
  ? (/^cs(?:-|$)/i.test(navigator.language) ? 'cs' : 'en') : languageSetting;
let lang=resolveLanguage(), langMessage='';
let state, route = readRoute(location.hash);
let refreshTask = null, busy = false, sampling = false, sampleFailed = false;
let measurements = new Map(), lastSample = null;
let editorSlug = null, live = null, ruleMessage = '', statusMessage = '', connectionError = '';
const t = key => Object.hasOwn(strings[lang],key) ? strings[lang][key] : strings[lang].internal;
const canWrite = () => Boolean(state?.writable && !busy && !connectionError);
const errorKey = e => e instanceof TypeError || e instanceof SyntaxError ? 'unavailable' : e.message;

const glyphs = {
  arrow:'M3 12h17m-6-6 6 6-6 6',
  check:'m4 12 5 5L20 6',
  server:'M3 4h18v6H3zM3 14h18v6H3zM6 7h1m-1 10h1',
  shield:'M12 2 3 6v5c0 6 4 9 9 11 5-2 9-5 9-11V6z M8 12l3 3 5-6',
  dashboard:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  apps:'M3 4h18v13H3z M12 17v4 M7 21h10',
  settings:'M3 6h3m4 0h11 M3 12h11m4 0h3 M3 18h6m4 0h8 M6 4h4v4H6z M14 10h4v4h-4z M9 16h4v4H9z',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9a3 3 0 1 1 4 2.8c-1 .4-1 1-1 2.2 M12 17v.2',
  menu:'M3 6h18 M3 12h18 M3 18h18',
  language:'M2 5h12 M8 2v3 M12 5Q10 13 3 16 M5 9q2 4 6 6 M12 21l5-12 5 12 M14 17h6',
  search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0 M16 16l5 5',
  lock:'M5 10h14v11H5z M8 10V7a4 4 0 1 1 8 0v3 M12 15v2',
  memory:'M3 5h18v13H3z M6 18v2 M10 18v2 M14 18v2 M18 18v2 M7 9v5 M12 9v5 M17 9v5',
  swap:'M3 8h17l-5-5 M21 16H4l5 5',
  rules:'M3 6l2 2 4-5 M12 6h9 M3 16l2 2 4-5 M12 16h9',
  refresh:'M20 5v6h-6 M4 19v-6h6 M20 11a8 8 0 0 0-15-3 M4 13a8 8 0 0 0 15 3',
  next:'m9 6 6 6-6 6', down:'m6 9 6 6 6-6', close:'M6 6l12 12 M6 18 18 6',
  back:'M21 12H3l6-6 M3 12l6 6', activity:'M2 12h5l3-9 4 18 3-9h5'
};
function icon(key) {
  const ns='http://www.w3.org/2000/svg';
  const svg=document.createElementNS(ns,'svg'), path=document.createElementNS(ns,'path');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  path.setAttribute('d',glyphs[key]);
  svg.append(path);
  return svg;
}
function element(tag, cls, text) {
  const el=document.createElement(tag);
  if (cls) el.className=cls;
  if (text!=null) el.textContent=text;
  return el;
}
function translated(tag,key) {
  const el=element(tag);
  el.dataset.i=key;
  return el;
}
for (const [prefix,glyph] of [['start','settings'],['rule','rules'],['graph','activity'],['history','memory'],['issues','help']]) {
  const fold=element('details','fold'), summary=element('summary');
  const label=element('span','grow'), arrow=element('span'), body=element('div','inside');
  label.append(translated('strong',prefix+'Help'),translated('small',prefix+'Lead'));
  arrow.append(icon('down'));
  summary.append(icon(glyph),label,arrow);
  body.append(translated('p',prefix+'Body'),translated('p',prefix+'More'));
  fold.append(summary,body);
  $('help').append(fold);
}
document.querySelectorAll('[data-icon]').forEach(el => el.prepend(icon(el.dataset.icon)));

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

// Preserve the current list under an editor opened from a row.
let originPage=null;
let filterChoice='all';
const chartMinutes={};
let fetchedMinutes=0;
function renderNavigation() {
  const {view,list,slug}=originPage || route;
  const active=view==='apps' || view==='detail' ? list : view;
  for (const link of document.querySelectorAll('[data-section]')) {
    if (link.dataset.section===active) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  for (const page of document.querySelectorAll('[data-view]')) {
    page.hidden=page.id!==view && !(originPage && page.id==='detail');
  }
  const title=view==='detail' ? currentApp()?.name || slug
    : view==='apps' ? t(list==='rules'?'savedRules':'allApps')
    : t(view==='dashboard'?'overview':view);
  $('pageTitle').textContent=title;
  $('modalName').textContent=currentApp()?.name || route.slug || '';
  document.title=(originPage ? $('modalName').textContent : title)+' · '+t('title');
  const explanations={apps:list==='rules'?'rulesInfo':'appsInfo',
    general:'settingsInfo',host:'swapIntro',help:'helpIntro'};
  $('subtitle').hidden=view==='dashboard';
  $('subtitle').textContent=slug ? (currentApp() ? ruleStatus(currentApp()) : '') :
    explanations[view] ? t(explanations[view]) : '';
  $('backList').hidden=Boolean(originPage);
  if (slug) $('backList').hash='#apps/'+list;
  $('dashboardLink').hidden=view!=='dashboard';
  $('refresh').hidden=['general','help'].includes(view) && !connectionError;
  $('listFilters').hidden=list==='rules';
  $('ruleBadge').textContent=!state || state.dockerError ? '—' : state.apps.filter(a=>a.rule).length;
}

function prepareChart(kind) {
  const key='memoryManager.'+kind+'Minutes';
  const stored=Number(preference(key));
  const buttons=$(kind+'Range').querySelectorAll('button');
  function select(minutes) {
    chartMinutes[kind]=minutes;
    buttons.forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.window)===minutes)));
  }
  select([10,60,360].includes(stored)?stored:10);
  for(const button of buttons) button.onclick=()=>{
    const minutes=Number(button.dataset.window);
    if(minutes===chartMinutes[kind]) return;
    select(minutes);
    remember(key,String(minutes));
    if(state) drawCharts();
    if(!state || connectionError || wantedWindow()>fetchedMinutes) void refresh();
  };
}
prepareChart('memory');
prepareChart('activity');
function wantedWindow() {
  return (originPage || route).view==='dashboard' ? Math.max(chartMinutes.memory,chartMinutes.activity) : 10;
}
function chartData(source,minutes) {
  const windowMs=minutes*60000;
  return {...source,windowMs,points:(source?.points || []).filter(p=>p.ageMs<=windowMs)};
}
function drawCharts(){
  if(!state || $('dashboard').hidden) return;
  drawUtilization(chartData(state.utilization,chartMinutes.memory),lang,t);
  drawActivity(chartData(state.activity,chartMinutes.activity),lang,t);
  for(const kind of ['memory','activity']) {
    $(kind+'Range').setAttribute('aria-busy',String(!connectionError && chartMinutes[kind]>fetchedMinutes));
  }
}

function renderDashboard() {
  const {available,ram,swapUsed,swap}=state.host || {};
  const used=ram!=null && available!=null ? Math.max(0,ram-available) : null;
  for (const [prefix,usage,total,label] of [['ram',used,ram,'usedRam'],['swap',swapUsed,swap,'usedSwap']]) {
    const known=usage!=null && total>0;
    const meter=$(prefix+'Meter');
    $(prefix).textContent=known ? format(usage) : '—';
    $(prefix+'Total').textContent=known ? '/ '+format(total) : '';
    meter.hidden=!known;
    meter.value=known ? Math.min(1,usage/total) : 0;
    meter.setAttribute('aria-label',t(label));
    meter.setAttribute('aria-valuetext',format(usage)+' '+t('ofTotal')+' '+format(total));
    $(prefix+'Free').textContent=known ? format(Math.max(0,total-usage))+' '+t('available') :
      t(prefix==='swap' && total===0 ? 'disabledSwap' : 'omitted');
    $(prefix+'Percent').textContent=known ? Math.round(meter.value*100)+' %' : '';
  }
  drawCharts();
  const rules=state.apps.filter(a=>a.rule);
  const waiting=rules.filter(pending).length;
  $('ruleCount').textContent=$('ruleBadge').textContent=state.dockerError ? '—' : rules.length;
  $('ruleTotal').textContent=state.dockerError ? '' : '/ '+state.apps.length;
  const summary=$('ruleState');
  summary.className='ruleState '+(state.dockerError || waiting ? 'warn' : rules.length ? 'ok' : '');
  summary.replaceChildren(icon(waiting||state.dockerError?'activity':rules.length?'check':'rules'),
    state.dockerError ? t('omitted') : !rules.length ? t('noRule')
      : waiting ? t('pendingCount')+' · '+waiting : t('allApplied'));
  renderTop();
}

function appLink(app,list) {
  const link=element('a','app-link'), badge=element('span','app-badge');
  const hash=Array.from(app.slug).reduce((h,ch)=>(h*31+ch.codePointAt(0))>>>0,0);
  badge.classList.add('tone-'+(hash%6));
  badge.textContent=Array.from(app.name || app.slug)[0]?.toLocaleUpperCase(lang);
  badge.setAttribute('aria-hidden','true');
  link.href='#apps/'+list+'/'+app.slug;
  link.dataset.slug=app.slug;
  link.append(badge,element('span','',app.name || app.slug));
  return link;
}
function memoryAmount(cell,used,ratio) {
  const box=element('div','ram-amount');
  box.append(element('strong','',format(used)));
  if (ratio!==null) {
    const bar=element('progress');
    bar.max=1;bar.value=Math.min(ratio,1);
    bar.setAttribute('aria-label',t('ramLimit'));
    bar.setAttribute('aria-valuetext',Math.round(ratio*100)+' %');
    if(ratio>=.9)bar.classList.add('high');
    box.append(bar);
  }
  cell.append(box);
}
function renderTop(){
  const target=$('topRows');
  const focus=target.contains(document.activeElement)?document.activeElement.dataset.slug:null;
  const data=rankedApps(state.apps,measurements,'used').filter(r=>r.used!=null).slice(0,4);
  $('topCount').textContent=data.length;
  $('topCount').hidden=!data.length;
  const frag=document.createDocumentFragment();
  for(const {app,used,ratio} of data) {
    const row=element('tr');
    row.insertCell().append(appLink(app,'all'));
    memoryAmount(row.insertCell(),used,ratio);
    // rankedApps has already rejected measurements from replaced containers.
    const swap=measurements.get(app.slug)?.swap;
    for(const text of [app.actual?limit(app.actual.ram):'—',swap==null?'—':format(swap)]) {
      const col=row.insertCell(); col.className='extra';col.textContent=text;
    }
    const status=row.insertCell();status.className='extra';
    if(app.rule) {
      const waiting=pending(app);
      const badge=element('span','state '+(waiting?'warn':'ok'));
      badge.append(icon(waiting?'activity':'check'),ruleStatus(app));status.append(badge);
    } else status.textContent='—';
    const chevron=row.insertCell();chevron.className='end';chevron.append(icon('next'));
    frag.append(row);
  }
  if(!data.length) {
    const row=element('tr'), cell=row.insertCell();
    cell.colSpan=6;
    cell.textContent=t(state.dockerError?'noDocker':sampleFailed?'sampleFailed':lastSample?'empty':'readingApps');
    frag.append(row);
  }
  target.replaceChildren(frag);
  if(focus)target.querySelector('[data-slug="'+CSS.escape(focus)+'"]')?.focus({preventScroll:true});
  const time=lastSample?t('ramSample')+' '+new Date(lastSample.sampledAt).toLocaleTimeString(lang):'';
  notice('topTime',data.length ? (sampleFailed?t('sampleFailed')+' ':'')+time : '');
}

function pending(app) {
  return Boolean(app.error || app.rule.ram!==app.actual?.ram || app.rule.swap!==app.actual?.swap);
}

function ruleStatus(app) {
  if (!app.rule) return t('noRule');
  return t(pending(app) ? 'pending' : 'managed');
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
  const list=(originPage || route).list;
  for(const button of $('listFilters').querySelectorAll('button')) {
    button.setAttribute('aria-pressed',String(button.dataset.filter===filterChoice));
  }
  const visible = state.apps.filter(app => (list==='rules' ? app.rule :
    filterChoice==='all' || (filterChoice==='limits')===Boolean(app.actual?.ram))
    && (app.name+' '+app.slug).toLocaleLowerCase().includes(term));
  for (const {app,used,limit:cap,ratio} of rankedApps(visible,measurements,$('sort').value)) {
    const row=document.createElement('tr');
    const name=row.insertCell();
    name.append(appLink(app,list));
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
  $('appState').textContent=t(['running','restarting','paused','removing','absent'].includes(app.state) ? app.state : 'stopped');
  $('appState').className=app.state==='running' ? 'ok' : '';
  $('usageRam').textContent=live ? format(live.usage) : '—';
  $('usageSwap').textContent=live ? format(live.swap) : '—';
  $('cacheRow').hidden=live?.inactiveFile==null;
  $('cache').textContent=format(live?.inactiveFile);
  $('oom').hidden=!app.oom;
  $('actualLimits').textContent=app.actual ? limit(app.actual.ram)+' / '+limit(app.actual.swap) : t('omitted');
  $('policyStatus').textContent=ruleStatus(app);
  if (ruleMessage==='saved_pending' && app.rule && !pending(app)) ruleMessage='';
  const editable=canWrite() && !state.dockerError && !['absent','removing'].includes(app.state);
  for (const id of ['saveRule','appRam','appSwap']) $(id).disabled=!editable;
  for(const step of $('ruleForm').querySelectorAll('[data-step]'))step.disabled=!editable;
  renderCombined();
  $('forget').hidden=!app.rule || !state.writable;
  $('forget').disabled=!canWrite();
  const error=ruleMessage || app.error;
  notice('ruleError',error ? t(error) : '');
}

function renderHost() {
  const target=configuredMiB(state.configured);
  const swap=state.host?.swap;
  const pending=target!==null && swap!=null && Math.abs(swap/1024**2-target)>=1;
  $('activeSwap').textContent=format(swap);
  $('targetLabel').textContent=t(pending ? 'afterRestart':'hostTarget');
  $('configured').textContent=state.configured===null ? t('omitted') : target===null ? t('automatic') : limit(target);
  $('hostForm').querySelector('button').disabled=!canWrite();
  $('size').disabled=!canWrite();
  if (document.activeElement!==$('size') && !$('size').dataset.dirty) $('size').value=target ?? (swap==null ? '' : Math.round(swap/1024**2));
}

function render() {
  document.documentElement.lang=lang;
  $('lang').value=$('quickLang').value=languageSetting;
  $('shortLang').textContent=lang.toUpperCase();
  notice('langStatus',langMessage ? t(langMessage) : '');
  document.querySelectorAll('[data-i]').forEach(el => {el.textContent=t(el.dataset.i);});
  document.querySelectorAll('[data-aria]').forEach(el => {
    el.setAttribute('aria-label',t(el.dataset.aria));
    if(el.classList.contains('round'))el.title=t(el.dataset.aria);
  });
  document.querySelectorAll('[data-placeholder]').forEach(el=>{el.placeholder=t(el.dataset.placeholder);});
  renderNavigation();
  const failed=connectionError || state?.dockerError;
  $('connection').textContent=t(failed ? 'offline' : state ? 'online' : 'loading');
  $('online').className=failed ? 'warn' : state ? 'ok' : '';
  $('roleLabel').textContent=$('accessSummary').textContent=t(!state ? 'loading' : state.writable ? 'editor' : 'viewer');
  const message=connectionError || (busy ? 'saving' : statusMessage) || (!state && 'loading');
  notice('status',message ? t(message) : '');
  $('statusBox').hidden=!message;
  $('statusBox').classList.toggle('warn',Boolean(message && !['saving','loading','saved'].includes(message)));
  $('dismiss').hidden=Boolean(connectionError || busy || !state);
  $('readonly').hidden=!state || state.writable || !['host','detail'].includes(route.view);
  if (!canWrite() && $('dialog').open) $('dialog').close();
  if (route.view==='detail') {renderDetail(); if(!originPage)return;}
  if (!state) return;
  switch ((originPage || route).view) {
    case 'dashboard': renderDashboard(); break;
    case 'apps': renderList(); break;
    case 'general':
      $('accessMode').textContent=t(state.writable ? 'canEdit' : state.user ? 'setup' : 'deniedInfo');
      $('userId').textContent=state.writable ? '' : state.user || '';
      break;
    case 'host': renderHost(); break;
  }
}

async function refreshMeasurements() {
  if (sampling || state?.dockerError || document.hidden) return;
  if (lastSample && Date.now()-lastSample.sampledAt < 12_000 && Date.now()>=lastSample.sampledAt) return;
  sampling=true;
  try {
    const batch=await request('memory');
    measurements=new Map(batch.apps.map(app=>[app.slug,app]));
    lastSample=batch; sampleFailed=false;
  } catch {sampleFailed=true;}
  finally {
    sampling=false;
    if(state && route.view==='apps')renderList();
    if(state && route.view==='dashboard')renderTop();
  }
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
  if (['apps','dashboard'].includes(route.view)) void refreshMeasurements();
  if (route.view==='detail' && currentApp()) void refreshUsage(route.slug);
}
async function loadState() {
  // If a longer window was selected during a request, follow up once it finishes.
  // Never apply old network responses over newer ones.
  try {
    do {
      const minutes=wantedWindow();
      state=await request(minutes===10 ? 'state' : 'state?window='+minutes);
      const receivedAt=Date.now();
      for (const series of [state.activity,state.utilization]) {
        if (series) series.receivedAt=receivedAt;
      }
      fetchedMinutes=minutes;
    } while(wantedWindow()>fetchedMinutes);
    connectionError='';
    render();
    refreshView();
  }
  catch(e) {
    connectionError=errorKey(e);
    if (state) {
      state.activity={status:'unavailable',points:[]};
      state.utilization={status:'unavailable',points:[]};
    }
    render();
  }
}
function refresh() {
  if (!refreshTask) refreshTask=loadState().finally(()=>{refreshTask=null;});
  return refreshTask;
}
async function act(action, appSlug) {
  if (!canWrite()) return;
  busy=true; ruleMessage=''; statusMessage=''; render();
  try {
    await action();
    await refreshTask;
    if (appSlug && route.slug===appSlug) editorSlug=null;
    if (!appSlug) delete $('size').dataset.dirty;
    statusMessage='saved';
    await refresh();
  } catch(e) {
    if (appSlug && appSlug===route.slug) ruleMessage=errorKey(e);
    else statusMessage=errorKey(e);
    if (e.message==='saved_pending' || e.message==='denied') {
      await refreshTask;
      await refresh();
    }
  } finally {busy=false; render();}
}

window.addEventListener('hashchange',event=>{
  $('dialog').close();
  closeSearch();
  drawer(false);
  const next=readRoute(location.hash);
  const leaving=Boolean(originPage);
  const focused=route.slug;
  if (next.slug && ['apps','dashboard'].includes(route.view)) {
    originPage=route;
    originPage.hash=new URL(event.oldURL).hash || '#dashboard';
    $('appDialog').append($('statusBox'),$('readonly'),$('detail'));
  } else if (leaving) {
    $('appDialog').close();
    $('dashboard').before($('statusBox'),$('readonly'));
    $('general').before($('detail'));
    originPage=null;
  }
  route=next;
  if(route.view==='apps' && !leaving) {
    filterChoice='all';
    $('filter').value='';
    remember('memoryManagerRulesOnly',String(route.list==='rules'));
  }
  editorSlug=null; live=null; ruleMessage=''; statusMessage='';
  render();
  if(wantedWindow()>fetchedMinutes) void refresh();
  else refreshView();
  if(originPage) {
    $('appDialog').showModal();
    $('appDialog').scrollTop=0;
  } else if(leaving && focused) {
    const target=$(route.view==='dashboard'?'topRows':'rows');
    target.querySelector('[data-slug="'+CSS.escape(focused)+'"]')?.focus({preventScroll:true});
  } else {
    $('pageTitle').focus({preventScroll:true});
    window.scrollTo(0,0);
  }
});
for (const select of [$('lang'),$('quickLang')]) {
  select.onchange=()=>{
    languageSetting=select.value;
    lang=resolveLanguage();
    langMessage=remember('memoryManagerLanguage',languageSetting) ? 'languageSaved' : 'sessionOnly';
    render();
  };
}
window.addEventListener('languagechange',()=>{lang=resolveLanguage();render();});
$('dismiss').onclick=()=>{statusMessage='';render();};
$('refresh').onclick=async()=>{
  $('refresh').disabled=true;
  $('refresh').setAttribute('aria-busy','true');
  await refresh();
  $('refresh').disabled=false;
  $('refresh').removeAttribute('aria-busy');
};

function drawer(open) {
  $('sidebar').classList.toggle('open',open);
  $('menu').setAttribute('aria-expanded',String(open));
  $('main').inert=open;
  $('shade').hidden=!open;
  if (open) $('nav').querySelector('[aria-current]')?.focus();
}
$('menu').onclick=()=>drawer($('shade').hidden);
$('shade').onclick=()=>{drawer(false);$('menu').focus();};
$('sidebar').addEventListener('click',e=>{if(e.target.closest('a'))drawer(false);});
matchMedia('(max-width:820px)').addEventListener('change',()=>drawer(false));

const search=$('search'), matches=$('matches');
function closeSearch() {
  matches.hidden=true;
  search.value='';
}
function searchForTerm() {
  const clean=value=>value.normalize('NFD').replace(/\p{M}/gu,'').toLowerCase();
  const term=clean(search.value.trim());
  matches.hidden=!term;
  if (!term) return;
  const items=[
    ['dashboard','dashboard','dashboard'],['apps/all','allApps','apps'],['apps/rules','savedRules','rules'],
    ['settings/general','language','language'],['settings/general','access','lock'],
    ['settings/swap','host','swap'],['help','help','help']
  ].map(([path,label,glyph])=>({path,label:t(label),glyph}));
  for (const app of state?.apps || []) items.push({path:'apps/all/'+app.slug,label:app.name,slug:app.slug,glyph:'apps'});
  const results=items.filter(item=>clean(item.label+' '+(item.slug || '')).includes(term));
  matches.replaceChildren();
  for (const {path,label,glyph} of results) {
    const link=element('a','match');
    link.href='#'+path;
    link.append(icon(glyph),element('span','',label));
    matches.append(link);
  }
  if (!results.length) matches.append(element('p','note',t('nothing')));
}
search.onfocus=()=>drawer(false);
search.oninput=searchForTerm;
matches.onclick=e=>{if(e.target.closest('a'))closeSearch();};
document.addEventListener('focusin',e=>{if(!e.target.closest('.finder'))closeSearch();});
document.addEventListener('click',e=>{if(!e.target.closest('.finder'))closeSearch();});
document.addEventListener('keydown',e=>{
  if ($('dialog').open || $('appDialog').open) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase()==='k') {
    e.preventDefault();search.focus();search.select();
  }
  if (e.key==='Escape') {
    if (!matches.hidden) { e.preventDefault();closeSearch();search.focus(); }
    else if (!$('shade').hidden) $('shade').click();
    else if(e.target===search) search.blur();
  }
  if (matches.hidden || !e.target.closest('.finder')) return;
  if (e.key==='Enter' && e.target===search) matches.querySelector('a')?.click();
  if (['ArrowDown','ArrowUp'].includes(e.key)) {
    e.preventDefault();
    const entries=[search,...matches.querySelectorAll('a')];
    entries[(entries.indexOf(e.target)+(e.key==='ArrowDown'?1:-1)+entries.length)%entries.length].focus();
  }
});
$('filter').oninput=()=>{if (state) renderList();};
$('size').oninput=()=>{$('size').dataset.dirty='1';};
const savedSort=preference('memoryManagerSort');
$('sort').value=['name','ratio','used'].includes(savedSort) ? savedSort : 'used';
$('sort').onchange=()=>{remember('memoryManagerSort',$('sort').value); if (state) renderList();};
const resize=new ResizeObserver(drawCharts);
resize.observe($('swapChart'));
resize.observe($('memoryChart'));
document.addEventListener('visibilitychange',()=>{if(!document.hidden && !busy)void refresh();});
for(const body of [$('topRows'),$('rows')]) body.onclick=event=>{
  if(event.target.closest('a') || window.getSelection()?.toString())return;
  event.target.closest('tr')?.querySelector('a')?.click();
};
for(const button of $('listFilters').querySelectorAll('button'))button.onclick=()=>{
  filterChoice=button.dataset.filter;
  if(state)renderList();
};
function exitEditor() {
  if(originPage) location.hash=originPage.hash;
}
$('closeApp').onclick=exitEditor;
$('appDialog').oncancel=e=>{e.preventDefault();exitEditor();};
function renderCombined(){
  const {valueAsNumber:ram}=$('appRam'), {valueAsNumber:swap}=$('appSwap');
  $('combined').textContent=ram>=6 && swap>=0 && Number.isSafeInteger((ram+swap)*1024**2) ?
    limit(ram+swap) : '—';
}
$('ruleForm').oninput=renderCombined;
for(const button of $('ruleForm').querySelectorAll('[data-step]'))button.onclick=()=>{
  const field=button.parentElement.querySelector('input');
  field.value=Math.max(Number(field.min),Number(field.value)+Number(button.dataset.step));
  renderCombined();
};
function ask(title,target,question,action) {
  if (!canWrite()) return;
  $('dialogTitle').textContent=$('confirm').textContent=t(title);
  $('dialogTarget').textContent=target;
  $('question').textContent=question;
  $('confirm').onclick=()=>{ $('dialog').close(); action(); };
  $('dialog').showModal();
}
$('cancel').onclick=()=>$('dialog').close();
$('ruleForm').onsubmit=e=>{
  e.preventDefault();
  const slug=route.slug, ram=$('appRam').valueAsNumber, swap=$('appSwap').valueAsNumber;
  if ($('saveRule').disabled) return;
  if (!e.currentTarget.checkValidity() || !Number.isSafeInteger((ram+swap)*1024**2)) {
    ruleMessage='invalid'; renderDetail(); return;
  }
  void act(()=>request('rule/'+slug,{ram,swap}),slug);
};
$('forget').onclick=()=>{
  const slug=route.slug;
  ask('forget',currentApp().name,t('forgetAsk'),()=>void act(()=>request('forget/'+slug,{}),slug));
};
$('hostForm').onsubmit=e=>{
  e.preventDefault();
  const size=$('size').valueAsNumber;
  if (!e.currentTarget.checkValidity() || !Number.isSafeInteger(size*1024**2)) {
    statusMessage='invalid'; render(); return;
  }
  ask('save',size.toLocaleString(lang)+' MiB',t('hostAsk')+(size===0?' '+t('disableSwap'):''),
    ()=>void act(()=>request('host',{size})));
};

render();
void refresh();
setInterval(()=>{if(!document.hidden && !busy)void refresh();},15000);
