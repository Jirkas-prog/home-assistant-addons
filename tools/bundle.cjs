// npm install --no-save @noble/hashes@1.8.0 tweetnacl@1.0.3 esbuild@0.25.12
const path = require('node:path');
const esbuild = require('esbuild');
esbuild.buildSync({
  entryPoints:[path.join(__dirname, 'password-entry.js')],
  nodePaths: require('node:module').globalPaths,
  outfile:path.join(__dirname, '../install_knowledge/password.js'),
  banner:{js:'// Bundled offline. See THIRD_PARTY.md and tools/password-entry.js.'},
  format:'iife', bundle:true, platform:'browser', minify:true, legalComments:'inline', target:'es2020'
});
