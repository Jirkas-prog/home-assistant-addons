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
for (const [prefix,glyph] of [['start','settings'],['rule','rules'],['graph','activity'],['issues','help']]) {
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

function renderNavigation() {
  const {section,view,list,slug} = route;
  const preferred = preference('memoryManagerRulesOnly') === 'true' ? 'rules' : 'all';
  $('appsTab').hash = '#apps/'+(list || preferred);
  for (const link of document.querySelectorAll('[data-section]')) {
    if (link.dataset.section === section) link.setAttribute('aria-current',['dashboard','help'].includes(view) ? 'page' : 'location');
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
  const explanations={dashboard:'overviewInfo',apps:list==='rules'?'rulesInfo':'appsInfo',
    general:'settingsInfo',host:'swapIntro',help:'helpIntro'};
  $('subtitle').textContent=slug ? (currentApp() ? ruleStatus(currentApp()) : '') : t(explanations[view]);
  if (slug) $('backList').hash=parentHash;
  $('dashboardLink').hidden=view!=='dashboard';
  $('refresh').hidden=['general','help'].includes(view) && !connectionError;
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
  const rules=state.apps.filter(a=>a.rule).sort((a,b)=>Number(pending(b))-Number(pending(a)));
  const waiting=rules.filter(pending).length;
  $('ruleCount').textContent=state.dockerError ? '—' : rules.length;
  $('ruleTotal').textContent=state.dockerError ? '' : t('ofTotal')+' '+state.apps.length;
  const summary=$('ruleState');
  summary.className='ruleState '+(state.dockerError || waiting ? 'warn' : rules.length ? 'ok' : '');
  summary.replaceChildren(element('i','dot'),state.dockerError ? t('omitted') : !rules.length ? t('noRule')
    : waiting ? t('pendingCount')+' · '+waiting : t('allApplied'));
  const list=$('overviewRules'), focus=list.contains(document.activeElement) ? document.activeElement.hash : null;
  const fragment=document.createDocumentFragment();
  if (state.dockerError || !rules.length) {
    fragment.append(element('p','empty',t(state.dockerError ? 'noDocker' : 'noRules')));
  } else for (const app of rules.slice(0,5)) {
    const row=element('a','overview-row'), label=element('span','app-name');
    row.href='#apps/rules/'+app.slug;
    label.append(icon('apps'),element('span','',app.name));
    row.append(label);
    for(const key of ['ram','swap']) {
      const col=element('span');
      col.append(element('small','',t(key+'Limit')),limit(app.rule[key]));
      row.append(col);
    }
    const badge=element('span','state '+(pending(app)?'warn':'ok'));
    badge.append(element('i','dot'),ruleStatus(app));
    row.append(badge,icon('next'));
    fragment.append(row);
  }
  list.replaceChildren(fragment);
  if (focus) Array.from(list.children).find(row=>row.hash===focus)?.focus({preventScroll:true});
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
  $('forget').hidden=!app.rule || !state.writable;
  $('forget').disabled=!canWrite();
  const error=ruleMessage || app.error;
  notice('ruleError',error ? t(error) : '');
}

function renderHost() {
  const target=configuredMiB(state.configured);
  const pending=target!==null && Math.abs(state.host.swap/1024**2-target)>=1;
  $('activeSwap').textContent=format(state.host.swap);
  $('targetLabel').textContent=t(pending ? 'afterRestart':'hostTarget');
  $('configured').textContent=state.configured===null ? t('omitted') : target===null ? t('automatic') : limit(target);
  $('hostForm').querySelector('button').disabled=!canWrite();
  $('size').disabled=!canWrite();
  if (document.activeElement!==$('size') && !$('size').dataset.dirty) $('size').value=target ?? Math.round(state.host.swap/1024**2);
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
  if (route.view==='detail') {renderDetail(); return;}
  if (!state) return;
  switch (route.view) {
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
    connectionError=errorKey(e);
    if (state) state.activity={status:'unavailable',points:[]};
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

window.addEventListener('hashchange',()=>{
  $('dialog').close();
  closeSearch();
  drawer(false);
  route=readRoute(location.hash);
  if (route.section==='apps') remember('memoryManagerRulesOnly',String(route.list==='rules'));
  editorSlug=null; live=null; ruleMessage=''; statusMessage='';
  render(); refreshView();
  $('pageTitle').focus({preventScroll:true});
  window.scrollTo(0,0);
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
  if ($('dialog').open) return;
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
new ResizeObserver(()=>{if (state && route.view==='dashboard') drawActivity(state.activity,lang,t);}).observe($('swapChart'));
document.addEventListener('visibilitychange',()=>{if(!document.hidden && !busy)void refresh();});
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
