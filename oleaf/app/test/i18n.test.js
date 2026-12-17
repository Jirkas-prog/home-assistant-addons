'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const messages = require('../public/assets/locales');
const { t, languageContext } = require('../lib/i18n');

test('English messages preserve placeholders and do not translate substituted user data', () => {
  const tokens = (s) => [...s.matchAll(/\{\d+\}/g)].map((m) => m[0]).sort();
  for (const [cs, en] of Object.entries(messages.en)) {
    assert.ok(en.trim(), cs);
    assert.deepEqual(tokens(en), tokens(cs), cs);
  }
  assert.equal(messages.translate('Připnout {0}', ['Nastavení {1} <document>'], 'en'), 'Pin Nastavení {1} <document>');
  assert.equal(messages.translate('Připnout {0}', ['Nastavení'], 'cs'), 'Připnout Nastavení');
});

test('all explicit application translation keys exist in the offline catalog', () => {
  const app = path.join(__dirname, '..');
  const files = ['server.js', ...['app', 'projects', 'layout', 'i18n'].map((name) => `public/assets/${name}.js`),
    ...fs.readdirSync(path.join(app, 'lib')).filter((name) => name.endsWith('.js')).map((name) => `lib/${name}`)];
  for (const file of files) {
    const source = fs.readFileSync(path.join(app, file), 'utf8');
    for (const match of source.matchAll(/\bt\((['"])([^\n]*?)\1(?:,|\))/g)) {
      assert.ok(Object.hasOwn(messages.en, match[2]), `${file}: ${match[2]}`);
    }
  }
});

test('overlapping requests keep separate languages', async () => {
  const run = (language, delay) => languageContext.run(language, async () => {
    await new Promise((resolve) => setTimeout(resolve, delay));
    return t('Nesprávné jméno nebo heslo.');
  });
  assert.deepEqual(await Promise.all([run('cs', 15), run('en', 1)]), ['Nesprávné jméno nebo heslo.', 'Incorrect username or password.']);
  assert.equal(t('Připraveno'), 'Připraveno');
});

test('clean and migrated browser profiles retain Czech by default and restore an explicit language', () => {
  const script = fs.readFileSync(path.join(__dirname, '../public/assets/i18n.js'), 'utf8');
  for (const saved of [null, 'invalid', 'en', 'cs']) {
    const storage = new Map([['oleafAppearance', '{"theme":"midnight","fontSize":17}']]);
    if (saved !== null) storage.set('oleafLanguage', saved);
    const load = () => {
      const context = vm.createContext({ OLeafMessages: messages, Intl, NodeFilter: { SHOW_TEXT: 4 },
        localStorage: { getItem: (key) => storage.get(key), setItem: (key, value) => storage.set(key, value) },
        document: { documentElement: {}, body: { querySelectorAll: () => [] }, createTreeWalker: () => ({ nextNode: () => false }), getElementById: () => ({}) },
      });
      vm.runInContext(script, context);
      return context;
    };
    let context = load();
    assert.equal(vm.runInContext('OLeafI18n.language', context), saved === 'en' ? 'en' : 'cs');
    for (const language of ['cs', 'en', 'cs']) {
      vm.runInContext(`OLeafI18n.setLanguage('${language}')`, context);
      context = load();
      assert.equal(vm.runInContext('OLeafI18n.language', context), language);
      assert.equal(vm.runInContext('document.documentElement.lang', context), language);
    }
    assert.equal(storage.get('oleafAppearance'), '{"theme":"midnight","fontSize":17}');
  }
});
