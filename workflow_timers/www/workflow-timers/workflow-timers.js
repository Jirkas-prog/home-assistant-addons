import { t, normalizeLanguage, readPreference, savePreference, errorText } from './i18n.js?v=1.2.4';
import { listedDevices, manageDevices } from './devices.js?v=1.2.4';
import { organize } from './organizer.js?v=1.2.4';
import timelineCss from './timeline-style.js?v=1.2.4';
import css from './styles.js?v=1.2.4';
import {
  DAYS,
  service,
  DOMAINS,
  DAY_NAMES,
  escapeHTML as e,
  localDate,
  isManaged,
  isSkipped,
  editable,
  toDraft,
  buildSchedule,
  targetChoices,
  groupName,
  entityIds,
  createVirtualSwitch,
} from './model.js?v=1.2.4';

import { I as icon } from './artwork.js?v=1.2.4';
import { renderViews } from './views.js?v=1.2.4';
import { VIEWS, SWITCHERS, readView, rememberView, readSwitcher, saveSwitcher, switcher } from './switcher.js?v=1.2.4';
import { registerFonts } from './fonts.js?v=1.2.4';
registerFonts();
const fingerprint = (s) =>
  JSON.stringify([s.name, s.weekdays, s.start_date, s.end_date, s.repeat_type, s.timeslots, s.tags]);

