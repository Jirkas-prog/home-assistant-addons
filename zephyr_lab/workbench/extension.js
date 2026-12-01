const vscode = require('vscode');
const { registerFolderActions } = require('./folder-actions');
const { registerMarkdown } = require('./markdown');

async function activate(context) {
  registerFolderActions(context);
  registerMarkdown(context);
  const czech = vscode.env.language.startsWith('cs');
  const compact = vscode.workspace.getConfiguration('zephyrLab').get('compactExplorer');
  const views = [
    ['terminal', czech ? 'Terminál' : 'Terminal', 'workbench.action.terminal.focus'],
    ['problems', czech ? 'Problémy' : 'Problems', 'workbench.panel.markers.view.focus'],
    ['output', czech ? 'Výstup' : 'Output', 'workbench.panel.output.focus']
  ];
  if (compact) {
    views.unshift(['files', czech ? 'Soubory' : 'Files', 'workbench.view.explorer']);
  }
  // The native panel tab strip collapses into an overflow menu on narrow screens.
  for (const [index, [id, label, command]] of views.entries()) {
    const button = vscode.window.createStatusBarItem(id, vscode.StatusBarAlignment.Left, 10000 - index);
    button.name = label;
    button.text = label;
    button.tooltip = label;
    button.command = command;
    context.subscriptions.push(button);
    button.show();
  }

  await vscode.commands.executeCommand('workbench.action.positionPanelBottom');
  await vscode.commands.executeCommand('workbench.action.alignPanelJustify');
  await vscode.commands.executeCommand(compact ? 'workbench.action.closeSidebar' : 'workbench.view.explorer');
  await vscode.commands.executeCommand('terminal.focus', { preserveFocus: true });

  const folder = vscode.workspace.workspaceFolders?.[0];
  if (folder && vscode.window.tabGroups.all.every(group => group.tabs.length === 0)) {
    const sample = vscode.Uri.joinPath(folder.uri, 'zephyr-os-labs', 'hello', 'src', 'main.c');
    try {
      const document = await vscode.workspace.openTextDocument(sample);
      await vscode.window.showTextDocument(document, { preserveFocus: true, preview: true });
    } catch (error) {
      // Workspaces can contain other projects or a renamed starter directory.
      if (error.code !== 'FileNotFound' && error.name !== 'EntryNotFound (FileSystemError)') {
        console.warn('Could not open the Zephyr starter file.', error.message);
      }
    }
  }
}

module.exports = { activate };
