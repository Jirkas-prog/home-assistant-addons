const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../app/static/app.js'), 'utf8');
const block = (first, next) => source.slice(source.indexOf(first), source.indexOf(next));
const languageKey = 'reality-twins-language';
const languageCode = block('const english =', 'const statusLabels =');
const settingsCode = [
  block('function renderSettings()', 'function renderDirectLogin()'),
  block('async function loadCalendars()', 'function openResolve('),
  block("$('#settings-form').addEventListener('input'", "for (const id of ['#resolve-close'")
].join('\n');

function fixture({ saved = 'calendar.example', calendars = null, failure = false, storage = new Map([[languageKey, 'en']]) } = {}) {
  const nodes = new Map(), requests = [], notices = [];
  function node(selector) {
    if (!nodes.has(selector)) nodes.set(selector, {
      value: '', hidden: false, textContent: '', dataset: {}, options: [], events: new Map(),
      contains: () => false,
      addEventListener(type, callback) { this.events.set(type, callback); },
      replaceChildren() { this.options = []; this.value = ''; },
      append(option) { this.options.push(option); }
    });
    return nodes.get(selector);
  }
  const state = { data: { settings: { connection_method: 'browser', schedule_source: 'home_assistant', calendar_entity: saved }, account: {} }, connected: true, calendars, calendarsLoading: false, settingsDirty: false, settingsCalendarDirty: false, calendarDirty: false, language: 'en' };
  const context = {
    state, $: node, $$: () => [], document: { activeElement: null, documentElement: {} },
    localStorage: { getItem: key => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, value) },
    navigate: view => { state.view = view; }, render: () => context.renderSettings(), updateClock() {},
    element: (tag, className, textContent) => ({ tag, className, textContent, value: '' }),
    renderDirectLogin() {}, renderImportSettings() {}, renderStorySettings() {}, updateCallback() {},
    FormData: class { entries() { return Object.entries({ calendar_entity: node('#calendar-entity').value, schedule_source: 'home_assistant' }); } },
    api: async (route, options) => {
      if (route === 'calendars') { if (failure) throw new Error('Unavailable.'); return { calendars: calendars || [] }; }
      const payload = JSON.parse(options.body); requests.push(payload); Object.assign(state.data.settings, payload); return { ok: true };
    },
    run: action => action(), toast: message => notices.push(message)
  };
  vm.createContext(context);
  vm.runInContext(languageCode + '\n' + settingsCode, context, { filename: 'app.js calendar settings' });
  state.language = context.savedLanguage();
  return { state, context, node, requests, notices, storage,
    language: value => context.setLanguage(value),
    render: () => context.renderSettings(),
    load: () => context.loadCalendars(),
    change(value) { node('#calendar-entity').value = value; node('#calendar-entity').events.get('change')(); },
    save: () => node('#settings-form').events.get('submit')({ target: node('#settings-form'), preventDefault() {} })
  };
}

test('saved calendar is displayed before the calendar list loads, even when the placeholder has focus', () => {
  const ui = fixture();
  ui.context.document.activeElement = ui.node('#calendar-entity');
  ui.render();
  assert.equal(ui.node('#calendar-entity').value, 'calendar.example');
  assert.equal(ui.node('#ha-calendar-select').value, 'calendar.example');
  assert.ok(ui.node('#calendar-entity').options.some(option => option.value === 'calendar.example'));
  ui.state.calendars = [{ entity_id: 'calendar.example', name: 'Saved calendar' }, { entity_id: 'calendar.other', name: 'Other calendar' }];
  ui.render();
  assert.equal(ui.node('#calendar-entity').value, 'calendar.example');
  assert.ok(ui.node('#calendar-entity').options.some(option => option.value === 'calendar.other'), 'the first loaded list must replace the focused fallback');
});

