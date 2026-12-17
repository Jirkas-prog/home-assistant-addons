import { I } from './artwork.js?v=1.2.4';
import { escapeHTML as e, entityIds, targetChoices } from './model.js?v=1.2.4';

export function timerCounts(schedules) {
  const counts = new Map();
  for (const schedule of schedules) {
    for (const id of entityIds(schedule)) counts.set(id, (counts.get(id) || 0) + 1);
  }
  return counts;
}

export function listedDevices(schedules, overrides = {}) {
  const ids = new Set(timerCounts(schedules).keys());
  for (const [id, included] of Object.entries(overrides)) {
    if (included) ids.add(id);
    else ids.delete(id);
  }
  return ids;
}

export function manageDevices(ui) {
  if (!ui.canEdit || ui.$('dialog[open]')) return;
  const dialog = ui.$('#editor'), t = key => ui.t(key);
  dialog.innerHTML = `<div class="order-box device-book">
    <div class="dialog-head"><h2 id="dialog-title">${I('plug')}${t('Správa zařízení')} <span class="book-count"></span></h2>
      <button class="icon" data-action="close" aria-label="${t('Zavřít')}">${I('close')}</button></div>
    <div class="order-tools">
      <input type="search" aria-label="${t('Hledat název nebo ID')}" placeholder="${t('Hledat název nebo ID')}">
      <button class="secondary book-toggle" aria-pressed="false"></button>
    </div>
    <div class="book-columns"><span>${t('Zařízení')}</span><span>${t('Časovače')}</span><span>${t('Automatizace HA')}</span></div>
    <div class="order-body" role="list"></div>
    <div class="order-msg" role="status"></div>
    <div class="book-foot"><span>${t('Odebrání ze seznamu nemění časovače ani zařízení v Home Assistantu.')}</span>
    <button class="primary" data-action="close">${t('Hotovo')}</button></div>
  </div>`;
  const box = dialog.firstElementChild, q = sel => box.querySelector(sel);
  const search = q('input'), body = q('.order-body'), toggle = q('.book-toggle'), status = q('.order-msg');
  let adding = false, usage = null, failed = false, saving = false;

  function draw() {
    const ids = listedDevices(ui.schedules, ui.info.devices);
    const counts = timerCounts(ui.schedules);
    const candidates = { ...ui._hass.states };
    for (const id of ids) candidates[id] ??= {attributes:{friendly_name:ui.name(id)}};
    const matches = targetChoices(candidates, [], ui.allSchedules.map(s => s.entity_id), search.value)
      .available.filter(item => ids.has(item.id) !== adding);
    q('.book-count').textContent = ids.size;
    toggle.innerHTML = adding ? I('list') + t('Můj seznam') : I('plus') + t('Přidat zařízení');
    toggle.setAttribute('aria-pressed', String(adding));
    toggle.disabled = saving;
    const label = adding ? t('Přidat do seznamu') : t('Odebrat ze seznamu');
    body.innerHTML = matches.map(({id,name}) => {
      const timers = counts.get(id) || 0;
      const automations = usage ? usage[id] ?? 0 : failed ? '—' : '…';
      return `<div class="book-row" role="listitem" data-device="${e(id)}">
        <div class="book-name"><strong>${e(name)}</strong><small>${e(id)}${ui._hass.states[id]?'':t(' · nyní nedostupné')}</small></div>
        <span class="book-total timers" aria-label="${t('Časovače')} · ${timers}">${timers}</span>
        <span class="book-total automations" aria-label="${t('Automatizace HA')} · ${automations}">${automations}</span>
        <button type="button" class="square" title="${label}" aria-label="${label} · ${e(name)}" ${saving?'disabled':''}>${I(adding?'plus':'minus')}</button>
      </div>`;
    }).join('') || `<p class="target-empty">${!adding && !ids.size ? t('Seznam je prázdný. Přidejte zařízení.') : t('Žádné další odpovídající zařízení.')}</p>`;
  }

  search.oninput = () => { draw(); body.scrollTop = 0; };
  toggle.onclick = () => {
    adding = !adding;
    search.value = '';
    if (!failed) status.textContent = '';
    draw();
    body.scrollTop = 0;
    search.focus();
  };
  body.onclick = async event => {
    const row = event.target.closest('button')?.closest('[data-device]');
    if (!row || saving || !ui.canEdit || !dialog.open) return;
    const id = row.dataset.device;
    const position = body.scrollTop;
    saving = ui.busy = true;
    toggle.disabled = true;
    status.textContent = t('Ukládám seznam…');
    try {
      const devices = await ui._hass.callWS({type:'scheduler/workflow_device', entity_id:id, include:adding});
      ui.info.devices = devices;
      status.textContent = (adding ? t('Přidáno do seznamu') : t('Odebráno ze seznamu')) + ' · ' + ui.name(id);
    } catch {
      status.textContent = t('Změnu se nepodařilo uložit. Zkuste to znovu.');
    } finally {
      saving = ui.busy = false;
      ui.render();
      if (box.isConnected) {
        draw();
        body.scrollTop = position;
        search.focus({preventScroll:true});
      }
    }
  };
  ui.updateBook = draw;
  dialog.addEventListener('close', () => { ui.updateBook = null; }, {once:true});
  draw();
  dialog.showModal();
  ui._hass.callWS({type:'scheduler/workflow_usage'}).then(result => {
    if (!box.isConnected) return;
    usage = result;
    draw();
  }).catch(() => {
    if (!box.isConnected) return;
    failed = true;
    if (!saving) status.textContent = t('Počty automatizací HA nejsou dostupné.');
    draw();
  });
}
