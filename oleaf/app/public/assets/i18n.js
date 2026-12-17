/* global OLeafMessages */
'use strict';

const OLeafI18n = (() => {
  let language = 'cs';
  try {
    const saved = localStorage.getItem('oleafLanguage');
    if (['cs', 'en'].includes(saved)) language = saved;
  } catch { /* Keep the established Czech default if storage is unavailable. */ }
  const locale = language === 'en' ? 'en-GB' : 'cs-CZ';
  document.documentElement.lang = language;
  return {
    language, locale,
    setLanguage(value) {
      if (!['cs', 'en'].includes(value)) throw new Error('Unsupported language');
      localStorage.setItem('oleafLanguage', value);
    },
    number(value, options) { return new Intl.NumberFormat(locale, options).format(value); },
    phase(value) {
      const pass = /^XeLaTeX — průchod (\d+)$/.exec(value || '');
      return pass ? t('XeLaTeX — průchod {0}', [pass[1]]) : t(value || 'Probíhá kompilace');
    },
  };
})();

function t(key, values) {
  return OLeafMessages.translate(key, values, OLeafI18n.language);
}

// Translate the static template once, before any project, account or document data
// is loaded. Dynamic UI messages use t() explicitly; user data is never traversed.
function translateTemplate() {
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (node.parentElement.closest('script, style, code, textarea')) continue;
    const key = node.nodeValue.trim();
    if (Object.hasOwn(OLeafMessages.en, key)) node.nodeValue = node.nodeValue.replace(key, t(key));
  }
  for (const element of document.body.querySelectorAll('*')) {
    for (const attribute of ['title', 'aria-label', 'placeholder', 'data-placeholder']) {
      if (element.hasAttribute(attribute)) element.setAttribute(attribute, t(element.getAttribute(attribute)));
    }
  }
  document.getElementById('ui-language').value = OLeafI18n.language;
}

translateTemplate();