test('list failure before settings arrive does not hide the later saved selection', async () => {
  const ui = fixture({ failure: true });
  const savedData = ui.state.data;
  ui.state.data = null;
  await ui.load();
  ui.state.data = savedData;
  ui.state.settingsDirty = true; // An unrelated field was edited while loading.
  ui.render();
  assert.equal(ui.node('#calendar-entity').value, 'calendar.example');
  assert.equal(ui.node('#calendars-error').hidden, false);
});

test('saving an untouched loading placeholder never submits an empty calendar', async () => {
  const ui = fixture();
  ui.node('#calendar-entity').value = '';
  await ui.save();
  assert.equal(ui.requests.length, 1);
  assert.equal(Object.hasOwn(ui.requests[0], 'calendar_entity'), false);
  assert.equal(ui.state.data.settings.calendar_entity, 'calendar.example');
  assert.equal(ui.node('#calendar-entity').value, 'calendar.example');
});

test('explicit calendar changes survive failed loading and are persisted', async () => {
  const ui = fixture({ calendars: [{ entity_id: 'calendar.other', name: 'Other calendar' }], failure: true });
  ui.render();
  ui.change('calendar.other');
  await ui.load();
  ui.render();
  assert.equal(ui.node('#calendar-entity').value, 'calendar.other');
  await ui.save();
  assert.equal(ui.requests[0].calendar_entity, 'calendar.other');
  assert.equal(ui.state.settingsCalendarDirty, false);
});

test('an explicit user clearing is preserved, while saving before state loads is blocked', async () => {
  const ui = fixture();
  ui.render();
  ui.change('');
  ui.render();
  await ui.save();
  assert.equal(ui.requests[0].calendar_entity, '');
  const loading = fixture();
  loading.state.data = null;
  await loading.save();
  assert.equal(loading.requests.length, 0);
  assert.equal(loading.notices.length, 1);
});

for (const profile of ['clean', 'migrated']) {
  test(`${profile} settings restore Czech, English, restart, and Czech without changing calendar data`, async () => {
    const storage = new Map(profile === 'clean' ? [] : [[languageKey, 'cs'], ['unrelated-preference', 'keep']]);
    const calendars = [{ entity_id: 'calendar.example', name: 'Kalendář' }];
    let ui = fixture({ storage, calendars });
    assert.equal(ui.state.language, 'cs');
    ui.language('cs');
    ui.language('en');
    assert.equal(storage.get(languageKey), 'en');
    assert.equal(ui.context.translate('Fronta příspěvků'), 'Post queue');
    ui = fixture({ storage, calendars }); // Fresh page after a browser/add-on restart.
    ui.render();
    assert.equal(ui.state.language, 'en');
    assert.equal(ui.node('#calendar-entity').value, 'calendar.example');
    assert.equal(ui.node('#calendar-entity').options[1].textContent, 'Kalendář · calendar.example');
    assert.equal(ui.node('#calendar-entity').options[1].className, 'no-translate');
    ui.language('cs');
    assert.equal(storage.get(languageKey), 'cs');
    assert.equal(ui.context.translate('Fronta příspěvků'), 'Fronta příspěvků');
    await ui.save();
    assert.equal(ui.state.data.settings.calendar_entity, 'calendar.example');
    assert.equal(ui.requests.some(request => 'language' in request), false, 'UI locale is not written into calendar or account settings');
    if (profile === 'migrated') assert.equal(storage.get('unrelated-preference'), 'keep');
  });
}

test('a focused unavailable calendar updates its language without losing the selection or unsaved choice', () => {
  for (const selector of ['#calendar-entity', '#ha-calendar-select']) {
    const ui = fixture({ calendars: [], storage: new Map([[languageKey, 'cs']]) });
    ui.render();
    ui.context.document.activeElement = ui.node(selector);
    assert.equal(ui.node(selector).options.at(-1).textContent, 'calendar.example · nyní není dostupný');
    ui.language('en');
    assert.equal(ui.node(selector).options.at(-1).textContent, 'calendar.example · currently unavailable');
    assert.equal(ui.node(selector).value, 'calendar.example');
    ui.node(selector).value = 'calendar.custom';
    ui.state[selector === '#calendar-entity' ? 'settingsCalendarDirty' : 'calendarDirty'] = true;
    ui.language('cs');
    assert.equal(ui.node(selector).options.at(-1).textContent, 'calendar.custom · nyní není dostupný');
    assert.equal(ui.node(selector).value, 'calendar.custom');
  }
});

