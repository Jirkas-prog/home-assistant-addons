'use strict';

// From the repository root, with Python requirements, Playwright and Chromium:
// node --test fastshare_play/tests/language_ui.cjs
const { chromium } = require('playwright');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const { createInterface } = require('node:readline');
const path = require('node:path');
const os = require('node:os');
const fs = require('node:fs');

async function service(cwd, addon, mode) {
  const child = spawn(process.env.PYTHON || 'python',
    ['-B', path.join(__dirname, 'serve_languages.py'), addon, mode],
    { cwd, windowsHide:true, stdio:['pipe','pipe','inherit'] });
  const done = once(child, 'close');
  const input = createInterface({ input:child.stdout });
  const firstLine = await Promise.race([once(input,'line'), done.then(() => [])]);
  input.close();
  assert.match(firstLine[0] || '', /^\d+$/, 'Local test service did not start');
  return {
    url:'http://127.0.0.1:'+firstLine[0],
    async close() {
      child.stdin.end('\n');
      assert.equal((await done)[0],0);
    }
  };
}

let browser;
test.before(async () => {
  const options = process.env.TEST_CHROMIUM ? {executablePath:process.env.TEST_CHROMIUM} : {};
  browser = await chromium.launch(options);
});
test.after(async () => { await browser?.close(); });

test.describe('Isolated language profiles', {concurrency: 2}, () => {
  for (const addon of ['fastshare_play','workflow_fastshare']) {
    for (const mode of ['clean','upgrade']) {
      test(addon+' '+mode+' CS → EN → process restart → CS', {timeout:100000}, async t => {
        const play = addon==='fastshare_play';
        const cwd = fs.mkdtempSync(path.join(os.tmpdir(),'fastshare-lang-'));
        let server, page;
        t.after(async () => {
          await page?.close();
          await server?.close();
          await fs.promises.rm(cwd,{recursive:true,force:true,maxRetries:10,retryDelay:150});
        });
        server = await service(cwd,addon,mode);
        page = await browser.newPage({ viewport:{width:390,height:844},serviceWorkers:'block' });
        page.setDefaultTimeout(15000);
        const errors = [];
        page.on('pageerror', err => errors.push(err.name));
        await page.route('**/*', route =>
          new URL(route.request().url()).origin===server.url ? route.continue() : route.abort());
        const find = sel => page.locator(sel);
        async function waitText(selector, expected) {
          await page.waitForFunction(([s,v]) => document.querySelector(s)?.textContent.trim()===v,
            [selector,expected]);
        }
        async function queue(change, lang) {
          await page.goto(server.url+'/');
          await find('#queue > .queue-empty').waitFor();
          if (change) {
            await find('[data-panel="settings"]').click();
            await find('#language-settings select').selectOption(lang);
            await find('#language-settings button').click();
            await page.waitForFunction(lang => document.documentElement.lang===lang,lang);
            await find('[data-panel="overview"]').click();
          }
          const cs = lang==='cs';
          await waitText('#queue > .queue-empty b',cs?'Ve frontě je zatím klid':'The queue is quiet for now');
          assert.equal(await find('html').getAttribute('lang'),lang);
          const initial = await find('#pause').textContent();
          await page.route('**/api/settings', route => route.fulfill({
            status:400, json:{error:'Invalid request.'}
          }), {times:1});
          await find('#pause').click();
          await waitText('#toast',cs?'Neplatný požadavek.':'Invalid request.');
          assert.equal(await find('#pause').textContent(),initial);
          await find('#pause').click();
          const choices = cs ? ['Pozastavit frontu','Pokračovat ve stahování'] : ['Pause queue','Resume downloads'];
          assert.ok(choices.includes(initial));
          await waitText('#pause',choices.find(s=>s!==initial));
          await find('#pause').click();
          await waitText('#pause',initial);
          assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth+1),true);
          await page.evaluate(() => {
            const editor = document.createElement('workflow-fastshare-editor');
            editor.id='lang-editor';
            document.body.append(editor);
            editor.setConfig({title:'Settings',rows:'auto'});
          });
          for (const code of ['cs','en','cs']) {
            await page.evaluate(code => {document.getElementById('lang-editor').hass={language:code};},code);
            const title = await find('#lang-editor label').first().textContent();
            assert.equal(title.trim(),code==='cs'?'Název':'Title');
            assert.equal(await find('#lang-editor input[name=title]').inputValue(),'Settings');
          }
          await page.evaluate(()=>document.getElementById('lang-editor').remove());
          // A filename matching a translated label is still user content.
          await page.evaluate(() => {
            const label = document.createElement('div');
            label.id = 'language-job';
            label.className = 'job-title';
            label.innerHTML = '<b>Settings</b><button aria-label="Move to front">↑</button>';
            document.body.append(label);
          });
          await page.waitForFunction(value =>
            document.querySelector('#language-job button').getAttribute('aria-label')===value,
            cs?'Přesunout na začátek':'Move to front');
          assert.equal(await find('#language-job b').textContent(),'Settings');
          await page.evaluate(()=>document.getElementById('language-job').remove());
        }
        async function cinema(change,lang) {
          await page.goto(server.url+'/cinema/');
          await find('#settingsButton').waitFor();
          if (change) {
            await find('#settingsButton').click();
            await find('#settingsForm select[name=language]').selectOption(lang);
            await find('#settingsForm button:not([type=button])').last().click();
          }
          const cs = lang==='cs';
          await page.waitForFunction(lang => document.documentElement.lang===lang,lang);
          for (const [sel, english, czech] of [
            ['#hero','Featured movie','Vybraný film'],
            ['.stats','Library statistics','Statistiky knihovny'],
            ['#views','Library views','Zobrazení knihovny']
          ]) assert.equal(await find(sel).getAttribute('aria-label'),cs?czech:english);
          assert.equal(await find('#galleryImage').getAttribute('alt'),cs?'Obrázek k filmu':'Movie artwork');
          if (mode==='upgrade') {
            await find('.movie-card').first().waitFor();
            assert.equal(await find('.movie-card h3').first().textContent(),'Settings');
          } else await find('#empty').waitFor();
          assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth+1),true);
        }

        await queue(true,'cs');
        if (play) {
          await cinema(false,'cs');
          await cinema(true,'en');
          await queue(false,'en');
        } else await queue(true,'en');
        await page.goto('about:blank');
        await server.close();
        server = null;
        server = await service(cwd,addon,mode);
        await queue(false,'en');
        if (play) await cinema(false,'en');
        await queue(true,'cs');
        if (play) await cinema(false,'cs');
        if (mode==='upgrade') {
          const dir=path.join(cwd,'test-state',...(play?['downloader']:[]),'movies');
          assert.equal(fs.readFileSync(path.join(dir,'Settings.2020.mp4'),'utf8'),'local sample');
          assert.equal(fs.readFileSync(path.join(dir,'Settings.2020.cs.srt'),'utf8'),
            '1\n00:00:00,000 --> 00:00:01,000\nSettings\n');
        }
        assert.deepEqual(errors,[]);
      });
    }
  }
});
