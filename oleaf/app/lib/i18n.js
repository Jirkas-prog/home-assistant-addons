'use strict';

const { AsyncLocalStorage } = require('node:async_hooks');
const { translate } = require('../public/assets/locales');
const languageContext = new AsyncLocalStorage();

// Request-local language prevents concurrent users from changing each other's messages.
function t(key, values) {
  return translate(key, values, languageContext.getStore() || 'cs');
}

module.exports = { t, languageContext };
