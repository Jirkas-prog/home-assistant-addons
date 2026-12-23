// Run node tests/panel.cjs with Playwright available. QA_CHROME may point at a local Chromium.
const assert = require('node:assert/strict');
const {randomBytes} = require('node:crypto');
const path = require('node:path');
const {chromium} = require('playwright');

const APP = path.resolve(__dirname, '..', 'install_knowledge');
const PREFIX = '/api/hassio_ingress/qa-4bS_H32/';
const BADGE = '<i data-test-mark>RF & optics</i>';
const library = {cards: 24, withLearning: 22, withoutLearning: 2, topics: 15,
  tags: 77, concepts: 41, prerequisites: 12, covered: 5, unresolved: 7, withoutTags: 1};
const titles = ['Proč paprsek uhne, když přeladíš?', 'Which percentage base?', 'Skládání vln',
  'Proč ze snímku nelze určit vzdálenost?', 'Studium ve dvou krocích', 'Rotace na mapě'];
const report = {
  library, folders: [{name: 'starter', ...library}],
  progress: {opened: 12, rated: 7, hearts: 3, correct: 5, attempts: 8},
  model: {samples: 4},
  preview: titles.map((title, i) => ({title, topic: ['RF','Ekonomie','Hudba','Vesmír','Učení','Mapy'][i],
    folder: 'starter', reason: ['interest','practice','review','discover','advance','mix'][i],
    label: ['anténní pole','základ procentního výpočtu','','','vybavení',''][i]})),
  tips: [{term: 'intermodulace třetího řádu', cards: 3}, {term: 'poměry', cards: 2}],
  topTags: [{term: 'měření', cards: 6}, {term: 'geometrie', cards: 5}]
};

