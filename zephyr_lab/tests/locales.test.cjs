const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const vm = require('node:vm');

const addon = path.resolve(__dirname, '..');
const workbench = path.join(addon, 'workbench');
const pkg = require(path.join(workbench, 'package.json'));
const en = require(path.join(workbench, 'package.nls.json'));
const cs = require(path.join(workbench, 'package.nls.cs.json'));

test('manifest and task catalogs agree in both languages', () => {
  assert.deepEqual(Object.keys(cs).sort(), Object.keys(en).sort());
  for (const [key, value] of Object.entries(en)) {
    assert.ok(cs[key].trim());
    assert.deepEqual(cs[key].match(/\{\w+\}/g)?.sort(), value.match(/\{\w+\}/g)?.sort());
  }
  for (const entry of [...pkg.contributes.commands, ...Object.values(pkg.contributes.configuration.properties)]) {
    const value = entry.title || entry.description;
    assert.match(value, /^%\w+%$/);
    assert.ok(en[value.slice(1, -1)]);
  }
});

function loadModule(name, imports) {
  const source = fs.readFileSync(path.join(workbench, name + '.js'), 'utf8');
  const fn = vm.runInThisContext('(function(require,module){' + source + '\n})', { filename: name });
  const result = { exports: {} };
  fn(key => Object.hasOwn(imports, key) ? imports[key] : require(key), result);
  return result.exports;
}

test('reloading the extension keeps the board and uses the IDE language on every task', async t => {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'zephyr-test-'));
  t.after(() => fs.rmSync(folder, { recursive: true, force: true }));
  fs.writeFileSync(path.join(folder, 'CMakeLists.txt'), 'find_package(Zephyr REQUIRED)\n');
  const state = new Map(), project = { fsPath: folder };
  for (const [language, catalog] of [['cs-CZ', cs], ['en', en], ['en', en], ['cs', cs]]) {
    const expected = language.startsWith('cs') ? 'cs' : 'en';
    const commands = {}, buttons = [], tasks = [], notices = [], picks = [];
    const disposable = { dispose() {} };
    const api = {
      env: { language }, StatusBarAlignment: { Left: 0 }, TaskRevealKind: { Always: 1 }, TaskPanelKind: { Shared: 1 },
      commands: { registerCommand: (id, cb) => { commands[id] = cb; return disposable; } },
      window: {
        createStatusBarItem: () => { const b = { show() {}, hide() {} }; buttons.push(b); return b; },
        showQuickPick: async (items, options) => { picks.push(options); return items[0]; },
        showErrorMessage: msg => notices.push(msg),
        onDidChangeActiveTextEditor: () => disposable,
      },
      workspace: { isTrusted: true, textDocuments: [], getWorkspaceFolder: () => ({uri:project}) },
      tasks: { taskExecutions: [], onDidStartTask: () => disposable, onDidEndTask: () => disposable, executeTask: task => tasks.push(task) },
      ProcessExecution: class { constructor(program,args,options) { Object.assign(this,{program,args,options}); } },
      Task: class { constructor(definition,scope,name,source,execution) { Object.assign(this,{definition,name,execution}); } },
    };
    const imports = { vscode:api,'./package.nls.json':en,'./package.nls.cs.json':cs };
    imports['./messages'] = loadModule('messages', imports);
    const ctx = {subscriptions:[], asAbsolutePath: key => path.join(workbench,key), workspaceState: {get: key=>state.get(key), update:(k,v)=>state.set(k,v)}};
    loadModule('folder-actions',imports).registerFolderActions(ctx);
    loadModule('markdown',imports).registerMarkdown(ctx);
    assert.equal(buttons[0].accessibilityInformation.label,catalog.stopTask);
    assert.equal(buttons[1].accessibilityInformation.label,catalog.previewMarkdown);
    const first = state.size === 0;
    await commands['zephyrLab.build'](project);
    assert.equal(picks.length,first ? 1 : 0);
    assert.equal(tasks.length,1);
    assert.equal(tasks[0].name,catalog.build+' · '+path.basename(folder));
    assert.deepEqual(tasks[0].execution.options.env,{ZEPHYR_LAB_UI_LANGUAGE:expected});
    assert.equal(tasks[0].execution.args.at(-1),'qemu_x86');
    api.workspace.isTrusted = false;
    await commands['zephyrLab.buildRun'](project);
    assert.deepEqual(notices,[catalog.trust]);
  }
});