test('restored UI language selects known connection errors without translating user data', () => {
  const failure = { error: 'Browser is busy.', error_cs: 'Prohlížeč je zaneprázdněný.' };
  for (const language of ['cs', 'en']) {
    const ui = fixture({ storage: new Map([[languageKey, language]]) });
    ui.state.data.account = failure;
    ui.render();
    assert.equal(ui.node('#account-error').textContent, language === 'cs' ? failure.error_cs : failure.error);
    assert.equal(ui.node('#account-error').hidden, false);
    assert.equal(ui.context.translate('Kalendáře se nepodařilo načíst. CODE_42'), language === 'en' ? 'Unable to load calendars. CODE_42' : 'Kalendáře se nepodařilo načíst. CODE_42');
  }
  const ui = fixture();
  ui.context.Node = { TEXT_NODE: 3, ELEMENT_NODE: 1 };
  const caption = { nodeType: 3, nodeValue: 'Kalendář', parentElement: { closest: selector => selector.includes('.queue-caption:not(.no-caption)') } };
  const filename = { nodeType: 3, nodeValue: 'Fronta', parentElement: { closest: selector => selector.includes('.queue-filename') } };
  const label = { nodeType: 3, nodeValue: 'Kalendář', parentElement: { closest: () => null } };
  for (const language of ['en', 'cs', 'en']) {
    ui.language(language);
    ui.context.applyLanguage(caption);
    ui.context.applyLanguage(filename);
    ui.context.applyLanguage(label);
    assert.equal(caption.nodeValue, 'Kalendář');
    assert.equal(filename.nodeValue, 'Fronta');
    assert.equal(label.nodeValue, language === 'en' ? 'Calendar' : 'Kalendář');
  }
});

function installFailingApi(ui, payload) {
  const requests = [];
  Object.assign(ui.context, {
    AbortController,
    window: { setTimeout: () => 1, clearTimeout() {} },
    fetch: async (url, options) => {
      requests.push({ url, options });
      return { ok: false, status: 503, json: async () => payload };
    }
  });
  vm.runInContext(block('async function api(', 'async function run('), ui.context);
  return requests;
}

test('a cached calendar-week failure changes language immediately without refetching or hiding the error', async () => {
  const ui = fixture({ storage: new Map([[languageKey, 'cs']]) });
  const failure = { error: 'Home Assistant returned an invalid calendar response.', error_cs: 'Home Assistant vrátil neplatnou odpověď kalendáře.' };
  const requests = installFailingApi(ui, failure);
  Object.assign(ui.state, { view: 'calendar', weekOffset: 0, calendarRequest: 0 });
  ui.node('#calendar-range-note').classList = { toggle() {} };
  ui.node('#week-grid').setAttribute = () => {};
  ui.context.element = (tag, className, textContent) => ({ tag, className, textContent, value: '', append() {} });
  ui.context.renderRules = () => {};
  vm.runInContext(block('const days =', 'const english =') + '\n' + block('function timezone()', 'function toast(') + '\n' + block('async function loadCalendarWeek(', 'function renderRules('), ui.context);
  ui.context.render = () => { ui.context.renderSettings(); ui.context.renderCalendar(); };
  ui.context.renderCalendar();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(ui.node('#calendar-range-note').textContent, failure.error_cs);
  for (const language of ['en', 'cs', 'en']) {
    ui.language(language);
    assert.equal(ui.node('#calendar-range-note').textContent, language === 'cs' ? failure.error_cs : failure.error);
    assert.ok(ui.state.calendarView.error, 'changing language never clears the reported failure');
  }
  assert.equal(requests.length, 1, 'cached errors can switch language without additional network requests');
});

