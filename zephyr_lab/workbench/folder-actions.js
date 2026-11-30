const vscode = require('vscode');
const fs = require('node:fs/promises');
const path = require('node:path');

const labels = {
  build: 'Sestavit',
  run: 'Spustit poslední sestavení',
  buildRun: 'Sestavit a spustit'
};
const boards = ['qemu_x86', 'qemu_cortex_m0', 'qemu_cortex_m3', 'qemu_cortex_r5'];
const taskType = 'zephyr-lab-folder';

async function readOptional(file) {
  try {
    return await fs.readFile(file, 'utf8');
  } catch (error) {
    if (error.code === 'ENOENT') return '';
    throw error;
  }
}

async function projectFor(uri) {
  const workspace = vscode.workspace.getWorkspaceFolder(uri);
  if (!workspace) throw new Error('Zvol složku uvnitř pracovního prostoru.');
  let folder = uri.fsPath;
  while (true) {
    const cmake = await readOptional(path.join(folder, 'CMakeLists.txt'));
    if (/^\s*find_package\s*\(\s*Zephyr\b/im.test(cmake)) return { folder, workspace, cmake };
    if (folder === workspace.uri.fsPath || folder === path.dirname(folder)) break;
    folder = path.dirname(folder);
  }
  throw new Error('Zvol konkrétní projekt s CMakeLists.txt, například hello nebo pokusy/rr100.');
}

async function suggestedBoard({ folder, cmake }) {
  if (path.basename(path.dirname(folder)) === 'pokusy') {
    const manifest = await readOptional(path.resolve(folder, '..', '..', 'pokusy.json'));
    if (manifest) {
      const row = JSON.parse(manifest).find(item => item.name === path.basename(folder));
      const board = row && (row.board || row.cmake_board || row.env_board || row.west_board);
      if (boards.includes(board)) return board;
    }
  }
  const declared = cmake.match(/^\s*set\s*\(BOARD\s+"?([\w/.-]+)/im)?.[1];
  if (boards.includes(declared)) return declared;
}

function registerFolderActions(context) {
  const stop = vscode.window.createStatusBarItem('zephyrLab.stop', vscode.StatusBarAlignment.Left, 11000);
  stop.text = '$(debug-stop) Zastavit';
  stop.name = 'Zastavit úlohu Zephyr Lab';
  stop.command = 'zephyrLab.stop';
  const executions = () => vscode.tasks.taskExecutions.filter(e => e.task.definition.type === taskType);
  function refreshStop() {
    if (executions().length) stop.show();
    else stop.hide();
  }
  context.subscriptions.push(stop, vscode.tasks.onDidStartTask(refreshStop),
    vscode.tasks.onDidEndTask(() => setTimeout(refreshStop, 0)));
  refreshStop();
  let launching = false;

  async function launch(action, uri) {
    if (!vscode.workspace.isTrusted) throw new Error('Pro spuštění úloh povol důvěru pracovnímu prostoru.');
    if (launching) return;
    if (executions().length) throw new Error('Nejdřív ukonči běžící úlohu tlačítkem Zastavit.');
    launching = true;
    try {
      if (!uri) {
        const picked = await vscode.window.showOpenDialog({ canSelectFiles: false, canSelectFolders: true,
          canSelectMany: false, openLabel: 'Vybrat projekt Zephyr', defaultUri: vscode.workspace.workspaceFolders?.[0]?.uri });
        if (!picked) return;
        uri = picked[0];
      }
      const project = await projectFor(uri);
      const args = [context.asAbsolutePath('folder-task.py'), action, project.folder];
      if (action !== 'run') {
        const key = 'board:' + project.folder;
        const previous = context.workspaceState.get(key);
        let board = action !== 'selectBoard' && (previous || await suggestedBoard(project));
        if (!board) {
          const order = [previous, ...boards].filter((b, i, all) => b && all.indexOf(b) === i);
          board = await vscode.window.showQuickPick(order, { title: 'Cílová deska · ' + path.basename(project.folder),
            placeHolder: 'Volba se uloží pro tento projekt' });
          if (!board) return;
        }
        await context.workspaceState.update(key, board);
        if (action === 'selectBoard') return;
        const prefix = project.folder + path.sep;
        for (const doc of vscode.workspace.textDocuments) {
          if (doc.isDirty && doc.uri.fsPath.startsWith(prefix) && !(await doc.save())) {
            throw new Error('Soubor se nepodařilo uložit: ' + doc.fileName);
          }
        }
        args.push(board);
      }
      const task = new vscode.Task({ type: taskType, action, project: project.folder },
        project.workspace, labels[action] + ' · ' + path.basename(project.folder), 'Zephyr Lab',
        new vscode.ProcessExecution('/opt/venv/bin/python', args, { cwd: project.folder }));
      task.presentationOptions = { reveal: vscode.TaskRevealKind.Always, focus: true,
        panel: vscode.TaskPanelKind.Shared, clear: true, showReuseMessage: false };
      await vscode.tasks.executeTask(task);
      refreshStop();
    } finally {
      launching = false;
    }
  }

  function register(id, callback) {
    context.subscriptions.push(vscode.commands.registerCommand('zephyrLab.' + id, async (...args) => {
      try { await callback(...args); }
      catch (error) { vscode.window.showErrorMessage(error.message); }
    }));
  }
  for (const id of [...Object.keys(labels), 'selectBoard']) register(id, uri => launch(id, uri));
  register('stop', () => { for (const execution of executions()) execution.terminate(); });
  register('actions', async () => {
    const choices = Object.entries(labels).map(([id, label]) => ({ id, label }));
    const selected = await vscode.window.showQuickPick(choices, { title: 'Zephyr Lab · Akce projektu' });
    if (selected) await launch(selected.id);
  });
}

module.exports = { registerFolderActions };
