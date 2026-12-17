const vscode = require('vscode');
const locale = (vscode.env.language || 'en').toLowerCase().split('-')[0];
const language = locale === 'cs' ? 'cs' : 'en';
const messages = language === 'cs' ? require('./package.nls.cs.json') : require('./package.nls.json');

function t(key, values = {}) {
  return messages[key].replace(/\{(\w+)\}/g, (_, name) => values[name]);
}

module.exports = { t, language };
