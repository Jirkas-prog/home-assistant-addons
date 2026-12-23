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
  progress: {opened: 12, rated: 7, hearts: 3, correct: 7, attempts: 10},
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
  const secret = randomBytes(24).toString('hex');
  const account = 'u' + randomBytes(16).toString('hex');
  const secrets = [secret,account];
  const containsSecret = value => secrets.some(s => String(value).includes(s));
  const context = await browser.newContext({locale, viewport: {width, height},
    isMobile: width < 600, hasTouch: width < 600, serviceWorkers: 'block'});
  const faults = [], calls = [];
  const identity = linked ? {version:'test',linked:true,haUserId:'a'.repeat(32)}
    : {version:'test',admin:true,pin:'b'.repeat(64)};
  const user = {id:account,name:'Daniela',hasPassword:true,folders:['starter']};
  const directory = {users:[user],folders:[{id:'starter',name:'starter',alias:'',parent:'',kind:'fun',count:24,issue:'',editable:false,revision:0}]};
  const sessions = new Map();
  let holdRefresh, denied = false, writeRequests = 0, afterRequest, statusCount = 0;
  const data = structuredClone(report);
  const hostile = !http && !linked && width === 320;
  if (hostile) {
    data.preview[0].title = BADGE;
    data.topTags.unshift({term: BADGE, cards: 7});
    data.tips.push({term: 'x'.repeat(48), cards: 1});
  }
  // Serve an embedded panel from a synthetic Ingress URL. No route reaches the network.
  await context.route('**/*', async route => {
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
      if (method === 'GET' && ['', 'password.js', 'panel.js', 'editor.js', 'client.js', 'panel.css', 'dock.jpg', 'reader/Inter.ttf'].includes(asset))
        return route.fulfill({path: path.join(APP, asset || 'panel.html')});
      if (method === 'GET' && asset === 'api/status') {
        statusCount++;
        return denied ? reply({},403) : reply(identity);
      }
      if (!linked && method === 'GET' && asset === 'api/studio') return reply(directory);
      if (!linked && method === 'GET' && asset === 'api/studio/password-key')
        return reply({challenge:'browser-fixture', publicKey:randomBytes(32).toString('base64')});
      if (method === 'POST' && ['api/overview','api/logout','api/studio/select','api/studio/users'].includes(asset)) {
        const payload = JSON.parse(body);
        const mode = asset === 'api/overview' ? payload.mode : asset.split('/').pop();
        calls.push(mode);
        const fields = {demo:'mode',linked:'mode',session:'mode,session',logout:'session',
          select:'account,invisible',users:'folders,name,op,verifier'};
        if (Object.keys(payload).sort().join(',') !== fields[mode] ||
            !req.headers()['content-type']?.startsWith('application/json') || body.includes(secret)) {
          faults.push('Invalid request envelope');
          return reply({},400);
        }
        if (mode === 'users') {
          writeRequests++;
          const {verifier} = payload;
          if (linked || payload.op !== 'create' || payload.name !== user.name ||
              Object.keys(verifier).sort().join(',') !== 'nonce,publicKey,sealed' ||
              Buffer.from(verifier.publicKey,'base64').length !== 32 ||
              Buffer.from(verifier.nonce,'base64').length !== 24 ||
              Buffer.from(verifier.sealed,'base64').length < 100) faults.push('Expected a sealed verifier');
          return reply({error:'already_exists'},409);
        }
        if (mode === 'select') {
          if (linked || payload.account !== account) return reply({},403);
          const session = randomBytes(32).toString('hex');
          secrets.push(session);
          const selected = {name:user.name,account,invisible:payload.invisible};
          sessions.set(session,selected);
          return reply({...selected,session,ttl:3600});
        }
        if (mode === 'logout') {
          sessions.delete(payload.session);
          return reply({ok:true});
        }
        const selected = sessions.get(payload.session);
        if (!linked && !selected) return reply({},401);
        const result = {...data,mode,...(selected || {account:mode === 'demo'?'demo':'qa',haUserId:identity.haUserId}),
          feedback:[{text:BADGE,receivedAt:1700000000000,context:{articleTitle:BADGE}}]};
        if (afterRequest) {
          const change = afterRequest;
          afterRequest = null;
          change(result);
        }
        await holdRefresh;
        return reply(result);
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
          localStorage, sessionStorage, document.cookie, window.name, document.querySelector('#userPassword')?.value]);
        return values.some(value => text.includes(value));
      }, secrets), false, 'Personal credentials left in the page, URL, history or browser storage');
      assert.equal(containsSecret(JSON.stringify(await context.storageState({indexedDB:true}))), false);
    }
    // A headless browser does not reliably background tabs on every platform.
    async function visibility(hidden) {
      await frame.evaluate(value => {
        Object.defineProperty(document, 'hidden', {configurable:true, value});
        Object.defineProperty(document, 'visibilityState', {configurable:true, value:value ? 'hidden' : 'visible'});
        document.dispatchEvent(new Event('visibilitychange'));
      }, hidden);
      if (hidden) {
        assert.equal(await el('#readerSelect option').count(),0);
        assert.equal(await el('#report .entry').count(), 0, 'Private cards remained while hidden');
      }
    }
    const tab = name => click('[data-tab='+name+']');
    const current = name => shown('[data-tab='+name+'][aria-current=page]');
    const inspectReport = async () => {
      await shown('#overview .metric.read b');
      for (const name of ['overview','library','model','setup']) {
        await tab(name);
        await current(name);
        await checkLayout(name);
      }
      assert.equal(await el('#model .entry h3').first().textContent(), data.preview[0].title);
      assert.ok((await el('#library .tags').textContent()).includes(data.topTags[0].term));
      assert.deepEqual(await el('#overview .metric b').allTextContents(), ['12','7','3','70 %']);
      const cs = locale.startsWith('cs');
      assert.equal(await el('#overview .metric.recall .metricName span').textContent(),
        cs ? 'Podíl správných odpovědí' : 'Correct answer rate');
      assert.equal(await el('#overview .metric.recall small').textContent(),
        cs ? 'Uhádl 7 · Neuhádl 3' : 'Correct 7 · Incorrect 3');
      assert.ok(await el('#overview .metric.recall').evaluate(box =>
        Array.from(box.querySelectorAll('small,.metricName')).every(x => x.scrollWidth <= x.clientWidth+1)));
      await checkPrivacy();
    };

    assert.equal(await frame.evaluate(() => isSecureContext), !http);
    assert.deepEqual(calls, [], 'Overview must wait for an explicit choice');
    assert.equal(await el('#token,#ownId,#pin').count(),0);
    await checkLayout('home');
    const language = () => frame.evaluate(() => document.documentElement.lang.split('-')[0]);
    assert.equal(await language(),'cs');
    await click('#lang');
    assert.equal(await language(),'en');
    await checkLayout('translated');
    if (locale.startsWith('cs')) await click('#lang');
    if (linked) {
      // Only test fixtures without the administrator directory offer these modes.
      await shown('#home');
      assert.equal(await el('[data-tab=content]').isVisible(),false);
      await click('#demo'); await inspectReport();
      assert.equal(await el('#openReader').isEnabled(),false);
      await click('#signout'); await shown('#linked');
      await click('#linked'); await inspectReport();
      await visibility(true);
      identity.haUserId = 'c'.repeat(32);
      await visibility(false); await shown('#linked');
      assert.deepEqual(calls,['demo','linked'],'A new HA user needs a fresh choice');
      afterRequest = result => {result.haUserId = 'f'.repeat(32);};
      await click('#linked'); await shown('#error');
      assert.equal(await el('#report').isVisible(),false);
      await click('#retry'); await shown('#linked');
      identity.linked = false;
      await frame.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true})));
      await frame.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true})));
      await shown('#demo');
      assert.equal(await el('#linked').isVisible(),false);
    } else {
      await current('users');
      await tab('content');await current('content');
      await shown('#newFolder');await shown('#folderSearch');
      await checkLayout('source-only directory');
      await el('#folderSearch').fill('zz-empty-directory');
      await shown('#newFolder');await checkLayout('empty directory filter');
      assert.equal(await el('#content [data-folder-id]:visible').count(),0);
      await tab('users');
      await click('#addUser'); await shown('#userDialog');
      assert.equal(await el('#userPassword').getAttribute('type'),'password');
      assert.equal(await el('#passwordHelp').evaluate(node=>node.classList.contains('warn')),http);
      await el('#userName').fill(user.name);
      await el('#userPassword').fill('too short'); await click('#saveUser');
      await shown('#formIssue'); assert.equal(writeRequests,0);
      await checkLayout('dialog');
      if (http || width === 1366) {
        // Run the packaged password converter, including its non-WebCrypto fallback.
        await el('#userPassword').fill(secret);
        await Promise.all([page.waitForResponse(base+'api/studio/users',{timeout:29000}),click('#saveUser')]);
        await shown('#formIssue'); assert.equal(writeRequests,1);
        assert.equal(await el('#userPassword').inputValue(),'');
        await checkPrivacy();
      }
      await click('#cancel');
      await tab('overview'); await inspectReport();
      await tab('feedback'); await checkLayout('feedback');
      assert.ok((await el('#feedback').textContent()).includes(BADGE));
      await checkPrivacy();
      await tab('setup');
      for (const theme of ['desk','dock','studio']) {
        await click('[data-skinchoice='+theme+']');
        assert.equal(await el('html').getAttribute('data-skin'),theme);
        await checkLayout(theme);
      }
      await tab('overview');
      assert.deepEqual(calls.slice(-2),['select','session']);
      await Promise.all([page.waitForResponse(base+'api/logout'),
        page.waitForResponse(base+'api/overview'),click('#refresh')]);
      await shown('#overview .metric.read b');
      assert.equal(sessions.size,1);
      const n = statusCount;
      if (width === 390) {
        const logout = page.waitForResponse(base+'api/logout');
        await page.clock.fastForward(3601000);
        await logout;
        await current('users');
        assert.equal(sessions.size,0);
        assert.equal(await el('#report .entry').count(),0);
        await tab('overview'); await shown('#overview .metric.read b');
      }
      if (width === 1366) {
        // A stale overview after suspension must not restore private data.
        let release;
        holdRefresh = new Promise(resolve => { release = resolve; });
        await Promise.all([page.waitForRequest(base+'api/overview'),click('#refresh')]);
        try { await visibility(true); } finally { release(); holdRefresh = null; }
      } else await visibility(true);
      await checkPrivacy();
      denied = true;
      await visibility(false); await shown('#error');
      assert.equal(await el('#report').isVisible(),false);
      assert.ok(statusCount > n);
      assert.equal(await el('.person,.entry').count(),0);
      assert.equal(sessions.size,0);
      denied = false;
      await click('#retry'); await current('users');
      assert.equal(await el('#invisible').getAttribute('aria-pressed'),'true');
      afterRequest = result => {result.account = 'another';};
      const beforeWarning = statusCount;
      await tab('overview'); await shown('#reportIssue');
      assert.ok(statusCount > beforeWarning, 'Recheck Studio access after an account mismatch');
      assert.equal(await el('#report .entry').count(),0);
      await checkPrivacy();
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
      {width:360, height:740, locale:'cs-CZ', linked:true, http:true},
      {width:375, height:800, locale:'cs-CZ', http:true}
    ]) await scenario(browser, settings);
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(String(error.stack || error).replace(/[0-9a-f]{48,}/gi, '[redacted]'));
  process.exitCode = 1;
});