test('a retained calendar-list failure changes language without losing the selected calendar or retrying', async () => {
  const ui = fixture({ calendars: [], storage: new Map([[languageKey, 'cs']]) });
  const failure = { error: 'Home Assistant returned an invalid calendar response.', error_cs: 'Home Assistant vrátil neplatnou odpověď kalendáře.' };
  const requests = installFailingApi(ui, failure);
  await ui.load();
  for (const language of ['en', 'cs']) {
    ui.language(language);
    assert.equal(ui.context.translate(ui.node('#calendars-error').textContent), language === 'cs' ? `Kalendáře se nepodařilo načíst. ${failure.error_cs}` : `Unable to load calendars. ${failure.error}`);
    assert.equal(ui.node('#calendars-error').hidden, false);
    assert.equal(ui.node('#calendar-entity').value, 'calendar.example');
  }
  assert.equal(requests.length, 1);
});

test('a direct-login failure retains both languages and switching never repeats the login', async () => {
  const ui = fixture({ storage: new Map([[languageKey, 'cs']]) });
  ui.state.data.settings.connection_method = 'direct';
  ui.render();
  const failure = { error: 'Instagram connection failed.', error_cs: 'Připojení k Instagramu se nezdařilo.' };
  const requests = installFailingApi(ui, failure);
  vm.runInContext(block("$('#direct-login-form').addEventListener('submit'", "$('#settings-form').addEventListener('input'"), ui.context);
  ui.node('#direct-username').value = 'preview_only';
  ui.node('#direct-password').value = 'fixture';
  await assert.rejects(ui.node('#direct-login-form').events.get('submit')({ preventDefault() {} }), { message: failure.error_cs });
  for (const language of ['en', 'cs', 'en']) {
    ui.language(language);
    assert.equal(ui.node('#account-error').textContent, language === 'cs' ? failure.error_cs : failure.error);
    assert.equal(ui.node('#account-error').hidden, false);
  }
  assert.equal(requests.length, 1, 'a language change must not send another authentication request');
  assert.equal(ui.node('#direct-password').value, '');
  assert.equal(ui.node('#direct-verification-code').value, '');
});

test('retained request errors preserve unknown diagnostics and localize status-only failures', async () => {
  for (const payload of [{ error: 'Diagnostic CODE_42' }, {}]) {
    const ui = fixture({ storage: new Map([[languageKey, 'cs']]) });
    installFailingApi(ui, payload);
    const error = await ui.context.api('fixture').catch(error => error);
    for (const language of ['en', 'cs']) {
      ui.language(language);
      assert.equal(ui.context.errorText(error), payload.error || (language === 'cs' ? 'Požadavek se nezdařil (503).' : 'Request failed (503).'));
    }
  }
});

test('a visible API error notification follows language changes without replacing its diagnostic text', () => {
  const ui = fixture();
  const boxes = [];
  ui.context.Node = { TEXT_NODE: 3, ELEMENT_NODE: 1 };
  ui.context.document.createTextNode = nodeValue => ({ nodeType: 3, nodeValue, parentElement: { closest: () => null } });
  ui.context.element = () => { const box = { children: [], append(...nodes) { this.children.push(...nodes); }, remove() {} }; boxes.push(box); return box; };
  ui.context.button = () => ({});
  ui.context.window = { setTimeout() {} };
  vm.runInContext(block('function toast(', 'async function api('), ui.context);
  const error = new Error('Connection failed. CODE_42');
  error.localized = { cs: 'Spojení se nezdařilo. CODE_42', en: 'Connection failed. CODE_42' };
  ui.state.language = 'cs';
  ui.context.toast(error, true);
  const content = boxes[0].children[1];
  assert.equal(content.nodeValue, error.localized.cs);
  for (const language of ['en', 'cs', 'en']) {
    ui.state.language = language;
    ui.context.applyLanguage(content);
    assert.equal(content.nodeValue, error.localized[language]);
  }
});
