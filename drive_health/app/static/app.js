'use strict';
const $=selector=>document.querySelector(selector);
const view=$('#view'), rail=$('#rail'), dialog=$('#confirm');
const narrow=matchMedia('(max-width:880px)');
let language=navigator.language.startsWith('cs')?'cs':'en', light=false;
try{
  const locale=localStorage.getItem('drive-health-lang');
  if(['cs','en'].includes(locale))language=locale;
  light=localStorage.getItem('drive-health-theme')==='light';
}catch{}
let state, page='overview', selected='', term='', online=false, pending=false, poll, requestId=0, controller;
let intervalDraft=null, intervalBase, rebind, previousRail;
const t=(cs,en)=>language==='cs'?cs:en;
const locale=()=>t('cs-CZ','en-GB');
const escapeHTML=value=>String(value??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const validNumber=n=>Number.isFinite(n)&&n>=0;
const format=(n,decimals=0)=>Number.isFinite(n)?n.toLocaleString(locale(),{maximumFractionDigits:decimals}):'—';
function capacity(n){
  if(!validNumber(n)||!n)return '—';
  const power=Math.min(Math.floor(Math.log10(n)/3),5);
  return format(n/1000**power,2)+' '+['B','kB','MB','GB','TB','PB'][power];
}
function timestamp(value){
  const d=new Date(value);
  return value&&Number.isFinite(+d)?d.toLocaleString(locale(),{dateStyle:'medium',timeStyle:'short'}):'—';
}
const temperature=n=>Number.isFinite(n)?format(n,1)+' °C':'—';
const blocked=()=>pending||!online||!state||state.running;
const drives=()=>state?.drives||[];
const nameOf=d=>d.label||d.model||d.device||t('Disk bez názvu','Unnamed drive');
const normalize=text=>String(text).normalize('NFD').replace(/\p{Diacritic}/gu,'').toLowerCase().trim();
const matches=()=>drives().filter(d=>normalize([d.label,d.model,d.device,d.transport].join(' ')).includes(normalize(term)));
const current=()=>matches().find(d=>d.id===selected)||matches()[0];
const paths={
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  drive:'M2 14l3-9h14l3 9M5 13h14a3 3 0 0 1 3 3v1a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3v-1a3 3 0 0 1 3-3zm1 3.5h.2m3 0h.2',
  settings:'M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',
  house:'M3 11l9-8 9 8v9H3zm9 8v-8m0 6-4-3m4 2 4-3m-4-3v1',
  help:'M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20M9 9a3 3 0 1 1 4 2.8c-1 .4-1 1-1 2M12 17v.1',
  refresh:'M4 10a8.3 8.3 0 0 1 14.5-3.5L21 9m-6 0h6V3M20 14a8.3 8.3 0 0 1-14.5 3.5L3 15m6 0H3v6',
  tick:'M5 12l4 4 10-10',ok:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6',
  problem:'M10.5 4a1.8 1.8 0 0 1 3 0l8 14a1.7 1.7 0 0 1-1.5 2.5H4A1.7 1.7 0 0 1 2.5 18zM12 9v4m0 3v.1',
  info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.3',
  time:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 6v6l4 2',
  standby:'M21 15A9.3 9.3 0 0 1 9 3a9.3 9.3 0 1 0 12 12Z',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5 5',
  menu:'M3 6h18M3 12h18M3 18h18',close:'M5 5l14 14M19 5 5 19',arrow:'M9 5l7 7-7 7',
  temp:'M9 13V5a3 3 0 0 1 6 0v8a5 5 0 1 1-6 0M12 9v8m0-.5a.7.7 0 1 0 .1 0',
  power:'M12 2v9m-5-6a9 9 0 1 0 10 0',
  pulse:'M2 12h5l3-9 4 18 3-9h5', shield:'M12 2 4 5v6q0 7 8 11 8-4 8-11V5zM8 12l3 3 5-6',
  link:'M10 14l4-4M7 11 4.5 13.5A4.2 4.2 0 0 0 10.5 19.5L13 17m-2-10 2.5-2.5a4.2 4.2 0 0 1 6 6L17 13',
  list:'M4 5h.1M4 12h.1M4 19h.1M9 5h11M9 12h11M9 19h11'
};
function icon(key,size=20){
  return `<svg class="icon" aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24"><path d="${paths[key]}"/></svg>`;
}
const button=(action,ic,title,cls='soft',disabled=false)=>`<button type="button" class="${cls}" data-action="${action}" ${disabled?'disabled':''}>${ic?icon(ic):''}<span>${title}</span></button>`;
const tool=(action,ic,title)=>`<button type="button" class="tool" data-action="${action}" aria-label="${title}" title="${title}">${icon(ic)}</button>`;
const notice=(text,kind='')=>`<div class="notice ${kind}">${icon(kind==='problem'?'problem':'info')}<span>${escapeHTML(text)}</span></div>`;
const heading=(title,extra='')=>`<div class="heading"><h1>${title}</h1>${extra}</div>`;
function status(d){
  if(d.reason==='identity_changed'||d.status==='ok'&&d.reason)return 'unknown';
  return ['ok','problem','standby'].includes(d.status)?d.status:'unknown';
}
const statusText=key=>({
  ok:t('V pořádku','Healthy'),problem:t('Problém','Problem'),unknown:t('Neznámý stav','Unknown'),standby:t('V klidu','Standby')
})[key];
function badge(d){
  const key=status(d);
  return `<span class="badge ${key}">${icon(key==='unknown'?'help':key,16)}${statusText(key)}</span>`;
}
function explanation(d){
  const reasons={
    standby:t('Disk je v klidovém režimu. Při této kontrole nebylo možné přečíst SMART.','The drive is in standby. No SMART reading was available during this check.'),
    smart_failed:t('SMART hlásí selhání disku. Zajistěte si aktuální kopii čitelných dat.','SMART reports a drive failure. Secure a current copy of readable data.'),
    critical_warning:t('Disk hlásí kritické varování. Zkontrolujte zálohu a stav disku.','The drive reports a critical warning. Check your backup and the drive.'),
    threshold:t('Disk hlásí překročení limitu SMART. Ověřte zálohu dat.','The drive reports a SMART threshold failure. Verify your backup.'),
    unsupported:t('Disk nebo jeho adaptér neposkytuje podporovaný výstup SMART.','The drive or adapter does not provide supported SMART data.'),
    permission:t('Přístup k disku není povolen. Zkontrolujte výběr celého disku v konfiguraci doplňku.','Drive access was denied. Check the whole drive selection in the app configuration.'),
    unavailable:t('Stav SMART není dostupný. Zkontrolujte disk a jeho připojení.','SMART is unavailable. Check the drive and its connection.'),
    timeout:t('Disk neodpověděl včas. Zkuste měření později.','The drive did not respond in time. Try again later.'),
    invalid_data:t('Odpověď disku nelze spolehlivě přečíst.','The drive response could not be read reliably.'),
    incomplete:t('Chybí celkový výsledek SMART. Samotné hodnoty nestačí k určení zdraví disku.','The overall SMART result is missing. Individual readings cannot establish drive health.'),
    unmapped:t('Doplněk nemá přístup k vybranému zařízení. Zkontrolujte jeho přiřazení a restartujte doplněk.','The selected device is not mapped to the app. Check its assignment and restart the app.'),
    not_available:t('Zařízení není dostupné. Zkontrolujte připojení a konfiguraci.','The device is unavailable. Check its connection and configuration.'),
    identity_changed:t('Na této cestě je jiný disk. Nejdřív ověřte, které zařízení jste připojili.','A different drive is at this path. Verify which device is connected before continuing.'),
    not_supported:t('Zvolte celý podporovaný fyzický disk. Oddíly nelze sledovat samostatně.','Choose a supported physical drive. Partitions cannot be monitored individually.'),
    probe_failed:t('Měření se nezdařilo. Ověřte připojení disku a podporu SMART.','The check failed. Verify the drive connection and SMART support.')
  };
  if(d.reason&&Object.hasOwn(reasons,d.reason))return reasons[d.reason];
  const key=status(d);
  return key==='standby'?reasons.standby:key==='unknown'?reasons.incomplete:key==='problem'?reasons.smart_failed:'';
}
const attributes={
  reallocated_sectors:['Přemapované sektory','Reallocated sectors'],
  pending_sectors:['Nestabilní sektory','Pending sectors'],
  offline_uncorrectable:['Neopravitelné sektory při offline testu','Offline uncorrectable sectors'],
  reported_uncorrectable:['Nahlášené neopravitelné chyby','Reported uncorrectable errors'],
  crc_errors:['Chyby přenosu CRC','CRC errors'],wear_percent:['Opotřebení','Percentage used'],
  spare_percent:['Zbývající rezerva','Available spare'],spare_threshold_percent:['Limit rezervy','Available spare threshold'],
  unsafe_shutdowns:['Nečekaná vypnutí','Unsafe shutdowns'],media_errors:['Chyby média','Media errors'],
  error_log_entries:['Záznamy v protokolu chyb','Error log entries'],
  data_read_bytes:['Přečtená data','Data read'],data_written_bytes:['Zapsaná data','Data written'],
  critical_warning:['Kritické varování','Critical warning'],read_uncorrected:['Neopravené chyby čtení','Uncorrected read errors'],
  write_uncorrected:['Neopravené chyby zápisu','Uncorrected write errors'],verify_uncorrected:['Neopravené chyby ověření','Uncorrected verification errors'],
  grown_defects:['Nové vady média','Grown defects'],non_medium_errors:['Chyby mimo médium','Non-medium errors'],
  ata_errors:['Chyby ATA','ATA errors']
};
function reading({name,value}){
  if(!validNumber(value))return '—';
  if(name.endsWith('_bytes'))return value?capacity(value):'0 B';
  return format(value)+(name.endsWith('_percent')?' %':'');
}

// A single accessible control selects each drive. The illustration never encodes its health.
function driveIcon(index){
  const tone=['#8cbdff','#f2a4c7','#70dfc2','#c0aaff'][index%4];
  if(drives()[index].transport==='NVMe')return `<svg class="drive-icon" aria-hidden="true" viewBox="0 0 136 108">
    <g transform="matrix(.95 -.39 1 .53 4 63)" stroke-linejoin="round" stroke="${tone}" stroke-width="1.3">
      <path d="M0 29h100v8H0zM100 0l4 4v33l-4-4Z" fill="#19273d"/>
      <path d="M0 0h100v9l-5 1v3h5v20H0V21q8-5 0-10Z" fill="#2b466a"/>
      <path d="M89 0v33" opacity=".8"/>
      <path d="M10 5h24v23H10zM39 5h24v23H39zM68 8h16v16H68z" fill="#13243a"/>
      <path d="M15 10h13m16 0h13M15 15h7m22 0h7M13 23h18m11 0h18m11-11h10m-10 5h10" stroke-opacity=".6"/>
      <path d="M91 3h7m-7 3h7m-7 10h7m-7 3h7m-7 3h7m-7 3h7m-7 3h7m-7 3h7" stroke="#f4d294" stroke-width="1.8"/>
    </g></svg>`;
  return `<svg class="drive-icon" aria-hidden="true" viewBox="0 0 136 108" style="color:${tone}">
    <defs>
      <linearGradient id="top${index}" x2=".95" y2=".5"><stop stop-color="#21314b"/><stop offset="1" stop-color="currentColor" stop-opacity=".48"/></linearGradient>
      <linearGradient id="edge${index}"><stop stop-color="#1b2c43"/><stop offset=".49" stop-color="#37455e"/><stop offset=".52" stop-color="#182435"/><stop offset="1" stop-color="#0e1c2b"/></linearGradient>
    </defs>
    <g stroke="currentColor" stroke-width="1.25" stroke-linejoin="round">
      <path d="M9 49 69 22l58 20v17q0 4-6 7L69 92q-5 3-11 0L14 74q-5-2-5-6Z" fill="url(#edge${index})"/>
      <path d="M9 57q0 3 6 6l43 18q6 3 12 0l51-26q6-3 6-7" opacity=".65" fill="none"/>
      <path d="M13 44 66 17q5-3 11 0l45 18q10 4 0 9L69 71q-5 3-11 0L13 53q-9-4 0-9Z" fill="url(#top${index})"/>
      <path d="m22 48 48-24 44 17-49 25z" fill="#121d30" opacity=".45"/>
      <g transform="matrix(.96 .38 -.96 .49 68 45)" fill="none">
        <circle r="19" fill="currentColor" fill-opacity=".08"/><circle r="15" opacity=".6"/>
        <circle r="6" fill="currentColor" fill-opacity=".32"/><circle r="2" fill="currentColor"/>
        <path d="m-4 22 13-9 10-6 2 6-10 3Z" fill="#182539"/>
        <path d="M-21-19h2m38 0h2m-42 38h2m38 0h2" stroke-linecap="round" stroke-width="2.8"/>
      </g>
      <path d="m21 67 21 9" opacity=".75"/><path d="m97 70 15-8" stroke-width="3" stroke-linecap="round"/>
    </g></svg>`;
}
const sections=()=>[
  ['overview','grid',t('Přehled disků','Drive overview')],
  ['settings','settings',t('Nastavení měření','Monitoring')],
  ['connect','house','Home Assistant'],
  ['guide','help',t('Jak začít','Getting started')]
];
function shell(){
  document.documentElement.lang=language;
  document.body.classList.toggle('light',light);
  const placeholder=t('Hledat disk nebo model','Search drives or models');
  $('#mast').innerHTML=`<button class="tool menu" type="button" data-action="menu" aria-label="Menu" aria-expanded="false" aria-controls="rail">${icon('menu')}</button>
    <button class="brand" type="button" data-action="overview" aria-label="Drive Health">
      <svg width="40" height="40" viewBox="0 0 40 40" aria-hidden="true">
        <rect x="1" y="1" width="38" height="38" rx="11" fill="#182336" stroke="#30455b"/>
        <path d="m7 16 13-7 13 7v9l-13 7-13-7z" fill="#20354b" stroke="#9bc5ff" stroke-width="1.7" stroke-linejoin="round"/>
        <path d="M6 21h7l3-6 5 12 4-9 2 3h7" stroke="#6de1c2" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
      </svg><span>Drive <em>Health</em></span>
    </button>
    <label class="search">${icon('search')}<input type="search" autocomplete="off" id="search" aria-label="${placeholder}" placeholder="${placeholder}" value="${escapeHTML(term)}"><kbd>Ctrl K</kbd></label>
    <div class="tools">${tool('search','search',placeholder)}${tool('reset-search','close',t('Zavřít hledání','Close search'))}${tool('theme',light?'standby':'sun',t('Změnit vzhled','Toggle theme'))}
      <button type="button" class="tool lang" data-action="language" aria-label="${t('Switch to English','Přepnout do češtiny')}">${t('EN','CS')}</button>
      ${tool('settings','settings',t('Nastavení měření','Monitoring settings'))}</div>`;
  renderRail();
}
function renderRail(){
  const active=current();
  const menu=sections().map(([key,ic,label])=>`<button type="button" data-action="${key}" ${page===key?'aria-current="page"':''}>${icon(ic)}${label}</button>`).join('');
  const disks=drives().map((d,i)=>`<button type="button" data-action="disk-${i}" class="shortcut" aria-pressed="${page==='overview'&&d.id===active?.id}">
    <i class="dot ${status(d)}"></i><span>${escapeHTML(nameOf(d))}</span></button>`).join('');
  const code=`<nav aria-label="${t('Hlavní navigace','Main navigation')}">
    <strong>${t('Pracovní prostor','Workspace')}</strong>${menu}
    ${disks?`<hr><strong>${t('Moje disky','My drives')}</strong>${disks}`:''}
  </nav><footer><button type="button" data-action="connect">${icon('link',19)}<span>Home Assistant
    <small><i class="dot ${online&&state?.mqtt?'ok':'unknown'}"></i>${state?.mqtt&&online?t('MQTT připojeno','MQTT connected'):t('MQTT nepřipojeno','MQTT disconnected')}</small></span></button>
    <small>Drive Health${state?.version?' · v'+escapeHTML(state.version):''}</small></footer>`;
  if(previousRail!==code){rail.innerHTML=code;previousRail=code}
}
function driveCard(d){
  const i=drives().indexOf(d),chosen=current()?.id===d.id;
  const model=d.model&&d.model!==nameOf(d)?d.model:d.device;
  const meta=[capacity(d.capacity),d.transport].filter(Boolean).map(escapeHTML).join(' · ');
  return `<button type="button" data-action="disk-${i}" class="drive-card" aria-pressed="${chosen}" aria-controls="detail">
    <span class="card-top">${badge(d)}${icon('arrow',17)}</span>
    <span class="card-copy"><b>${escapeHTML(nameOf(d))}</b><small>${escapeHTML(model)}</small></span>
    ${driveIcon(i)}
    <span class="card-bottom"><span>${meta}</span><span>${icon('temp',16)}${temperature(d.temperature)}</span></span>
  </button>`;
}
function driveDetail(d){
  const attrs=Array.isArray(d.attributes)?d.attributes.filter(a=>a&&typeof a.name==='string'):[];
  const attributesTable=attrs.map(a=>{
    const label=Object.hasOwn(attributes,a.name)?t(...attributes[a.name]):a.name;
    return `<div><dt>${escapeHTML(label)}</dt><dd>${reading(a)}</dd></div>`;
  }).join('');
  const metrics=[
    ['temp',t('Teplota','Temperature'),temperature(d.temperature)],
    ['time',t('Doba provozu','Power-on hours'),validNumber(d.hours)?format(d.hours)+' h':'—'],
    ['power',t('Počet zapnutí','Power cycles'),validNumber(d.cycles)?format(d.cycles):'—']
  ];
  const reason=explanation(d);
  return `<section id="detail" class="panel" tabindex="-1">
    <header class="detail-head"><div class="symbol">${icon('drive',23)}</div>
      <div class="grow"><h2>${escapeHTML(nameOf(d))}</h2><p>${[d.model,d.device,d.transport,capacity(d.capacity)].filter(Boolean).map(escapeHTML).join(' · ')}</p></div>
      <div class="checked"><small>${t('Poslední měření','Last check')}</small><strong>${timestamp(d.checked)}</strong></div>
    </header>
    ${reason?notice(reason,status(d)):''}
    ${canRebind(d)?button('rebind','link',t('Ověřit nový disk','Review replacement'),'soft',blocked()):''}
    <dl class="metrics">${metrics.map(([ic,label,value])=>`<div><dt>${icon(ic)}${label}</dt><dd>${value}</dd></div>`).join('')}</dl>
    <div class="attributes"><h3>${icon('pulse',21)}${t('Hodnoty SMART','SMART attributes')}</h3>
      ${attrs.length?`<dl>${attributesTable}</dl>`:`<p>${t('Pro tento disk nejsou k dispozici jednotlivé hodnoty SMART.','No individual SMART attributes are available for this drive.')}</p>`}
    </div>
  </section>`;
}
function overview(){
  const list=matches(),d=current();
  const title=heading(t('Stav disků','Drive health'),
    button('refresh','refresh',state.running||pending?t('Měřím…','Checking…'):t('Změřit znovu','Refresh'),'primary',blocked()||!drives().length));
  if(!drives().length)return title+`<section class="panel empty"><div class="symbol">${icon('drive',32)}</div>
    <h2>${t('Přidejte první disk','Add your first drive')}</h2>
    <p>${t('V konfiguraci doplňku otevřete seznam drives, vyberte celý fyzický disk a uložte nastavení. Po restartu doplňku se zde zobrazí první měření.','Open the drives list in the app configuration, select a whole physical drive and save. Restart the app to see the first reading here.')}</p>
    ${button('guide','help',t('Jak přidat disk','How to add a drive'),'primary')}</section>`;
  if(!d)return title+`<section class="panel empty"><h2>${t('Žádný disk neodpovídá hledání','No matching drives')}</h2>
    ${button('reset-search','close',t('Zrušit hledání','Clear search'))}</section>`;
  const interval=t('Interval měření','Check interval')+' · '+format(state.interval)+' min';
  return title+`<div class="overview-meta"><span>${icon('time',17)}${interval}</span>
    ${button('guide','help',t('Jak přidat disk','How to add a drive'),'plain')}</div>
    <div class="cards">${list.map(driveCard).join('')}</div>
    ${driveDetail(d)}
    <p class="footnote">${icon('info',17)}${t('SMART popisuje stav hlášený diskem. Ani dobrý výsledek nezaručuje, že disk neselže. Mějte samostatnou zálohu dat.','SMART reports the drive’s own assessment. A healthy result cannot rule out a future failure. Keep a separate backup of your data.')}</p>`;
}

function settings(){
  const initial=intervalDraft??state.interval;
  return heading(t('Nastavení měření','Monitoring'))+`<div class="panel prose">
    <h2>${icon('time')}${t('Automatické měření','Automatic checks')}</h2>
    <p>${t('Interval platí pro všechny vybrané disky. Disky můžete kdykoli znovu zkontrolovat z přehledu.','The interval applies to every selected drive. You can also run a manual check from the overview.')}</p>
    <form id="schedule"><label for="interval">${t('Interval v minutách','Interval in minutes')}</label>
      <div class="field"><input type="number" inputmode="numeric" min="15" max="1440" step="1" id="interval" required value="${escapeHTML(initial)}" aria-describedby="range interval-status">
        <button type="submit" class="primary" data-save disabled>${icon('tick')}${t('Uložit interval','Save interval')}</button></div>
      <small id="range">${t('15 až 1 440 minut. Výchozí interval je 60 minut.','15 to 1,440 minutes. The default is 60 minutes.')}</small>
      <div id="interval-status" role="status"></div>
    </form>
    <hr><h2>${icon('drive')}${t('Výběr disků','Drive selection')}</h2>
    <p>${t('Disky a jejich názvy vyberte v konfiguraci doplňku v Home Assistantu.','Choose drives and their labels in the app configuration in Home Assistant.')}</p>
    ${button('guide','help',t('Jak přidat disk','How to add a drive'))}
  </div>`;
}
function updateInterval(){
  const input=$('#interval');
  if(!input)return;
  const changed=intervalDraft!==null&&intervalBase!==state.interval;
  const invalid=!input.validity.valid||!Number.isInteger(input.valueAsNumber);
  $('#interval-status').textContent=changed?t('Interval se mezitím změnil. Znovu otevřete nastavení.','The saved interval changed. Reopen Monitoring to review it.'):
    invalid?t('Zadejte celé číslo od 15 do 1 440.','Enter a whole number from 15 to 1,440.'):
    state.running?t('Měření právě běží. Počkejte na jeho dokončení.','A check is running. Wait for it to finish.'):'';
  input.disabled=pending;
  input.setAttribute('aria-invalid',String(invalid));
  $('[data-save]').disabled=blocked()||changed||invalid||input.valueAsNumber===state.interval;
}
function connect(){
  const mqtt=state.mqtt&&online;
  return heading('Home Assistant')+`<section class="panel prose">
    <h2>${icon('link')}MQTT Discovery <span class="badge ${mqtt?'ok':'unknown'}">${mqtt?t('Připojeno','Connected'):t('Nepřipojeno','Disconnected')}</span></h2>
    <p>${t('V Home Assistantu nastavte MQTT broker a zapněte integraci MQTT. Povolte automatické vyhledávání zařízení. Drive Health zveřejní pro každý disk zařízení s binárním senzorem SMART a dostupnými hodnotami.','Set up an MQTT broker, enable the MQTT integration in Home Assistant and allow device discovery. Drive Health publishes a device for each drive with a SMART binary sensor and the available readings.')}</p>
    <p>${t('V Nastavení → Zařízení a služby → MQTT otevřete zařízení disku a ověřte skutečné ID jeho binárního senzoru SMART. Home Assistant může navržené ID změnit.','In Settings → Devices & services → MQTT, open the drive device and check the actual entity ID of its SMART binary sensor. Home Assistant may change the suggested ID.')}</p>
    ${drives().length?`<h3>${t('Navržená ID entit','Suggested entity IDs')}</h3><dl class="entities">${drives().map(d=>`<div><dt>${escapeHTML(nameOf(d))}</dt><dd><code>${escapeHTML(d.entity||'binary_sensor.drive_health_…_smart')}</code></dd></div>`).join('')}</dl>`:button('guide','drive',t('Jak přidat disk','How to add a drive'))}
    <hr><h2>${icon('shield')}Drive Backup</h2>
    <ol><li>${t('Otevřete v Drive Backup stránku Kontroly a upozornění.','Open Checks & alerts in Drive Backup.')}</li>
      <li>${t('V části Stav disků podle SMART vyhledejte stejný fyzický disk. Zvolte Přiřadit entitu a vložte skutečné ID jeho binárního senzoru SMART.','Find the same physical drive under SMART drive health. Select Assign entity and enter the actual ID of its SMART binary sensor.')}</li>
      <li>${t('Uložte přiřazení a zvolte Aktualizovat stav. Pro pravidelné kontroly zapněte Sledování SMART.','Save the assignment and select Refresh status. Turn on SMART monitoring for regular checks.')}</li>
    </ol>
    ${notice(t('Stav on znamená problém a off znamená potvrzený dobrý výsledek SMART. Pokud výsledek chybí nebo disk spí, senzor je nedostupný.','An on state means a problem. Off means the drive reported a healthy SMART result. If no reading is available or the drive is asleep, the sensor is unavailable.'))}
  </section>`;
}
function guide(){
  return heading(t('Jak začít','Getting started'))+`<section class="panel prose">
    <h2>${icon('drive')}${t('Přidání fyzického disku','Add a physical drive')}</h2>
    <ol><li>${t('V Home Assistantu otevřete Nastavení → Aplikace → Drive Health → Konfigurace.','In Home Assistant, go to Settings → Apps → Drive Health → Configuration.')}</li>
      <li>${t('V seznamu drives přidejte položku a v poli device vyberte celý fyzický disk. Můžete mu dát vlastní název v poli label.','Add an entry to drives and use device to select a whole physical drive. Optionally enter a display name in label.')}</li>
      <li>${t('Vyberte například /dev/sda, nikoli oddíl /dev/sda1. Pro NVMe vyberte celý disk, například /dev/nvme0n1.','For example, select /dev/sda instead of the partition /dev/sda1. For NVMe, choose the entire drive, such as /dev/nvme0n1.')}</li>
      <li>${t('Uložte konfiguraci a restartujte doplněk. Poté zkontrolujte model a kapacitu každého disku v přehledu.','Save the configuration and restart the app. Check each drive’s model and capacity on the overview.')}</li>
    </ol>
    <hr><h2>${icon('shield')}${t('Ochrana a přístup k disku','Protection and drive access')}</h2>
    <p>${t('Ochranný režim ponechte zapnutý. Doplněk čte diagnostiku vybraných zařízení. Disky nepřipojuje, neopravuje ani neformátuje. Přístup k souborům přes sdílenou složku pro čtení SMART nestačí.','Keep protection mode enabled. The app reads diagnostics for the selected devices. It does not mount, repair or format drives. Access to a shared folder alone cannot provide SMART readings.')}</p>
    <p>${t('Některé USB adaptéry nepředávají SMART. Neznámý stav může znamenat také chybějící oprávnění nebo neúplný výsledek. Zkontrolujte výběr disku a podporu adaptéru.','Some USB adapters do not pass through SMART. Unknown can also indicate missing permissions or an incomplete reading. Check the drive selection and adapter support.')}</p>
    <hr><h2>${icon('pulse')}${t('Význam stavů','Understanding the results')}</h2>
    <dl class="legend">${[
      ['ok',t('Disk hlásí dobrý celkový stav SMART.','The drive reports a healthy overall SMART status.')],
      ['problem',t('Disk hlásí problém. Ověřte samostatnou zálohu dat.','The drive reports a problem. Check that you have a separate backup.')],
      ['standby',t('Disk je v klidovém režimu. Nový výsledek zatím není znám.','The drive is in standby and no new health result is available.')],
      ['unknown',t('Zdraví nelze spolehlivě ověřit. Připojení ani teplota samy o sobě nestačí.','Health could not be verified. Connectivity or temperature alone are insufficient.')]
    ].map(([status,text])=>`<div><dt>${badge({status})}</dt><dd>${text}</dd></div>`).join('')}</dl>
    ${button('connect','house',t('Propojit s Home Assistantem','Connect to Home Assistant'))}
  </section>`;
}
const canRebind=d=>d?.reason==='identity_changed'&&/^[a-f0-9]{20}$/.test(d.id);
const identity=d=>d&&JSON.stringify([d.id,d.label,d.model,d.device,d.capacity,d.transport,d.reason,d.checked]);
function openConfirmation(){
  const d=current();
  if(page!=='overview'||blocked()||!canRebind(d))return;
  rebind={id:d.id,key:identity(d)};
  dialog.innerHTML=`<h2 id="confirm-title">${t('Potvrdit výměnu disku?','Confirm drive replacement?')}</h2>
    <p>${t('Na této cestě se změnila identita disku. Ověřte fyzické zařízení a jeho přiřazení v Home Assistantu.','The drive identity at this path has changed. Check the physical device and its assignment in Home Assistant.')}</p>
    <code>${escapeHTML([nameOf(d),d.device,d.model,capacity(d.capacity)].filter(Boolean).join(' · '))}</code>
    <p>${t('Po potvrzení bude Drive Health sledovat nově připojený disk a spustí nové měření. Znovu zkontrolujte přiřazení senzorů v Drive Backup.','After confirmation, Drive Health will monitor the newly connected drive and run another check. Review the sensor assignments in Drive Backup.')}</p>
    <label class="consent"><input type="checkbox" id="verified">${t('Ověřil jsem, že chci sledovat tento nový disk.','I verified that I want to monitor this replacement drive.')}</label>
    <div id="confirmation-error" role="alert"></div>
    <div class="actions">${button('cancel',null,t('Zrušit','Cancel'),'plain')}${button('accept','tick',t('Potvrdit výměnu','Confirm replacement'),'primary',true)}</div>`;
  dialog.showModal();
}
function updateConfirmation(){
  if(!dialog.open||!rebind)return;
  const d=drives().find(item=>item.id===rebind.id);
  if(!online||!canRebind(d)||identity(d)!==rebind.key||state.running)rebind.key=null;
  const consent=$('#verified');
  if(!rebind.key){
    consent.checked=false;
    $('#confirmation-error').textContent=t('Stav se změnil. Zavřete dialog a znovu ověřte disk.','The state changed. Close this dialog and check the drive again.');
  }
  consent.disabled=!rebind.key||pending||!!rebind.checking;
  $('[data-action=accept]').disabled=consent.disabled||!consent.checked;
  $('[data-action=cancel]').disabled=pending;
}
async function confirmIdentity(){
  if(!dialog.open||!rebind||rebind.checking)return;
  updateConfirmation();
  if($('[data-action=accept]').disabled)return;
  const review=rebind;
  review.checking=true;updateConfirmation();
  await refresh();
  if(!dialog.open||review!==rebind)return;
  review.checking=false;updateConfirmation();
  if(!$('[data-action=accept]').disabled)return post('rebind',{id:review.id,confirm:true});
}

function render(){
  renderRail();
  updateConfirmation();
  $('#connection').innerHTML=online?'':notice(t('Spojení s doplňkem je přerušené. Zobrazené údaje mohou být zastaralé.','Cannot reach the app. Displayed readings may be out of date.'),'problem')+button('retry','refresh',t('Zkusit znovu','Retry'));
  view.setAttribute('aria-busy',String(!!state?.running||pending));
  if(!state){view.replaceChildren();return}
  const focus=view.contains(document.activeElement)?document.activeElement:null;
  const action=focus?.dataset.action;
  view.innerHTML=({overview,settings,guide,connect})[page]();
  updateInterval();
  if(focus?.id==='interval')$('#interval')?.focus({preventScroll:true});
  if(action)view.querySelector(`[data-action="${action}"]`)?.focus({preventScroll:true});
}
function menu(open){
  const show=open&&narrow.matches;
  $('#shade').hidden=!show;
  $('#main').inert=show;
  document.body.classList.toggle('drawer',show);
  $('.menu').setAttribute('aria-expanded',String(show));
  if(show)rail.querySelector('[aria-current=page]')?.focus();
}
function resetFilter(){
  term='';$('#search').value='';document.body.classList.remove('searching');
}
function navigate(next){
  menu(false);resetFilter();$('#feedback').replaceChildren();
  intervalDraft=null;page=next;
  render();window.scrollTo(0,0);$('#main').focus({preventScroll:true});
}
function messageFor(code){
  const errors={
    invalid_request:t('Požadavek není platný. Ověřte zadané hodnoty.','Invalid request. Check the supplied values.'),
    busy:t('Probíhá měření. Vyčkejte na dokončení.','A check is in progress. Wait for it to finish.'),
    identity_changed:t('Identita disku se změnila. Ověřte znovu přiřazení.','Drive identity changed. Review the assignment again.'),
    save_failed:t('Nastavení se nepodařilo uložit. Zkontrolujte volné místo.','Could not save settings. Check the available space.')
  };
  return Object.hasOwn(errors,code)?errors[code]:t('Požadavek se nezdařil. Zkontrolujte stav doplňku.','The request failed. Check the app status.');
}
async function request(action,payload,signal){
  const init={cache:'no-store',signal,redirect:'error'};
  if(payload!==undefined)Object.assign(init,{method:'POST',headers:{'Content-Type':'application/json','X-Drive-Health':'1'},body:JSON.stringify(payload)});
  const response=await fetch('api/'+action,init);
  const data=await response.json().catch(()=>null);
  if(!response.ok||!data||data.error||payload!==undefined&&data.ok!==true)throw new Error(data?.error||'invalid_response');
  return data;
}
async function refresh(force=false){
  if(pending)return;
  clearTimeout(poll);
  const id=++requestId;
  controller?.abort();
  const task=controller=new AbortController();
  const timeout=setTimeout(()=>task.abort(),15000);
  try{
    const next=await request('state',undefined,task.signal);
    if(id!==requestId)return;
    if(!Array.isArray(next.drives)||typeof next.running!=='boolean'||next.drives.some(d=>!d||typeof d.id!=='string'))throw new Error('invalid_response');
    const changed=force||!online||JSON.stringify(next)!==JSON.stringify(state);
    if(!next.drives.some(d=>d.id===selected))selected=next.drives[0]?.id||'';
    state=next;online=true;
    if(changed)render();
  }catch{
    if(id===requestId){online=false;render()}
  }finally{
    clearTimeout(timeout);
    if(id===requestId)poll=setTimeout(refresh,online&&state?.running?1200:online?20000:8000);
  }
}
async function post(action,payload){
  if(blocked())return;
  pending=true;++requestId;clearTimeout(poll);controller?.abort();
  const task=controller=new AbortController();
  const timeout=setTimeout(()=>task.abort(),20000);
  $('#feedback').replaceChildren();
  updateConfirmation();updateInterval();
  view.querySelectorAll('[data-action=refresh],[data-action=rebind]').forEach(b=>b.disabled=true);
  try{
    await request(action,payload,task.signal);
    if(dialog.open)dialog.close();
    if(action==='settings'){
      intervalDraft=null;
      $('#feedback').innerHTML=notice(t('Interval měření byl uložen.','Check interval saved.'),'ok');
    }
  }catch(error){
    const text=messageFor(error.message);
    if(dialog.open){
      $('#verified').checked=false;
      $('#confirmation-error').textContent=text;
    }else $('#feedback').innerHTML=notice(text,'problem');
  }finally{
    clearTimeout(timeout);pending=false;await refresh(true);
  }
}
function go(action){
  if(action==='menu'||action==='close-menu'){
    menu(action==='menu'&&!document.body.classList.contains('drawer'));return;
  }
  if(action==='theme'||action==='language'){
    if(action==='theme')light=!light;else language=t('en','cs');
    try{localStorage.setItem('drive-health-lang',language);localStorage.setItem('drive-health-theme',light?'light':'dark')}catch{}
    $('#feedback').replaceChildren();menu(false);shell();render();
    $('#mast [data-action='+action+']')?.focus();return;
  }
  if(action==='retry')return refresh(true);
  if(!state||pending)return;
  if(sections().some(([key])=>key===action))return navigate(action);
  if(action==='search'){
    menu(false);document.body.classList.add('searching');$('#search').focus();return;
  }
  if(action==='reset-search'){resetFilter();render();return}
  if(action==='refresh'&&drives().length)return post('refresh',{});
  if(action==='rebind')return openConfirmation();
  if(action==='cancel')return dialog.close();
  if(action==='accept')return confirmIdentity();
  if(/^disk-\d+$/.test(action)){
    const d=drives()[Number(action.slice(5))];
    if(!d)return;
    selected=d.id;
    if(page!=='overview'||!matches().includes(d))navigate('overview');
    else{menu(false);render()}
    if(narrow.matches){
      $('#detail')?.focus({preventScroll:true});$('#detail')?.scrollIntoView({block:'start'});
    }
  }
}
document.addEventListener('click',event=>{
  const button=event.target.closest('button[data-action]');
  if(button&&!button.disabled)go(button.dataset.action);
});
document.addEventListener('input',event=>{
  const input=event.target;
  if(input.id==='search'&&state){
    if(page!=='overview'){page='overview';intervalDraft=null;$('#feedback').replaceChildren()}
    term=input.value;render();window.scrollTo(0,0);
  }
  if(input.id==='interval'){
    if(intervalDraft===null)intervalBase=state.interval;
    intervalDraft=input.value;updateInterval();
  }
  if(input.id==='verified')updateConfirmation();
});
document.addEventListener('submit',event=>{
  event.preventDefault();
  if(event.target.id!=='schedule'||page!=='settings')return;
  updateInterval();
  if(!$('[data-save]').disabled)post('settings',{interval:$('#interval').valueAsNumber});
});
document.addEventListener('keydown',event=>{
  if(dialog.open)return;
  if(event.key==='Escape'){
    if(document.body.classList.contains('drawer')){menu(false);$('.menu').focus()}
    else if(term||document.body.classList.contains('searching')){resetFilter();$('#search').blur();render()}
  }
  if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'){event.preventDefault();go('search')}
});
dialog.addEventListener('close',()=>{rebind=null;dialog.replaceChildren()});
dialog.addEventListener('cancel',event=>{if(pending)event.preventDefault()});
narrow.addEventListener('change',()=>menu(false));
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
shell();refresh(true);