class WorkFlowTimers extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this.schedules = [];
    this.filter = 'all';
    this.search = '';
    this.editMode = false;
    this.loaded = false;
    this.view = readView();
    this.switcher = readSwitcher();
    this.timelineStyle='night';
    try {const saved=localStorage.getItem('workflow-timers-timeline');if(['night','paper','bands'].includes(saved))this.timelineStyle=saved;} catch {}
    this.folded = new Set();
    this.compact = false;
    this.languageOverride = readPreference();
    this.language = this.languageOverride || normalizeLanguage(navigator.language);
    this.renderShell();
    this.shadowRoot.addEventListener('click', (event) => this.handleClick(event));
  }
  renderShell() {
    const t = (key) => this.t(key),
      num = VIEWS.indexOf(this.view) + 1;
    const methods = [t('Tlačítka v záhlaví'), t('Rozbalovací nabídka'), t('Plovoucí lišta'), t('Výběr z náhledů')];
    this.shadowRoot.innerHTML = `<style>${css}${timelineCss}</style><div class="app" data-style="${this.timelineStyle}" data-v="${num}" data-switcher="${this.switcher}" lang="${this.language}">
    <main class="page ${['score sheet', 'orb', 'islands'][num - 1]}">
     <header class="top">
      <div class="flex identity"><button type="button" class="square menu quiet" data-action="menu" aria-label="${t('Otevřít postranní lištu')}">${icon('menu')}</button>
      <div class="brand">${icon('logo')}<span>WorkFlow <em>Timers</em></span></div></div>
      <div class="view-control">${switcher(this)}</div>
      <div class="tools"><span class="connection"><i class="dot"></i><span id="connection"></span></span><span class="demo tag" hidden>Demo</span>
      <select id="language" aria-label="${t('Jazyk')}"><option value="en">EN</option><option value="cs">CZ</option></select></div>
     </header>
     <div class="titlebar"><div><div class="eyebrow">${icon('calendar')}<time id="clock"></time></div><h1 id="title"></h1></div>
      <div class="hero-actions"><button data-action="edit-mode" class="secondary" id="edit-mode">${icon('edit')}${t('Upravit přehled')}</button><button data-action="new" class="primary" id="new" hidden>${icon('plus')}${t('Nový časovač')}</button></div></div>
     <div class="edit-note" id="edit-note" hidden>
      <span class="mode-label" role="status">${icon('edit')}${t('Režim úprav')}</span>
      <div class="order-tools-top">
       <button class="secondary" id="manage-devices" data-action="devices" hidden>${icon('plug')}${t('Správa zařízení')}</button>
       <select id="timeline-style" ${num === 1 ? '' : 'hidden'} aria-label="${t('Vzhled časové osy')}"><option value="night">${t('Noční panel')}</option><option value="paper">${t('Papír')}</option><option value="bands">${t('Pruhy')}</option></select>
       <button class="secondary" id="organize" data-action="organize" hidden>${icon('list')}${t('Uspořádat')}</button>
      </div>
     </div>
     <label id="layout-pref" hidden>${t('Způsob přepínání')}<select id="switcher-style">${SWITCHERS.map((key,i)=>`<option value="${key}">${methods[i]}</option>`).join('')}</select></label>
     <div class="error" id="error" role="alert"></div>
     ${num === 1 ? '' : `<div class="toolbar"><nav class="tabs" aria-label="${t('Filtr časovačů')}"></nav>
      <div class="tools"><label class="search">${icon('search')}<input id="search" type="search" aria-label="${t('Hledat časovač nebo zařízení')}" placeholder="${t('Hledat časovač nebo zařízení')}"></label></div></div>`}
     <section id="rows" aria-label="${t('Časovače')}"></section>
     <div class="stats" aria-label="${t('Nejbližší událost')}"></div>
     <footer class="foot"><span id="footer-text"></span></footer>
    </main><dialog id="editor" aria-labelledby="dialog-title"></dialog><div class="toast" role="status" aria-live="polite"></div></div>`;
    this.$('#title').textContent = this.config?.title || this.viewTitle();
    this.$('#timeline-style').value=this.timelineStyle;
    this.$('#timeline-style').onchange=ev=>this.setTimelineStyle(ev.target.value);
    this.$('#switcher-style').value = this.switcher;
    this.$('#switcher-style').onchange = (event) => {
      const mode = event.target.value;
      if (!SWITCHERS.includes(mode) || this.busy) return;
      this.switcher = mode;
      saveSwitcher(mode);
      this.renderShell();
      this.render();
      this.$('#switcher-style').focus({preventScroll:true});
    };
    this.$('#language').value = this.language;
    this.$('#language').onchange = (event) => this.setLanguage(event.target.value, true);
    const search = this.$('#search');
    if (search) {
      search.value = this.search;
      search.oninput = (event) => {
        this.search = event.target.value;
        this.folded.clear();
        this.renderRows();
      };
    }
    if (this.$('#view-menu')) this.$('#view-menu').onchange = (event) => this.changeView(event.target.value);
    this.$('#editor').addEventListener('close', () => {
      this.editing = null;
      this.$('#editor').replaceChildren();
      this.opener?.focus();
      this.applyPendingLanguage();
    });
    this.$('#editor').addEventListener('cancel', (event) => {
      if (this.busy) event.preventDefault();
    });
    this.$('.view-gallery')?.addEventListener('close', () => this.applyPendingLanguage());
  }
  setTimelineStyle(style, persist=true) {
    if (!['night','paper','bands'].includes(style) || this.$('dialog[open]')) return;
    this.timelineStyle=style;
    if(persist)try {localStorage.setItem('workflow-timers-timeline',style);} catch {}
    this.$('.app').dataset.style=style;
    this.$('#timeline-style').value=style;
    this.renderRows();
  }
  changeView(view) {
    if (!VIEWS.includes(view) || this.busy || this.$('#editor').open) return;
    const gallery = this.$('.view-gallery');
    if (gallery?.open) gallery.close();
    this.view = view;
    rememberView(view);
    this.renderShell();
    this.render();
    (this.$('.view-open') || this.$('#view-menu') || this.$('[data-view][aria-pressed=true]'))?.focus({
      preventScroll: true,
    });
  }
  t(key, values) {
    return t(this.language, key, values);
  }
  viewTitle() {
    if (this.view === 'dial') return this.t('Rytmus dne');
    if (this.view === 'groups') return this.t('Moje časovače');
    return this.t('Časovače');
  }
  get locale() {
    return this.language === 'cs' ? 'cs-CZ' : 'en-GB';
  }
  setLanguage(value, persist = false) {
    const language = normalizeLanguage(value);
    if (persist) {
      this.languageOverride = language;
      savePreference(language);
    }
    this.pendingLanguage = language;
    // A profile change must not replace an open form or an in-flight action.
    if (this.$('dialog[open]') || this.busy) return;
    this.pendingLanguage = null;
    if (language === this.language) return;
    this.language = language;
    this.renderShell();
    this.render();
    this.dispatchEvent(
      new CustomEvent('workflow-language-changed', { detail: language, bubbles: true, composed: true }),
    );
  }
  applyPendingLanguage() {
    if (this.pendingLanguage) this.setLanguage(this.pendingLanguage);
  }
  $(q) {
    return this.shadowRoot.querySelector(q);
  }
  setConfig(config) {
    this.config = config;
    const switcher = SWITCHERS.includes(config.view_switcher) ? config.view_switcher : readSwitcher();
    if (this.switcher !== switcher && !this.$('dialog[open]')) {
      this.switcher = switcher;
      this.renderShell();
      if (this.loaded) this.render();
    }
    this.$('#title').textContent = config.title || this.viewTitle();
  }
  static getStubConfig() {
    return {};
  }
  getCardSize() {
    return 10;
  }
  getGridOptions() {
    return { columns: 'full', rows: 'auto', min_columns: 12 };
  }
  set panel(value) {
    this._panel = value;
    this.setAttribute('panel', '');
  }
  set narrow(value) {
    this._narrow = value;
  }
  set hass(value) {
    this._hass = value;
    if (!this.languageOverride)
      this.setLanguage(value.language || value.locale?.language || navigator.language);
    if (this.isConnected && this._connection !== value.connection) this.start();
    if (this.loaded) this.render();
  }
  get today() {
    return localDate(this.info?.time_zone || this._hass?.config?.time_zone || 'Europe/Prague');
  }
  get canWrite() {
    return !!this._hass?.user?.is_admin && this.loaded && !this.error && !this.busy;
  }
  get canEdit() {
    return this.editMode && this.canWrite;
  }
  connectedCallback() {
    if (this._hass) this.start();
  }
  disconnectedCallback() {
    this._generation = (this._generation || 0) + 1;
    this.unsubscribe?.();
    this.unsubscribe = null;
    this._connection = null;
    clearInterval(this.ticker);
    clearTimeout(this.refreshTimer);
    clearTimeout(this.toastTimer);
  }
  async start() {
    this.unsubscribe?.();
    clearInterval(this.ticker);
    const generation = (this._generation = (this._generation || 0) + 1);
    this._connection = this._hass.connection;
    await this.refresh();
    if (!this.isConnected || generation !== this._generation) return;
    try {
      const unsubscribe = await this._connection.subscribeEvents(() => {
        clearTimeout(this.refreshTimer);
        this.refreshTimer = setTimeout(() => this.refresh(), 150);
      }, 'scheduler_updated');
      if (!this.isConnected || generation !== this._generation) unsubscribe();
      else this.unsubscribe = unsubscribe;
    } catch (error) {
      this.error = () => this.t('Spojení se přerušilo. Obnovte stránku. ') + errorText(this.language, error);
      this.render();
    }
    this.ticker = setInterval(() => this.refresh(), 30000);
  }
  async refresh() {
    if (!this._hass || this.refreshing) return;
    this.refreshing = true;
    try {
      const [info, schedules] = await Promise.all([
        this._hass.callWS({ type: 'scheduler/workflow_info' }),
        this._hass.callWS({ type: 'scheduler' }),
      ]);
      this.info = info;
      this.allSchedules = schedules;
      this.schedules = schedules.filter((s) => s.schedule_id && isManaged(s));
      this.updateBook?.();
      this.loaded = true;
      this.error = '';
    } catch (error) {
      this.error = () =>
        this.t(
          'Časovače nelze načíst. Ověřte instalaci integrace Scheduler · WorkFlow a připojení k Home Assistantu. ',
        ) + errorText(this.language, error);
    } finally {
      this.refreshing = false;
      this.render();
    }
  }
  name(id) {
    return this._hass?.states[id]?.attributes?.friendly_name || this.createdHelperNames?.[id] || id;
  }
  state(id) {
    return this._hass?.states[id]?.state || 'unavailable';
  }
  status(s) {
    return s.enabled === false ? 'off' : isSkipped(s, this.today) ? 'skip' : 'active';
  }
  render() {
    this.$('#error').textContent = typeof this.error === 'function' ? this.error() : this.error || '';
    this.$('.demo').hidden = !this.demoMode;
    if (!this._hass?.user?.is_admin) {
      this.editMode = false;
      if (this.$('#editor').open) this.$('#editor').close();
    }
    this.$('.toast').textContent =
      typeof this.toastMessage === 'function' ? this.toastMessage() : this.toastMessage || '';
    this.$('#language').disabled = !!this.busy;
    this.$('#connection').textContent = this.error
      ? this.t('Nepřipojeno')
      : this.loaded
        ? 'Home Assistant'
        : this.t('Připojování');
    this.$('.dot').style.background = this.error ? '#f5c57a' : '';
    this.$('#clock').textContent = new Intl.DateTimeFormat(this.locale, {
      timeZone: this.info?.time_zone || 'Europe/Prague',
      weekday: 'short',
      day: 'numeric',
      month: 'long',
      hour: '2-digit',
      minute: '2-digit',
    }).format(new Date());
    this.$('.app').toggleAttribute('data-editing', this.editMode);
    this.$('#edit-mode').hidden = !this._hass?.user?.is_admin;
    this.$('#edit-mode').disabled = !this.canWrite;
    this.$('#edit-mode').innerHTML =
      icon(this.editMode ? 'check' : 'edit') +
      '<span>' +
      (this.editMode ? this.t('Dokončit úpravy') : this.t('Upravit přehled')) +
      '</span>';
    this.$('#edit-mode').setAttribute('aria-label', this.$('#edit-mode').textContent);
    this.$('#edit-mode').setAttribute('aria-pressed',String(this.editMode));
    this.$('#new').hidden = !this.editMode;
    this.$('#new').disabled = !this.canWrite;
    this.$('#manage-devices').hidden = !this.editMode || !this.info?.devices;
    this.$('#manage-devices').disabled = !this.canWrite;
    this.$('#organize').hidden = this.view !== 'timeline' || !this.editMode || !Array.isArray(this.info?.layout);
    this.$('#organize').disabled = !this.canWrite;
    this.$('#timeline-style').disabled = !!this.busy;
    this.$('#edit-note').hidden = !this.editMode;
    this.$('#layout-pref').hidden = !this.editMode || SWITCHERS.includes(this.config?.view_switcher);
    this.$('#switcher-style').disabled = !!this.busy;
    if (this.$('#view-menu')) this.$('#view-menu').disabled = !!this.busy;
    const candidates = this.schedules
      .filter((s) => s.enabled)
      .flatMap((s) => (s.timestamps || []).map((t, i) => ({ s, t, i })))
      .filter(
        ({ s, t, i }) =>
          t &&
          new Date(t) > new Date() &&
          !(
            isSkipped(s, this.today) &&
            i % 2 === 0 &&
            localDate(this.info?.time_zone || 'Europe/Prague', new Date(t)) === this.today
          ),
      )
      .sort((a, b) => new Date(a.t) - new Date(b.t));
    const next = candidates[0];
    const nextTime = next
      ? new Intl.DateTimeFormat(this.locale, {
          timeZone: this.info?.time_zone || 'Europe/Prague',
          hour: '2-digit',
          minute: '2-digit',
        }).format(new Date(next.t))
      : '—';
    this.$('.stats').innerHTML = next
      ? `${icon('bell')}<span>${this.t('Nejbližší událost')} · ${new Intl.DateTimeFormat(this.locale, { timeZone: this.info?.time_zone || 'Europe/Prague', day: 'numeric', month: 'numeric' }).format(new Date(next.t))} <b>${e(nextTime)}</b> · ${e(next.s.name)} · ${next.i % 2 === 0 ? this.t('zapnutí') : this.t('vypnutí')}</span>`
      : '';
    const tabs = this.$('.toolbar .tabs');
    if (tabs) {
      const counts = { all: this.schedules.length, active: 0, skip: 0, off: 0 };
      this.schedules.forEach((s) => counts[this.status(s)]++);
      tabs.innerHTML = [
        ['all', this.t('Všechny')],
        ['active', this.t('Aktivní')],
        ['skip', this.t('Vynechané')],
        ['off', this.t('Vypnuté')],
      ]
        .map(
          ([id, label]) =>
            `<button data-filter="${id}" class="tab ${this.filter === id ? 'active' : ''}" aria-pressed="${this.filter === id}">${label}<span>${counts[id]}</span></button>`,
        )
        .join('');
    }
    this.$('#footer-text').textContent =
      `${this.info?.time_zone || this.t('Časové pásmo Home Assistantu')} · ${this.t('Vynechání platí do půlnoci. Naplánované vypnutí zůstává aktivní.')}`;
    this.renderRows();
    this.applyPendingLanguage();
  }
  renderRows() {
    const focused = this.shadowRoot.activeElement;
    const id = focused?.closest('[data-id]')?.dataset.id,
      action = focused?.dataset.action;
    const scroll = this.$('.tracks')?.scrollLeft;
    const html = renderViews(this);
    const rows = this.$('#rows');
    if (this.lastRows !== html || !rows.childElementCount) {
      // Keep the device detail open while Home Assistant pushes a new state.
      const detail=typeof HTMLElement.prototype.showPopover==='function' ? rows.querySelector('.device-info:popover-open') : null;
      const quick=focused?.dataset.quick;
      const scrollTop=detail?.scrollTop;
      const status=detail?.querySelector('.quick-note')?.textContent;
      rows.innerHTML = html;
      if(detail && !this.$('dialog[open]')) {
        const restored=this.shadowRoot.getElementById(detail.id);
        if(restored) {
          const note=restored.querySelector('.quick-note');
          if(note && status) note.textContent=status;
          restored.showPopover({source:restored.previousElementSibling});
          restored.scrollTop=scrollTop;
          if(quick) restored.querySelector(`[data-quick="${CSS.escape(quick)}"]`)?.focus({preventScroll:true});
        }
      }
      this.lastRows = html;
      if (scroll && this.$('.tracks')) this.$('.tracks').scrollLeft = scroll;
      if (id && action && !this.$('#editor').open)
        this.$(`[data-id="${CSS.escape(id)}"] [data-action="${CSS.escape(action)}"]`)?.focus({
          preventScroll: true,
        });
    }
    this.syncManual();
  }
  async handleClick(event) {
    const button = event.target.closest('button,g[data-action]');
    if (!button || button.disabled) return;
    const { view, action, group, filter } = button.dataset;
    const s = this.schedules.find((s) => s.schedule_id === button.closest('[data-id]')?.dataset.id);
    if (button.hasAttribute('data-quick')) return this.manualSwitch(button);
    if (view) return this.changeView(view);
    if (action === 'choose-view') return this.$('.view-gallery').showModal();
    if (action === 'dismiss-view') return this.$('.view-gallery').close();
    if (filter) {
      this.filter = filter;
      this.folded.clear();
      this.render();
      return;
    }
    if (action === 'reset-filters') {
      this.search = '';
      if (this.$('#search')) this.$('#search').value = '';
      this.filter = 'all';
      this.folded.clear();
      this.render();
      return;
    }
    if (action === 'compact') {
      this.compact = !this.compact;
      this.renderRows();
      this.$('[data-action=compact]')?.focus({ preventScroll: true });
      return;
    }
    if (action === 'fold') {
      if (this.folded.has(group)) this.folded.delete(group);
      else this.folded.add(group);
      this.renderRows();
      this.$(`[data-action=fold][data-group="${CSS.escape(group)}"]`)?.focus({ preventScroll: true });
      return;
    }
    if (action === 'isle') {
      this.island = group;
      this.search = '';
      if (this.$('#search')) this.$('#search').value = '';
      this.filter = 'all';
      this.render();
      this.$('[data-action=isle][aria-pressed=true]')?.focus({ preventScroll: true });
      return;
    }
    if (action === 'pick' && s) {
      this.highlight = s.schedule_id;
      this.renderRows();
      if (this.clientWidth < 870) this.$('.focus-card')?.scrollIntoView({ block: 'center' });
      return;
    }
    if (action === 'menu') {
      this.dispatchEvent(new CustomEvent('hass-toggle-menu', { bubbles: true, composed: true }));
      return;
    }
    if (action === 'close') {
      if (!this.busy) this.$('#editor').close();
      return;
    }
    if (!this.canWrite) return;
    if (['edit','new','organize','delete'].includes(action) && !this.canEdit) return;
    if (action === 'devices' && this.canEdit && this.info?.devices) {
      this.opener = button;
      manageDevices(this);
      return;
    }
    if (action === 'organize') {this.opener=button;organize(this);return;}
    if (action === 'edit-mode') {
      if (this.$('#editor').open) return;
      this.editMode = !this.editMode;
      this.render();
    }
    if (action === 'new' || action === 'edit') {
      if (s && !editable(s)) return;
      this.opener = button;
      this.openEditor(
        s,
        group ??
          (this.view === 'groups' ? this.$('.isle[aria-pressed=true]')?.dataset.group : null),
      );
    }
    if (action === 'toggle')
      await this.mutate(
        () =>
          this._hass.callService('switch', s.enabled ? 'turn_off' : 'turn_on', { entity_id: s.entity_id }),
        () =>
          s.enabled ? this.t('Časovač pozastaven. Stav zařízení se nemění.') : this.t('Časovač je povolen.'),
      );
    if (action === 'skip')
      await this.mutate(
        () =>
          this._hass.callWS({
            type: 'scheduler/workflow_skip',
            schedule_id: s.schedule_id,
            skip: !isSkipped(s, this.today),
          }),
        () => this.t('Dnešní plán byl upraven.'),
      );
    if (action === 'delete') this.openDelete(s, button);
  }
  async mutate(call, message) {
    this.busy = true;
    this.render();
    try {
      await call();
      await this.refresh();
      this.toast(message);
      return true;
    } catch (error) {
      this.error = () => this.t('Změnu se nepodařilo uložit. ') + errorText(this.language, error);
      return false;
    } finally {
      this.busy = false;
      this.render();
    }
  }
  toast(message) {
    this.toastMessage = message;
    this.$('.toast').textContent = typeof message === 'function' ? message() : message;
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => {
      this.toastMessage = '';
      this.$('.toast').textContent = '';
    }, 5000);
  }
  openDelete(s, button) {
    if (!this.canEdit || !s) return;
    this.opener = button;
    this.$('#editor').innerHTML =
      `<div class="dialog-head"><h2 id="dialog-title">${this.t('Odstranit časovač?')}</h2><button class="icon" data-action="close" aria-label="${this.t('Zavřít')}">${icon('close')}</button></div><div class="form-body"><p>${this.t('Plán')} <strong>${e(s.name)}</strong> ${this.t('se odstraní. Aktuální stav zařízení se nezmění.')}</p><p class="form-error" role="alert"></p></div><div class="form-actions"><button data-action="close">${this.t('Zrušit')}</button><button class="danger" id="confirm-delete">${this.t('Odstranit časovač')}</button></div>`;
    this.$('#confirm-delete').onclick = async () => {
      if (!this.canEdit || !this.$('#editor').open) return;
      this.$('#confirm-delete').disabled = true;
      const ok = await this.mutate(
        () => this._hass.callApi('POST', 'scheduler/remove', { schedule_id: s.schedule_id }),
        () => this.t('Časovač odstraněn.'),
      );
      if (ok) this.$('#editor').close();
      else {
        this.$('.form-error').textContent = typeof this.error === 'function' ? this.error() : this.error;
        this.$('#confirm-delete').disabled = false;
      }
    };
    this.$('#editor').showModal();
  }
  openEditor(s, initialGroup) {
    if (!this.canEdit || this.$('#editor').open || (s && !editable(s))) return;
    this.editing = s ? structuredClone(s) : null;
    this.editFingerprint = s ? fingerprint(s) : null;
    this.draft = toDraft(s);
    const d = this.draft;
    if (!s && initialGroup != null) d.group = initialGroup;
    this.groupOptions = [...new Set([...(this.info?.layout||[]).map(g=>g.name),...this.schedules.map(groupName), d.group].filter(Boolean))].sort(
      (a, b) => a.localeCompare(b, 'cs'),
    );
    const timebox = (pair, phase, title) =>
      `<div class="timebox ${phase}"><strong>${icon(phase==='on'?'play':'pause')}${title}</strong><label><select aria-label="${title} · ${this.t('Způsob určení času')}" data-phase="${phase}" data-field="mode"><option value="time">${this.t('Konkrétní čas')}</option><option value="sunrise" ${!this._hass.states['sun.sun'] ? 'disabled' : ''}>${this.t('Východ slunce')}</option><option value="sunset" ${!this._hass.states['sun.sun'] ? 'disabled' : ''}>${this.t('Západ slunce')}</option></select></label><div class="inputs"><label data-time-label="${phase}"><input aria-label="${title} · ${this.t('Čas')}" type="time" required data-phase="${phase}" data-field="time" value="${e(pair[phase].time)}"></label><label data-offset-label="${phase}">${this.t('Posun v minutách')}<input type="number" min="-120" max="120" step="1" data-phase="${phase}" data-field="offset" value="${e(String(pair[phase].offset))}"></label></div></div>`;
    this.$('#editor').innerHTML =
      `<form class="simple-form" data-step="schedule">
        <div class="dialog-head"><h2 id="dialog-title">${icon('logo')}${s ? this.t('Upravit časovač') : this.t('Nový časovač')}</h2><button type="button" class="icon" data-action="close" aria-label="${this.t('Zavřít')}">${icon('close')}</button></div>
        <div class="editor-tabs"><button type="button" data-step="schedule" aria-pressed="true">${icon('clock')}${this.t('Časový plán')}</button><button type="button" data-step="targets" aria-pressed="false">${icon('plug')}${this.t('Zařízení')} <b id="tab-count"></b></button></div>
        <div class="form-body">
          <div class="editor-schedule">
            <div class="form-grid group-picker"><label>${this.t('Název časovače')}<input name="name" required maxlength="100" placeholder="${this.t('Například: Ranní osvětlení')}" value="${e(d.name)}" autofocus></label><label>${this.t('Skupina časovačů')}<select name="group"><option value="">${this.t('Bez skupiny')}</option>${this.groupOptions.map((name, i) => `<option value="${i}">${e(name)}</option>`).join('')}<option value="new">+ ${this.t('Nová skupina')}</option></select></label><label id="new-group-label" hidden>${this.t('Název nové skupiny')}<input name="new-group" maxlength="60" placeholder="${this.t('Například: Rybičky')}"></label></div>
            <div class="interval-heading"><strong>${this.t('Akce')}</strong><div role="group" aria-label="${this.t('Zobrazení akcí')}">
              <button type="button" data-pairs="pairs">${icon('grid')}${this.t('Dvojice')}</button>
              <button type="button" data-pairs="rows">${icon('list')}${this.t('Řádky')}</button>
            </div></div>
            <div class="interval-list"></div>
            <button type="button" class="add-interval">${icon('plus')}${this.t('Přidat interval')}</button>
            <div class="repeat-panel"><div class="repeat-mode"><label>${this.t('Opakování')}<select name="repeat"><option value="weekly">${this.t('Vybrané dny v týdnu')}</option><option value="date">${this.t('Jednou v konkrétní den')}</option></select></label><label id="date-label" hidden>${this.t('Datum')}<input name="date" type="date" min="${this.today}" value="${e(d.date)}"></label></div><div id="weekdays"><div class="presets"><button type="button" data-days="all">${this.t('Každý den')}</button><button type="button" data-days="work">${this.t('Po–Pá')}</button><button type="button" data-days="weekend">${this.t('Víkend')}</button></div><div class="day-picker">${DAYS.map((day, i) => `<button type="button" data-day="${day}" aria-pressed="${d.days.includes(day)}">${this.t(DAY_NAMES[i])}</button>`).join('')}</div></div></div>
            ${d.conditions.length ? `<div class="plan-conditions"><strong>${this.t('Podmínky plánu')}</strong>${d.conditions.map((c, i) => `<label class="condition-option"><input type="checkbox" data-condition="${i}" checked>${e(this.name(c.entity_id))} ${this.t('musí být')} ${c.value === 'on' ? this.t('zapnuto') : this.t('vypnuto')}</label>`).join('')}</div>` : ''}
            <details class="zone-info"><summary>${icon('clock')} ${e(this.info?.time_zone)}</summary>${this.t('Obě akce platí pro vybrané kalendářní dny. Posun − znamená před sluneční událostí, + po ní.')}</details>
          </div>
          <div class="editor-targets">
            <h3>${icon('plug')}${this.t('Zařízení')}</h3>
            <label>${this.t('Vyhledat podle názvu nebo ID')}<input id="target-search" type="search" placeholder="${this.t('Hledat název nebo ID')}"></label><div class="target-summary"><strong id="target-count" role="status" aria-live="polite" aria-atomic="true"></strong><span id="target-results"></span></div>
            <div class="target-list" role="group" aria-label="${this.t('Zařízení časovače')}"></div><div class="manual-note" role="status">${this.t('Ruční ovládání mění stav zařízení ihned.')}</div><div id="parameters"></div>
            <details class="virtual-helper"><summary>+ ${this.t('Vytvořit virtuální přepínač')}</summary><p class="hint">${this.t('Vlastní přepínač pro časovače a automatizace. Vytvoří se hned a zůstane v Home Assistantu i po zrušení tohoto formuláře.')}</p><div class="helper-create"><label>${this.t('Název virtuálního přepínače')}<input id="helper-name" maxlength="100" placeholder="${this.t('Například: Půda – noční režim')}"></label><button type="button" id="create-helper">${this.t('Vytvořit a vybrat')}</button></div><p class="helper-result" role="status" aria-live="polite"></p></details>
          </div>
        </div><p class="form-error" role="alert"></p><div class="form-actions"><small>${this.demoMode ? this.t('Pouze ukázková data') : this.t('Ukládá se přímo do Home Assistantu')}</small><button type="button" data-action="close">${this.t('Zrušit')}</button><button type="submit" class="primary">${s ? this.t('Uložit změny') : this.t('Vytvořit časovač')}</button></div></form>`;
    const list=this.$('.interval-list');
    const setPairStyle=(style,remember=false)=>{
      list.classList.toggle('as-rows',style==='rows');
      this.shadowRoot.querySelectorAll('[data-pairs]').forEach(button=>{
        button.setAttribute('aria-pressed',String(style===button.dataset.pairs));
        button.onclick=()=>setPairStyle(button.dataset.pairs,true);
      });
      if(remember)try{ localStorage.setItem('workflow-timers-interval-style',style); }catch{}
    };
    let pairStyle='rows';
    try{if(localStorage.getItem('workflow-timers-interval-style')==='pairs') pairStyle='pairs';}catch{}
    setPairStyle(pairStyle);
    const renderPairs=()=>{
      const pairs=[d,...d.extra];
      list.classList.toggle('many',pairs.length>1);
      list.innerHTML=pairs.map((pair,i)=>`<div class="interval-row" role="group" aria-label="${this.t('Interval')} ${i+1}">
        ${d.extra.length?`<span class="interval-index">${i+1}</span>`:''}
        <div class="form-grid phase-grid">${timebox(pair,'on',this.t('Zapnutí'))}${timebox(pair,'off',this.t('Vypnutí'))}</div>
        ${d.extra.length?`<button type="button" class="delete-interval" aria-label="${this.t('Odebrat interval')} ${i+1}">${icon('trash')}</button>`:''}</div>`).join('');
      list.querySelectorAll('.interval-row').forEach((row,i)=>{
        const pair=pairs[i];
        for(const phase of ['on','off']){
          const mode=row.querySelector(`[data-phase="${phase}"][data-field=mode]`);
          mode.value=pair[phase].mode;
          this.showTimeInputs(row,pair,phase);
        }
        row.querySelectorAll('[data-phase]').forEach(input=>{
          input.oninput=input.onchange=()=>{
            pair[input.dataset.phase][input.dataset.field]=input.value;
            this.showTimeInputs(row,pair,input.dataset.phase);
          };
        });
        if(d.extra.length) row.querySelector('.delete-interval').onclick=()=>{
          if(i) d.extra.splice(i-1,1);
          else Object.assign(d,d.extra.shift());
          renderPairs();
          this.$('.add-interval').focus({preventScroll:true});
        };
      });
    };
    renderPairs();
    this.$('.add-interval').onclick=()=>{
      const last=d.extra.at(-1)||d;
      const minutes=last.off.mode==='time' && last.off.time ? Number(last.off.time.slice(0,2))*60+Number(last.off.time.slice(3,5)):660;
      const at=m=>({mode:'time',offset:0,time:String(Math.floor(m/60)%24).padStart(2,'0')+':'+String(m%60).padStart(2,'0')});
      d.extra.push({on:at(minutes+60),off:at(minutes+120)});
      renderPairs();
      const lastRow=list.lastElementChild;
      lastRow.scrollIntoView({block:'nearest'});
      lastRow.querySelector('input[type=time]').focus({preventScroll:true});
    };
    this.$('[name=repeat]').value = d.date ? 'date' : 'weekly';
    this.showRepeat();
    this.$('[name=repeat]').onchange = () => this.showRepeat();
    this.shadowRoot.querySelectorAll('[data-day]').forEach(
      (button) =>
        (button.onclick = () => {
          d.days = d.days.includes(button.dataset.day)
            ? d.days.filter((x) => x !== button.dataset.day)
            : [...d.days, button.dataset.day];
          this.showDays();
        }),
    );
    this.shadowRoot.querySelectorAll('[data-days]').forEach(
      (button) =>
        (button.onclick = () => {
          d.days =
            button.dataset.days === 'all'
              ? [...DAYS]
              : button.dataset.days === 'work'
                ? DAYS.slice(0, 5)
                : DAYS.slice(5);
          this.showDays();
        }),
    );
    this.$('[name=group]').value = d.group ? String(this.groupOptions.indexOf(d.group)) : '';
    this.$('[name=group]').onchange = () => {
      const fresh = this.$('[name=group]').value === 'new';
      this.$('#new-group-label').hidden = !fresh;
      this.$('[name=new-group]').required = fresh;
    };
    const form=this.$('.simple-form');
    const page=(name)=>{
      form.dataset.step=name;
      form.querySelectorAll('button[data-step]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.step===name));
      this.$('.form-body').scrollTop=0;
    };
    form.querySelectorAll('button[data-step]').forEach(b=>b.onclick=()=>page(b.dataset.step));
    form.addEventListener('invalid',ev=>page(ev.target.closest('.editor-targets')?'targets':'schedule'),true);
    this.$('#create-helper').onclick = () => this.createHelper();
    this.$('#helper-name').onkeydown = (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        this.createHelper();
      }
    };
    this.$('#target-search').oninput = () => this.renderTargets();
    this.shadowRoot
      .querySelectorAll('[data-condition]')
      .forEach(
        (input) =>
          (input.onchange = () => (d.conditions[Number(input.dataset.condition)].enabled = input.checked)),
      );
    this.renderTargets();
    this.renderParameters();
    this.$('form').onsubmit = (event) => {
      event.preventDefault();
      this.saveEditor();
    };
    this.$('#editor').showModal();
  }
  showDays() {
    this.shadowRoot
      .querySelectorAll('[data-day]')
      .forEach((b) => b.setAttribute('aria-pressed', this.draft.days.includes(b.dataset.day)));
  }
  showTimeInputs(row,pair,phase) {
    const fixed = pair[phase].mode === 'time';
    for (const field of ['time', 'offset']) {
      const label = row.querySelector(`[data-${field}-label="${phase}"]`);
      label.hidden = label.querySelector('input').disabled = (field === 'time') !== fixed;
    }
  }
  showRepeat() {
    const date = this.$('[name=repeat]').value === 'date';
    this.$('#date-label').hidden = !date;
    this.$('[name=date]').disabled = !date;
    this.$('[name=date]').required = date;
    this.$('#weekdays').hidden = date;
  }
  renderTargets(changedId) {
    const query = this.$('#target-search').value;
    const choices = targetChoices(
      this._hass.states,
      this.draft.targets.map((t) => t.id),
      (this.allSchedules || this.schedules).map((s) => s.entity_id),
      query,
    );
    const listed = listedDevices(this.schedules, this.info?.devices);
    const preferred = choices.available.filter(item => listed.has(item.id));
    const remaining = choices.available.filter(item => !listed.has(item.id));
    this.$('#tab-count').textContent=choices.selected.length;
    this.$('#target-count').textContent = `${this.t('Vybráno zařízení:')} ${choices.selected.length}`;
    this.$('#target-results').textContent = query.trim()
      ? `${this.t('Další shody:')} ${choices.available.length}`
      : `${this.t('K dispozici:')} ${choices.total}`;
    for (const item of choices.selected)
      if (item.missing && this.createdHelperNames?.[item.id]) item.name = this.createdHelperNames[item.id];
    const option = (item, checked) =>
      `<div class="target-item ${checked?'selected':''}"><label class="target-option ${checked?'selected':''}"><input type="checkbox" data-target="${e(item.id)}" aria-label="${e(item.name)}" aria-describedby="target-id-${e(item.id)}" ${checked ? 'checked' : ''}><span class="target-text"><strong>${e(item.name)}</strong><small id="target-id-${e(item.id)}">${e(item.id)}${item.missing ? this.t(' · nyní nedostupné') : ''}</small></span></label>${checked?`<div class="manual"><span></span><button type="button" data-manual="${e(item.id)}" role="switch" aria-label="${this.t('Ruční ovládání')} · ${e(item.name)}" title="${this.t('Ovládá zařízení ihned. Plán zůstane beze změny.')}"></button></div>`:''}</div>`;
    this.$('.target-list').innerHTML =
      (choices.selected.length
        ? `<div class="target-group">${this.t('Vybraná zařízení')} · ${choices.selected.length}</div>${choices.selected.map((item) => option(item, true)).join('')}`
        : '') +
      (preferred.length ? `<div class="target-group">${this.t('Můj seznam')} · ${preferred.length}</div>${preferred.map(item => option(item, false)).join('')}` : '') +
      `<div class="target-group">${query.trim() ? this.t('Výsledky hledání') : this.t('Další zařízení · podle názvu')}</div>` +
      (remaining.map((item) => option(item, false)).join('') ||
        `<p class="target-empty">${this.t('Žádné další odpovídající zařízení.')}</p>`);
    this.$('.target-list').scrollTop = 0;
    this.$('.target-list').querySelectorAll('[data-manual]').forEach(b=>b.onclick=()=>this.manualSwitch(b));
    this.syncManual();
    if (changedId) {
      const moved = this.$(`[data-target="${CSS.escape(changedId)}"]`);
      if (moved) moved.focus({ preventScroll: moved.checked });
      else this.$('#target-search').focus({ preventScroll: true });
    }
    this.shadowRoot.querySelectorAll('[data-target]').forEach(
      (input) =>
        (input.onchange = () => {
          const id = input.dataset.target;
          if (input.checked) this.draft.targets.push({ id, on: {}, off: {} });
          else this.draft.targets = this.draft.targets.filter((t) => t.id !== id);
          this.renderTargets(id);
          this.renderParameters();
        }),
    );
  }
  manualAllowed(id,button) {
    if (!this.canWrite || !DOMAINS.includes(id.split('.')[0]) || id.startsWith('switch.schedule_')
      || (this.allSchedules||this.schedules).some(s=>s.entity_id===id)
      || !(id.startsWith('cover.')?['open','closed']:['on','off']).includes(this.state(id))) return false;
    if (button.hasAttribute('data-quick')) {
      const rowId=button.closest('.srow')?.dataset.id;
      const plan=this.schedules.find(s=>s.schedule_id===rowId);
      return !!plan && entityIds(plan).includes(id);
    }
    return this.canEdit && this.draft?.targets.some(target=>target.id===id);
  }
  syncManual() {
    this.shadowRoot.querySelectorAll('[data-manual],[data-quick]').forEach(b=>{
      const id=b.dataset.manual??b.dataset.quick, state=this.state(id);
      const waiting=this.manualPending?.has(id);
      b.disabled=!!waiting || !this.manualAllowed(id,b);
      b.setAttribute('aria-checked',String(['open','on','opening'].includes(state)));
      b.setAttribute('aria-busy',String(!!waiting));
      if(b.hasAttribute('data-quick')) return;
      b.previousElementSibling.textContent=waiting?'…':state==='open'?this.t('Otevřeno'):state==='closed'?this.t('Zavřeno'):
        state==='on'?this.t('Zapnuto'):state==='off'?this.t('Vypnuto'):this.t('Nedostupné');
    });
  }
  async manualSwitch(button) {
    const id=button.dataset.manual??button.dataset.quick;
    const detail=button.closest('.device-info');
    if(!button.isConnected || button.disabled || this.manualPending?.has(id) || !this.manualAllowed(id,button)) return;
    if(detail ? !detail.matches(':popover-open') : !this.$('#editor').open) return;
    const turnOn=!['open','on'].includes(this.state(id));
    const [domain,action]=service(id,turnOn).split('.');
    this.manualPending??=new Set();
    this.manualPending.add(id);this.syncManual();
    const editorNote=this.$('#editor .manual-note');
    const notify=key=>{
      const note=detail ? this.shadowRoot.getElementById(detail.id)?.querySelector('.quick-note') : editorNote;
      if(note) note.textContent=this.t(key);
    };
    notify('Čekám na zařízení…');
    try {
      await this._hass.callService(domain,action,{entity_id:id});
      notify(detail?'Další naplánovaná akce proběhne normálně.':'Příkaz odeslán. Časový plán se nezměnil.');
    } catch {
      notify('Zařízení neodpovědělo. Zkontrolujte připojení a oprávnění.');
    } finally {this.manualPending.delete(id);this.renderRows();}
  }
  renderParameters() {
    this.$('#parameters').innerHTML = this.draft.targets
      .map((t, i) => {
        const light = t.id.startsWith('light.'),
          fan = t.id.startsWith('fan.');
        return `<div class="params"><div class="params-title">${e(this.name(t.id))}</div><div class="action-picker"><label><input type="checkbox" data-target-action="onEnabled" data-index="${i}" ${t.onEnabled !== false ? 'checked' : ''}>${this.t('Zapnout / otevřít')}</label><label><input type="checkbox" data-target-action="offEnabled" data-index="${i}" ${t.offEnabled !== false ? 'checked' : ''}>${this.t('Vypnout / zavřít')}</label></div>${light || fan ? `<label>${light ? this.t('Jas při zapnutí') : this.t('Otáčky při zapnutí')} (%) · ${this.t('prázdné')} = ${this.t('beze změny')}<input type="number" min="1" max="100" data-level="${i}" value="${e((light ? t.on.brightness_pct : t.on.percentage) ?? '')}" placeholder="${this.t('Beze změny')}"></label>` : ''}<details><summary>${this.t('Další parametry pro toto zařízení')}</summary><div class="form-grid"><label>${this.t('Parametry zapnutí')} · JSON<textarea rows="3" data-param="on" data-index="${i}">${e(typeof t.on === 'string' ? t.on : JSON.stringify(t.on, null, 2))}</textarea></label><label>${this.t('Parametry vypnutí')} · JSON<textarea rows="3" data-param="off" data-index="${i}">${e(typeof t.off === 'string' ? t.off : JSON.stringify(t.off, null, 2))}</textarea></label></div></details></div>`;
      })
      .join('');
    this.shadowRoot
      .querySelectorAll('[data-target-action]')
      .forEach(
        (input) =>
          (input.onchange = () =>
            (this.draft.targets[Number(input.dataset.index)][input.dataset.targetAction] = input.checked)),
      );
    this.shadowRoot.querySelectorAll('[data-level]').forEach(
      (input) =>
        (input.oninput = () => {
          const t = this.draft.targets[Number(input.dataset.level)],
            key = t.id.startsWith('light.') ? 'brightness_pct' : 'percentage';
          if (typeof t.on === 'string') {
            try {
              t.on = JSON.parse(t.on);
            } catch {
              return;
            }
          }
          if (input.value === '') delete t.on[key];
          else t.on[key] = Number(input.value);
          this.$(`[data-param="on"][data-index="${input.dataset.level}"]`).value = JSON.stringify(
            t.on,
            null,
            2,
          );
        }),
    );
    this.shadowRoot.querySelectorAll('[data-param]').forEach(
      (input) =>
        (input.oninput = () => {
          this.draft.targets[Number(input.dataset.index)][input.dataset.param] = input.value;
        }),
    );
  }
  async createHelper() {
    if (!this.canEdit || !this.$('#editor').open) return;
    const input = this.$('#helper-name'),
      button = this.$('#create-helper'),
      result = this.$('.helper-result'),
      submit = this.$('[type=submit]');
    this.busy = true;
    button.disabled = true;
    submit.disabled = true;
    input.disabled = true;
    result.textContent = this.t('Vytvářím přepínač…');
    try {
      const helper = await createVirtualSwitch(this._hass, input.value);
      this.createdHelperNames = { ...this.createdHelperNames, [helper.id]: helper.name };
      if (!this.draft.targets.some((t) => t.id === helper.id))
        this.draft.targets.push({ id: helper.id, on: {}, off: {} });
      input.value = '';
      this.renderTargets();
      this.renderParameters();
      result.textContent = `${this.t('Vytvořeno a vybráno:')} ${helper.name} · ${helper.id}`;
    } catch (error) {
      result.textContent =
        errorText(this.language, error) ||
        this.t('Vytvoření se nepotvrdilo. Před dalším pokusem vyhledejte přepínač podle názvu.');
    } finally {
      this.busy = false;
      button.disabled = false;
      submit.disabled = false;
      input.disabled = false;
      this.render();
    }
  }
  async saveEditor() {
    if (!this.canEdit || !this.$('#editor').open) return;
    const error = this.$('.form-error'),
      submit = this.$('[type=submit]'),
      form = this.$('form'),
      label = submit.textContent;
    error.textContent = '';
    try {
      this.draft.name = this.$('[name=name]').value;
      this.draft.date = this.$('[name=repeat]').value === 'date' ? this.$('[name=date]').value : '';
      const group = this.$('[name=group]').value;
      this.draft.group =
        group === 'new'
          ? this.$('[name=new-group]').value
          : group === ''
            ? ''
            : this.groupOptions[Number(group)];
      if (group === 'new' && !this.draft.group.trim()) throw Error(this.t('Zadejte název nové skupiny.'));
      const payload = buildSchedule(this.draft, this.editing);
      if (this.draft.date && this.draft.date < this.today)
        throw Error(this.t('Vyberte dnešní nebo budoucí datum.'));
      this.busy = true;
      submit.disabled = true;
      submit.textContent = this.t('Ukládání…');
      form.setAttribute('aria-busy', 'true');
      this.render();
      if (this.editing) {
        const current = await this._hass.callWS({
          type: 'scheduler/item',
          schedule_id: this.editing.schedule_id,
        });
        if (!current || fingerprint(current) !== this.editFingerprint)
          throw Error(this.t('Plán mezitím někdo změnil. Zavřete editor a otevřete ho znovu.'));
      }
      await this._hass.callApi('POST', this.editing ? 'scheduler/edit' : 'scheduler/add', {
        ...payload,
        ...(this.editing ? { schedule_id: this.editing.schedule_id } : {}),
      });
      this.island = groupName(payload);
      this.folded.delete(this.island);
      this.search = '';
      if (this.$('#search')) this.$('#search').value = '';
      this.filter = 'all';
      this.$('#editor').close();
      await this.refresh();
      this.toast(() => this.t('Časovač uložen.'));
    } catch (err) {
      error.textContent = errorText(this.language, err);
      if(!this.draft.targets.length && this.draft.name?.trim()) this.$('.editor-tabs [data-step=targets]').click();
    } finally {
      this.busy = false;
      submit.disabled = false;
      submit.textContent = label;
      form.removeAttribute('aria-busy');
      this.render();
    }
  }
}
if (!customElements.get('workflow-timers-card'))
  customElements.define('workflow-timers-card', WorkFlowTimers);
if (!customElements.get('workflow-timers-panel'))
  customElements.define(
    'workflow-timers-panel',
    class extends WorkFlowTimers {
      connectedCallback() {
        this.setAttribute('panel', '');
        super.connectedCallback();
      }
    },
  );
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === 'workflow-timers-card'))
  window.customCards.push({
    type: 'workflow-timers-card',
    name: 'WorkFlow Timers',
    description: 'A scheduler with times, solar events and multiple devices.',
    preview: false,
  });
