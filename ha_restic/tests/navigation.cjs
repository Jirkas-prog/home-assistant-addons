// Generate the three offline fixtures with python -B scripts/preview.py first.
const assert = require('node:assert/strict');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');

const preview = name => pathToFileURL(
  path.join(__dirname, '..', 'artifacts', `Restic-Backup-${name}.html`)
).href;
const menu = '[data-go=menu].menu-button';

async function current(page, section) {
  const active = page.locator('#rail [aria-current=page]');
  await active.waitFor({ state: 'attached' });
  assert.equal(await active.getAttribute('data-go'), section);
  assert.equal(await page.locator('#workspace').getAttribute('aria-busy'), 'false');
  await fits(page, section);
}

async function fits(page, step) {
  const overflow = await page.evaluate(() => {
    const root = document.documentElement;
    return [root, ...document.querySelectorAll('dialog[open], #workspace, #rail')]
      .filter(el => el.scrollWidth > el.clientWidth + 1)
      .map(el => [el.id || el.tagName, el.scrollWidth, el.clientWidth]);
  });
  assert.deepEqual(overflow, [], `${step} overflows: ${JSON.stringify(overflow)}`);
}

async function expanded(page, expected) {
  assert.equal(await page.locator(menu).getAttribute('aria-expanded'), String(expected));
  assert.equal(await page.locator('body.menu-open').count(), Number(expected));
}

async function openMenu(page) {
  await expanded(page, false);
  await page.locator(menu).click();
  await expanded(page, true);
}

async function search(page, value, section) {
  await page.keyboard.press('Control+k');
  const input = page.locator('.find input');
  await input.waitFor();
  assert(await input.evaluate(el => el === document.activeElement));
  await input.fill(value);
  await input.press('Enter');
  await current(page, section);
}

async function dashboard(page, lang, mobile) {
  await page.goto(preview('demo'));
  await current(page, 'home');
  assert.equal(await page.locator('html').getAttribute('lang'), lang);
  assert.equal(await page.locator(menu).isVisible(), mobile);
  if (mobile) {
    await openMenu(page);
    await page.keyboard.press('Escape');
    await expanded(page, false);
  }
  for (const section of ['drives', 'plan', 'history', 'recover', 'guide', 'home', 'settings']) {
    if (mobile) await openMenu(page);
    await page.locator(`#rail button[data-go="${section}"]`).click();
    if (mobile) await expanded(page, false);
    await current(page, section);
  }
  const details = page.locator('#workspace details').first();
  const wasOpen = await details.evaluate(el => el.open);
  await details.locator('summary').first().click();
  assert.equal(await details.evaluate(el => el.open), !wasOpen);
  await fits(page, 'settings disclosure');

  const choice = id => page.locator('#workspace [data-go="' + id + '"]');
  await choice(lang === 'cs' ? 'language-en' : 'language-cs').click();
  assert.equal(await page.locator('html').getAttribute('lang'), lang === 'cs' ? 'en' : 'cs');
  await choice('language-' + lang).click();
  await page.locator('#theme-options summary').click();
  await choice('theme-light').click();
  assert.equal(await choice('theme-light').getAttribute('aria-pressed'), 'true');
  await choice('theme-dark').click();
  await page.keyboard.press('Control+k');
  const finder = page.locator('.find input');
  await finder.fill(lang === 'cs' ? 'zalo' : 'back');
  await finder.press('ArrowDown');
  assert(await page.locator('#matches button').first().evaluate(el => el === document.activeElement));
  await page.keyboard.press('Escape');
  assert(await page.locator('#matches').isHidden());
  await current(page, 'settings');

  if (lang === 'cs') await search(page, 'spravce', 'drives');
  await search(page, 'ab184e72', 'history');
  const rows = page.locator('#workspace .history-line');
  assert.equal(await rows.count(), 1);
  assert.match(await rows.textContent(), /ab184e72/);
  await page.locator('.filter-line [data-go=history]').click();
  assert.equal(await rows.count(), 8);

  const other = lang === 'cs' ? 'en' : 'cs';
  await page.locator('#mast [data-go=language]').click();
  await page.locator('#mast [data-go=theme]').click();
  assert.equal(await page.locator('html').getAttribute('lang'), other);
  assert(await page.locator('body.light').count());
  const context = page.context();
  await page.close();
  const reopened = await context.newPage();
  await reopened.goto(preview('demo'));
  await current(reopened, 'home');
  assert.equal(await reopened.locator('html').getAttribute('lang'), other);
  assert(await reopened.locator('body.light').count());
  await reopened.locator('#mast [data-go=language]').click();
  await reopened.locator('#mast [data-go=theme]').click();
  assert.equal(await reopened.locator('html').getAttribute('lang'), lang);
  assert(await reopened.locator('body.dark').count());
  return reopened;
}

async function setup(page) {
  await page.goto(preview('setup'));
  await current(page, 'wizard');
  const next = page.locator('#workspace [data-go=next]');
  await next.click();
  assert.equal(await page.inputValue('#source'), '/media/Data_4TB');
  assert.equal(await page.inputValue('#target'), '/share/Backup_6TB');
  await fits(page, 'drive selection');
  await next.click();
  assert.equal(await page.inputValue('#schedule'), '01:00');
  assert.equal(await page.inputValue('#reserve_gb'), '50');
  await next.click();
  assert(await next.isDisabled());
  await page.check('#accepted');
  assert(await next.isEnabled());
  await fits(page, 'setup review');
}

async function replacement(page) {
  await page.goto(preview('replacement'));
  await page.locator('#workspace [data-go=pair-replace-0]').click();
  const dialog = page.locator('dialog[open]');
  const write = dialog.locator('[data-go=write-replacement]');
  for (const target of ['/share/Small_2TB', '/share/Restore_4TB']) {
    await dialog.locator('#destination').selectOption(target);
    await dialog.locator('[data-go=restore-submit]').click();
    await dialog.locator('.replacement-sizes').waitFor();
    assert((await dialog.locator('.summary-pair').textContent()).includes(target));
    await fits(page, target);
    if (target === '/share/Small_2TB') {
      assert.equal(await write.count(), 0);
      assert.equal(await dialog.locator('#confirm-replacement').count(), 0);
      await dialog.locator('[data-go=change-replacement]').click();
    } else {
      assert(await write.isDisabled());
      await dialog.locator('#confirm-replacement').check();
      assert(await write.isEnabled());
    }
  }
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined, headless: true });
  try {
    for (const locale of ['cs-CZ', 'en-US']) for (const width of [1366, 390, 320]) {
      const context = await browser.newContext({ locale, viewport: { width, height: 820 }, offline: true });
      context.setDefaultTimeout(6000);
      const errors = [];
      context.on('page', page => {
        page.on('pageerror', err => errors.push(err.message));
        page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
      });
      try {
        const page = await dashboard(await context.newPage(), locale.slice(0, 2), width < 600);
        await setup(page);
        await replacement(page);
        assert.deepEqual(errors, []);
        console.log(`Offline navigation, setup and replacement OK (${locale}, ${width}px)`);
      } catch (error) {
        console.error(locale, width, errors);
        throw error;
      } finally {
        await context.close();
      }
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