async function scenario(browser, {width, height, locale, linked = false, http = false}) {
  const origin = (http ? 'http' : 'https') + '://ha.example.invalid';
  const base = origin + PREFIX;
  const token = randomBytes(24).toString('hex'), session = randomBytes(32).toString('hex');
  const invalid = randomBytes(24).toString('hex');
  const secrets = [token, invalid, session];
  const containsSecret = value => secrets.some(s => String(value).includes(s));
  const context = await browser.newContext({locale, viewport: {width, height},
    isMobile: width < 600, hasTouch: width < 600, serviceWorkers: 'block'});
  const faults = [], calls = [];
  const identity = {version:'1.7.0', linked, haUserId:'a'.repeat(32), pin:'b'.repeat(64)};
  let active = false, holdRefresh, requests = 0, onOverview;
  let statusCount = 0, checkedAt = 0, rebound = false;
  const data = structuredClone(report);
  const hostile = !http && !linked && width === 320;
  if (hostile) {
    data.preview[0].title = BADGE;
    data.topTags.unshift({term: BADGE, cards: 7});
    data.tips.push({term: 'x'.repeat(48), cards: 1});
  }
  // Serve an embedded panel from a synthetic Ingress URL. No route reaches the network.
  await context.route('**/*', async route => {
    requests++;
    const req = route.request(), url = new URL(req.url());
    const method = req.method(), body = req.postData() || '';
    const reply = (json, status = 200) => route.fulfill({status, json, headers: {'cache-control':'no-store'}});
    if (url.origin !== origin || containsSecret(req.url()) || containsSecret(JSON.stringify(req.headers()))) {
      faults.push('Requests must stay on the fake HA origin and keep credentials out of URLs and headers');
      return route.abort();
    }
    if (method === 'GET' && url.pathname === '/_shell') {
      return route.fulfill({contentType: 'text/html', body: '<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">' +
        '<style>body{margin:0}iframe{display:block;width:100vw;height:100vh;border:0}</style>' +
        '<iframe src="' + PREFIX + '"></iframe>'});
    }
    const asset = url.pathname.slice(PREFIX.length);
    if (url.pathname.startsWith(PREFIX)) {
      if (method === 'GET' && ['', 'panel.js', 'client.js', 'panel.css'].includes(asset))
        return route.fulfill({path: path.join(APP, asset || 'panel.html')});
      if (method === 'GET' && asset === 'api/status') {
        statusCount++;
        return reply(identity);
      }
      if (method === 'POST' && ['api/overview','api/logout'].includes(asset)) {
        const payload = JSON.parse(body);
        const mode = asset === 'api/logout' ? 'logout' : payload.mode;
        calls.push(mode);
        const fields = {token: 'mode,token', demo: 'mode', linked: 'mode', session: 'mode,session', logout: 'session'};
        if (Object.keys(payload).sort().join(',') !== fields[mode] ||
            !req.headers()['content-type']?.startsWith('application/json')) {
          faults.push('Invalid request envelope');
          return reply({error:'invalid_request'}, 400);
        }
        if (mode !== 'logout' && mode !== 'demo') {
          if (statusCount <= checkedAt) faults.push('Personal request without a fresh identity check');
          checkedAt = statusCount;
          if (onOverview) {
            const change = onOverview;
            onOverview = undefined;
            const denial = change();
            if (denial) return reply({error:denial}, denial);
          }
        }
        if (mode === 'logout' || mode === 'session') {
          if (!active || payload.session !== session) return reply({error:'unauthorized'}, 401);
          if (mode === 'logout') {
            active = false;
            return reply({ok:true});
          }
        }
        if (mode === 'session') await holdRefresh;
        if (mode === 'token') {
          if (http) faults.push('Token submitted from an insecure context');
          if (payload.token !== token) return reply({error:'unauthorized'}, 401);
          active = true;
        }
        if (mode === 'linked' && !identity.linked) return reply({error:'unauthorized'}, 401);
        const personal = mode === 'token' || mode === 'session';
        const reader = identity.haUserId.startsWith('a') && !rebound ? 'student' : 'second';
        return reply({...data, account: mode === 'demo' ? 'demo' : reader,
          ...(mode === 'demo' ? {} : {haUserId:identity.haUserId}),
          mode: personal ? 'token' : mode, ...(mode === 'token' ? {session, ttl:900} : {})});
      }
    }
    faults.push('Unexpected request outside the Ingress route allowlist');
    return route.abort();
  });

  try {
    const page = await context.newPage();
    page.setDefaultTimeout(5000);
    page.on('pageerror', () => faults.push('Uncaught panel error'));
    page.on('console', message => { if (containsSecret(message.text())) faults.push('Secret logged'); });
    page.on('dialog', async d => { faults.push('Unexpected JavaScript dialog'); await d.dismiss(); });
    if (width === 390) await page.clock.install();
    await page.goto(origin + '/_shell', {waitUntil:'networkidle'});
    const frame = page.frames().find(f => f.url() === base);
    assert.ok(frame, 'Panel did not load at the nested Ingress path');
    const el = selector => frame.locator(selector);
    const click = selector => el(selector).click();
    const shown = selector => el(selector).waitFor({state:'visible'});
    async function checkLayout(name) {
      const clipped = await frame.evaluate(() => {
        const {documentElement: root, body} = document;
        return Math.max(root.scrollWidth, body.scrollWidth) - root.clientWidth;
      });
      assert.ok(clipped <= 1, name + ' overflows by ' + clipped + 'px at ' + width);
      assert.equal(await el('[data-test-mark]').count(), 0, 'Untrusted text parsed as HTML');
    }
    async function checkPrivacy() {
      assert.equal(await frame.evaluate(values => {
        const text = JSON.stringify([location.href, history.state, document.documentElement.outerHTML,
          localStorage, sessionStorage, document.cookie, window.name, document.querySelector('#token')?.value]);
        return values.some(value => text.includes(value));
      }, secrets), false, 'Personal credentials left in the page, URL, history or browser storage');
      assert.equal(containsSecret(JSON.stringify(await context.storageState({indexedDB:true}))), false);
    }
    async function checkDraft() {
      if (http) {
        assert.equal(await el('#generate').count(), 0);
        return;
      }
      const before = requests;
      const fields = el('#draftFolders'), yaml = el('.draft .code');
      assert.equal(await fields.inputValue(), 'starter');
      await el('#draftReader').fill('reader');
      for (const bad of ['rf, rf','starter,starter-rf','starter-world,starter','none,x']) {
        await fields.fill(bad);
        await click('#generate');
        await shown('.draft [role="alert"]');
        assert.equal(await yaml.count(), 0, 'Invalid folder grants produced a draft');
        assert.equal(await frame.evaluate(() => document.activeElement.id), 'draftFolders');
      }
      await fields.fill('starter');
      for (const leave of ['#discard', '[data-tab="overview"]']) {
        await click('#generate');
        await shown('#discard');
        // Validate the draft in the browser. Do not copy its value to Node or a test log.
        assert.ok(await yaml.evaluate(node =>
          /^- id: "reader"\n  folders: "starter"\n  token: "[a-f0-9]{64}"$/.test(node.textContent)));
        await checkLayout('draft');
        await click(leave);
        assert.equal(await yaml.count(), 0, 'Draft still in DOM after dismissal');
        assert.equal(await el('#discard').count(), 0);
      }
      assert.equal(requests, before, 'Draft generation must be local');
      await checkPrivacy();
    }
    async function signout() {
      await click('#signout');
      await shown('#home');
      assert.equal(await el('#report').isVisible(), false);
      assert.equal(await el('#token').inputValue(), '');
      assert.equal(await el('#report .entry').count(), 0, 'Private cards survived sign-out');
      await checkPrivacy();
    }
    async function checkWelcome() {
      await shown('#home');
      await frame.waitForFunction(id => document.getElementById('ownId').textContent.includes(id)
        && !document.getElementById('demo').disabled, identity.haUserId);
      assert.equal(await el('#linked').isVisible(), identity.linked);
      assert.equal(await el('#report .entry').count(), 0, 'Previous reader data in the DOM');
      assert.equal(await el('#reader').textContent(), '');
      await click('#identity summary');
      assert.equal(await el('#ownId code').innerText(), identity.haUserId);
      await click('#identity summary');
      await checkPrivacy();
    }
    // A headless browser does not reliably background tabs on every platform.
    async function visibility(hidden) {
      await frame.evaluate(value => {
        Object.defineProperty(document, 'hidden', {configurable:true, value});
        Object.defineProperty(document, 'visibilityState', {configurable:true, value:value ? 'hidden' : 'visible'});
        document.dispatchEvent(new Event('visibilitychange'));
      }, hidden);
      if (hidden) {
        assert.equal(await el('#ownId').textContent(), '');
        assert.equal(await el('#report .entry').count(), 0, 'Private cards remained while hidden');
      }
    }
    async function checkLinkedIdentity() {
      await click('#linked');
      await shown('#report');
      assert.match(await el('#reader').innerText(), /student/i);
      await click('[data-tab="model"]');
      await visibility(true);
      data.preview[0].title = 'After returning to the panel';
      const previous = calls.length;
      await visibility(false);
      await shown('#model');
      await frame.waitForFunction(title => document.querySelector('#model h3')?.textContent === title, data.preview[0].title);
      assert.deepEqual(calls.slice(previous), ['linked'], 'Returning should reload exactly one report');

      // Never enter a different reader automatically, even if both users are linked.
      await visibility(true);
      const before = calls.length;
      identity.haUserId = 'c'.repeat(32);
      await visibility(false);
      await checkWelcome();
      assert.equal(calls.length, before, 'New identity needs an explicit sign-in');
      await click('#linked');
      await shown('#report');
      assert.match(await el('#reader').innerText(), /second/i);

      // The account changes while the report is open. Logout must fetch the new ID.
      identity.haUserId = 'a'.repeat(32);
      await signout();
      await checkWelcome();
      await click('#linked');
      await shown('#report');

      // Reassigning the same HA user to a different reader requires a fresh login too.
      rebound = true;
      await click('#refresh');
      await checkWelcome();
      rebound = false;
      await click('#linked');
      await shown('#report');

      // Change between the status response and the successful report response.
      onOverview = () => { identity.haUserId = 'c'.repeat(32); };
      await click('#refresh');
      await checkWelcome();
      await click('#linked');
      await shown('#report');
      onOverview = () => 403;
      await click('#refresh');
      await shown('#error');
      await checkWelcome();

      // A revoked binding returns 401. The old ID and sign-in option must disappear.
      await click('#linked');
      await shown('#report');
      onOverview = () => {
        identity.haUserId = 'd'.repeat(32);
        identity.linked = false;
        return 401;
      };
      await click('#refresh');
      await checkWelcome();
      assert.ok(!(await el('#ownId').textContent()).includes('c'.repeat(32)));

      // Chromium may choose not to cache a page. Also exercise the persisted lifecycle directly.
      identity.linked = true;
      await frame.goto(base, {waitUntil:'networkidle'});
      await click('#linked');
      await shown('#report');
      await frame.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted:true})));
      assert.equal(await el('#report .entry').count(), 0);
      assert.equal(await el('#ownId').textContent(), '');
      identity.haUserId = 'e'.repeat(32);
      await frame.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted:true})));
      await checkWelcome();
    }
    async function inspectReport() {
      await shown('#report');
      assert.equal(await el('#home').isVisible(), false);
      assert.equal(await el('#heading').innerText(), locale.startsWith('cs') ? 'Moje čtení' : 'My reading');
      for (const tab of ['overview','library','model','setup']) {
        await click('[data-tab="' + tab + '"]');
        await shown('#' + tab);
        assert.equal(await el('[aria-current="page"]').getAttribute('data-tab'), tab);
        await checkLayout(tab);
      }
      assert.equal(await el('#model .entry h3').first().textContent(), data.preview[0].title);
      assert.ok((await el('#library .tags').innerText()).includes(data.topTags[0].term));
      assert.deepEqual(await el('#overview .metric b').allTextContents(), ['12','7','3','63 %']);
      await checkPrivacy();
    }

    assert.equal(await frame.evaluate(() => isSecureContext), !http);
    await shown('#home');
    assert.equal(await el('#token').getAttribute('type'), 'password');
    assert.equal(await el('#linked').isVisible() && await el('#linked').isEnabled(), linked);
    assert.deepEqual(calls, [], 'Overview must wait for an explicit choice');
    await checkLayout('home');
    const language = () => frame.evaluate(() => document.documentElement.lang.split('-')[0]);
    const start = await language();
    assert.match(start, /^(cs|en)$/);
    await click('#lang');
    assert.equal(await language(), start === 'cs' ? 'en' : 'cs');
    await checkLayout('home translated');
    if ((await language()) !== locale.split('-')[0]) await click('#lang');

    if (http) assert.ok(!await el('#token').isVisible() || !await el('#token').isEditable(),
      'Personal token entry available over HTTP');
    await click('#demo');
    await inspectReport();
    assert.equal(calls.at(-1), 'demo');
    await checkDraft();
    await signout();

    if (linked) await checkLinkedIdentity();
    if (!http && !linked) {
      await el('#token').fill(invalid);
      await click('#login');
      await shown('#error');
      assert.equal(await el('#report').isVisible(), false);
      assert.equal(containsSecret(await el('#error').textContent()), false);
      await checkPrivacy();
      await el('#token').fill(token);
      await click('#login');
      await inspectReport();
      assert.ok(active);
      const refreshed = page.waitForResponse(base + 'api/overview');
      await click('#refresh');
      await refreshed;
      await el('#report[aria-busy="false"]').waitFor();
      assert.equal(calls.at(-1), 'session');
      const logout = page.waitForResponse(base + 'api/logout');
      await signout();
      await logout;
      assert.deepEqual(calls.slice(-4), ['token','token','session','logout']);
      assert.equal(active, false, 'Sign-out left the server-side session active');
      await frame.goto(base, {waitUntil:'networkidle'});
      await shown('#home');
      assert.equal(calls.at(-1), 'logout', 'Page silently signed in after reload');
      await checkPrivacy();

      if (width === 390 || width === 1366) {
        await el('#token').fill(token);
        await click('#login');
        await shown('#report');
        const closed = page.waitForResponse(base + 'api/logout');
        if (width === 390) {
          await page.clock.fastForward(901000);
          await shown('#error');
        } else {
          // A slow refresh must never restore the dashboard after sign-out.
          let release;
          holdRefresh = new Promise(resolve => { release = resolve; });
          const refreshing = page.waitForRequest(base + 'api/overview');
          await click('#refresh');
          await refreshing;
          try { await signout(); } finally { release(); }
        }
        await closed;
        await shown('#home');
        assert.equal(active, false);
        assert.equal(await el('#report .entry').count(), 0);
        await checkPrivacy();
      }
    }
    assert.deepEqual(faults, []);
    console.log(width + 'x' + height + ' ' + locale + ' ' + (http ? 'HTTP' : 'HTTPS') + ' passed');
  } finally {
    await context.close();
  }
}

async function main() {
  const options = {headless:true};
  if (process.env.QA_CHROME) options.executablePath = process.env.QA_CHROME;
  const browser = await chromium.launch(options);
  try {
    for (const settings of [
      {width:320, height:640, locale:'cs-CZ'},
      {width:390, height:844, locale:'en-GB'},
      {width:1366, height:900, locale:'cs-CZ'},
      {width:1280, height:800, locale:'en-US', linked:true},
      {width:360, height:740, locale:'cs-CZ', linked:true, http:true}
    ]) await scenario(browser, settings);
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(String(error.stack || error).replace(/[0-9a-f]{48,}/gi, '[redacted]'));
  process.exitCode = 1;
});
