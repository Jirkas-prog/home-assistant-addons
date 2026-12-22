'use strict';

function operationPanel(j){
  const restore=j.action==='restore',m=j.metrics||{},op=j.operation||{};
  const number=n=>Number.isFinite(n)&&n>=0;
  const readback=restore&&m.basis==='verify';
  const title=restore?t('Obnovování…','Restoring…'):t('Ověřování…','Verifying…');
  const label=restore?t('Průběh obnovy','Restore progress'):t('Průběh kontroly','Verification progress');
  const disk=path=>path?esc(shortPath(path)):'—';
  const source=op.source?disk(op.source):'';
  const target=disk(op.target||j.target);
  const route=restore
    ?`<div>${t('Záloha','Backup')} · <bdi>${target}${source?' / '+source:''}</bdi></div><span>→</span>
      <div>${t('Cílový disk','Destination drive')} · <bdi>${disk(op.destination)}</bdi></div>`
    :`<div>${t('Zálohovací disk','Backup drive')} · <bdi>${target}</bdi></div><span>·</span>
      <div>${t('Kontrola souborů podle SHA-256','SHA-256 file verification')}</div>`;
  let note='';
  if(!online)note=t('Spojení přerušeno. Údaje odpovídají poslednímu měření.','Disconnected. Showing the last reading.');
  else if(!number(m.total_bytes))note=t('Zjišťuji celkovou velikost souborů.','Calculating the total size of the files.');
  else if(m.eta_reason)note=estimateNotice(m);
  const warning=op.errors>0;
  if(warning)note=t('U předchozích cílů došlo k chybě. Podrobnosti jsou v protokolu.','Earlier destinations failed. See the job log.');
  return transferPanel({m,heading:title,label,log:t('Protokol úlohy','Job log'),note,warning,
    glyph:restore?'restore':'verify',style:restore?' qb-restore':' qb-verify',
    rate:restore&&!readback?t('Rychlost','Speed'):t('Rychlost čtení','Read speed'),
    elapsed:j.elapsed_seconds,eta:online&&!m.eta_reason?m.eta_seconds:null,
    speed:online&&number(m.bytes_per_second)?bytes(m.bytes_per_second)+'/s':'—',
    size:m.bytes_done,files:m.files_done,pct:number(j.progress)?Math.min(99,Math.floor(j.progress)):null,
    route:`<div class="partial-route">${route}</div>`});
}

function operationPage(restore){
  const j=state.job,op=j.operation||{},checks=state.maintenance||{};
  const title=restore?restorePageName():t('Kontrola integrity','Integrity check');
  const when=checks.next_integrity;
  // Scheduled times are wall-clock times in Home Assistant's local time zone.
  const due=when&&when.slice(0,16)<=state.now?.slice(0,16);
  const next=checks.config?.integrity===false?t('Vypnuto','Off'):
    due?t('Po skončení úlohy','After the current job'):date(when);
  const rows=restore?[
    ['history',t('Vybraná záloha','Selected backup'),date(op.time)],
    ['layers',t('Potřeba včetně rezervy','Required with reserve'),bytes(op.required)],
    ['hdd',t('Volno před obnovou','Free before restore'),bytes(op.free)]
  ]:[
    ['history',t('Poslední kontrola','Last check'),date(checks.last?.integrity?.time)],
    ['shield',t('Nalezené chyby','Errors found'),op.errors===0?t('Žádné','None'):amount(op.errors)],
    ['clock',t('Další kontrola','Next check'),next]
  ];
  const options=restore?t('Možnosti obnovy','Recovery options'):t('Nastavit kontroly a upozornění','Manage checks and alerts');
  return `<div class="section-head primary-head"><h1>${title}</h1>${btn('history','history',historyName(),'plain')}</div>
    ${operationPanel(j)}
    <section class="op-steps">${rows.map(([ic,label,value])=>`<div><i>${icon(ic,19)}</i><div><small>${label}</small><b>${esc(value)}</b></div></div>`).join('')}</section>
    ${restore&&state.replacement?report(t('Disk neodpojujte. Počkejte na dokončení obnovy a kontroly dat.','Keep the drive connected until the restore and verification are complete.')):''}
    <details id="operation-options"><summary>${icon(restore?'tune':'gear',18)}${options}</summary>
      ${restore?recovery(true):maintenancePage(true)}</details>`;
}
