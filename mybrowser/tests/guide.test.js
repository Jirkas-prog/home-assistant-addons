'use strict';

// node --test mybrowser/tests/guide.test.js
// Set MYBROWSER_TEST_CHROMIUM to a Chromium executable and provide Playwright
// to also check rendered text and a mobile viewport against the loopback fixture.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const { setTimeout: delay } = require('node:timers/promises');

async function freePort() {
  const socket = http.createServer().listen(0, '127.0.0.1');
  await once(socket, 'listening');
  const port = socket.address().port;
  await new Promise(resolve => socket.close(resolve));
  return port;
}

test('the stock guide follows panel language; edited pages survive switching and restarts', { timeout: 120000 }, async t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'mybrowser-lang-'));
  const share = path.join(root, 'share');
  fs.mkdirSync(share);
  const uiPort = await freePort();
  let webPort;
  do { webPort = await freePort(); } while (webPort === uiPort);
  const panel = 'http://127.0.0.1:' + uiPort + '/api/hassio_ingress/test';
  const web = 'http://127.0.0.1:' + webPort;
  const guide = web + '/mybrowser-guide/';
  const embedded = panel + '/api/gateway/mybrowser-guide/';
  fs.writeFileSync(path.join(root, 'options.json'), JSON.stringify({
    default_root: share, allowed_roots: [share], gateway_port: webPort, startup_delay: 0, language: 'cs'
  }));

  let app, browser, browserPage;
  async function stop() {
    if (app?.exitCode === null && app.signalCode === null) {
      const closed = once(app, 'close');
      app.kill();
      await closed;
    }
  }
  t.after(async () => {
    try {
      await browserPage?.close();
      await browser?.close();
    } finally {
      await stop();
      await fs.promises.rm(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 150 });
    }
  });
  async function start() {
    app = spawn(process.execPath, [path.join(__dirname, '../server.js')], {
      stdio: 'ignore', windowsHide: true,
      env: { ...process.env, DATA_DIR: root, OPTIONS_FILE: path.join(root, 'options.json'),
        UI_PORT: String(uiPort), GATEWAY_PORT: String(webPort), UI_HOST: '127.0.0.1',
        GATEWAY_HOST: '127.0.0.1', ALLOW_LOCAL_UI: '1', DISABLE_BUNDLED_GUIDE: '0' }
    });
    for (let i=0; i<150; i++) {
      if (app.exitCode !== null) assert.fail('MyBrowser stopped before accepting requests');
      try { if ((await fetch(guide)).ok) return; } catch {}
      await delay(80);
    }
    assert.fail('Guide unavailable');
  }
  async function language(value) {
    const response = await fetch(panel+'/api/settings/language', {
      method:'PATCH', headers:{'content-type':'application/json'}, body:JSON.stringify({language:value})
    });
    assert.equal(response.status, 200);
  }
  async function check(lang) {
    const cs = lang==='cs';
    if (browserPage) {
      await browserPage.goto(embedded);
      assert.equal(await browserPage.locator('html').getAttribute('lang'), lang);
      assert.equal(await browserPage.locator('h1').innerText(),
        cs ? 'Všechny weby na jednom místě.' : 'All your websites in one place.');
      assert.ok(await browserPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth+1));
      await browserPage.goto(web+'/not-a-site/');
      assert.ok((await browserPage.locator('body').textContent()).includes(cs ? 'web nenalezen' : 'website not found'));
      await browserPage.goto(panel+'/', {waitUntil:'domcontentloaded'});
      await browserPage.waitForFunction(value => document.getElementById('editButton')?.textContent === value,
        cs ? 'Upravit panel' : 'Edit panel');
    }
    const body = await (await fetch(guide)).text();
    const meta = await fetch(guide,{method:'HEAD'});
    assert.equal(Number(meta.headers.get('content-length')), Buffer.byteLength(body));
    assert.equal(body, await (await fetch(embedded)).text());
    assert.match(body, cs ? /První web ve třech krocích/ : /Your first website in three steps/);
    assert.ok(body.includes('<html lang="'+lang+'">'));
    assert.match(await (await fetch(web+'/')).text(),cs ? /Weby dostupné/ : /Websites available/);
    const missing = await fetch(web+'/not-a-site/');
    assert.equal(missing.status,404);
    assert.equal(await missing.text(),cs ? '404 – web nenalezen' : '404 – website not found');
    const page = await fetch(guide+'missing.png');
    assert.equal(page.status,404);
    assert.equal(await page.text(),cs ? '404 – stránka nenalezena' : '404 – page not found');
    assert.match(await (await fetch(panel+'/')).text(), cs ? /Upravit panel/ : /Edit panel/);
    assert.match(await (await fetch(panel+'/?manage=1')).text(),cs ? /Jazyk rozhraní/ : /Interface language/);
  }
  await start();
  const file = path.join((await (await fetch(panel+'/api/state')).json()).sites[0].path, 'index.html');
  const original = fs.readFileSync(file);
  if (process.env.MYBROWSER_TEST_CHROMIUM) {
    browser = await require('playwright').chromium.launch({executablePath:process.env.MYBROWSER_TEST_CHROMIUM});
    browserPage = await browser.newPage({viewport:{width:390,height:844},serviceWorkers:'block'});
    browserPage.setDefaultTimeout(10000);
    await browserPage.route('**/*', route => {
      const url = new URL(route.request().url());
      const local = url.origin === web || url.origin === new URL(panel).origin;
      return local && !url.pathname.includes('/brave/') && !url.pathname.includes('/api/panel/open')
        ? route.continue() : route.abort();
    });
  }
  await check('cs');
  await language('en');
  await check('en');
  await stop();
  await start();
  await check('en');
  await language('cs');
  await check('cs');
  assert.deepEqual(fs.readFileSync(file), original);
  // A change of exactly the same byte length must still disable localization.
  const edited = original.toString().replace('MyBrowser Guide', 'MyBrowser Notes');
  assert.equal(Buffer.byteLength(edited), original.length);
  fs.writeFileSync(file,edited);
  assert.equal(await (await fetch(guide)).text(),edited);
  await stop();
  await start();
  assert.equal(await (await fetch(embedded)).text(),edited);
  await language('en');
  assert.equal(await (await fetch(guide)).text(),edited);
  assert.equal(fs.readFileSync(file,'utf8'),edited);
});
