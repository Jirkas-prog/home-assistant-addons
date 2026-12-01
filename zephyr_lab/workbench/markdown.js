const vscode = require('vscode');
const path = require('node:path');
const fs = require('node:fs/promises');
const { execFile } = require('node:child_process');

function readTree(script, html) {
  return new Promise((resolve, reject) => {
    const child = execFile('/usr/bin/python3', [script], { maxBuffer: 32 * 1024 * 1024 }, (err, output) => {
      if (err) return reject(err);
      try { resolve(JSON.parse(output)); } catch (error) { reject(error); }
    });
    child.stdin.on('error', reject);
    child.stdin.end(html);
  });
}

function localTarget(doc, href) {
  if (!href || /^[a-z][a-z0-9+.-]*:|^[/\\]{2}/i.test(href)) return;
  const [file, fragment = ''] = href.split('#', 2);
  const target = file ? vscode.Uri.joinPath(doc.uri, '..', decodeURIComponent(file)) : doc.uri;
  if (vscode.workspace.getWorkspaceFolder(target)) return { target, fragment: decodeURIComponent(fragment) };
}

async function loadImages(nodes, doc) {
  const types = { '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp' };
  let remaining = 8 * 1024 * 1024;
  async function visit(items) {
    for (const node of items) {
      if (typeof node === 'string') continue;
      const [tag, props, children] = node;
      if (tag === 'img') {
        try {
          const uri = localTarget(doc, props.link)?.target;
          const type = uri && types[path.extname(uri.fsPath).toLowerCase()];
          if (!type) continue;
          const root = await fs.realpath(vscode.workspace.getWorkspaceFolder(uri).uri.fsPath);
          const file = await fs.realpath(uri.fsPath);
          if (!file.startsWith(root + path.sep)) continue;
          const stat = await fs.stat(file);
          if (!stat.isFile() || stat.size > remaining) continue;
          const bytes = await fs.readFile(file);
          remaining -= bytes.length;
          props.image = 'data:' + type + ';base64,' + bytes.toString('base64');
        } catch { /* Missing images retain their alternative text. */ }
      } else {
        await visit(children);
      }
    }
  }
  await visit(nodes);
}

function registerMarkdown(context) {
  const command = 'zephyrLab.previewMarkdown';
  const button = vscode.window.createStatusBarItem('markdownReader', vscode.StatusBarAlignment.Left, 10500);
  button.name = 'Formátovaný Markdown';
  button.text = '$(open-preview) Náhled';
  button.tooltip = 'Zobrazit formátovaný Markdown';
  button.command = command;
  const refresh = () => {
    if (vscode.window.activeTextEditor?.document.languageId === 'markdown') button.show();
    else button.hide();
  };
  context.subscriptions.push(button, vscode.window.onDidChangeActiveTextEditor(refresh));
  refresh();

  context.subscriptions.push(vscode.commands.registerCommand(command, async uri => {
    try {
      let doc = uri ? await vscode.workspace.openTextDocument(uri) : vscode.window.activeTextEditor?.document;
      if (!doc || doc.languageId !== 'markdown') return;
      const column = vscode.window.activeTextEditor?.viewColumn;
      let fragment = '';
      for (;;) {
        const html = await vscode.commands.executeCommand('markdown.api.render', doc.getText());
        const nodes = await readTree(context.asAbsolutePath('reader-tree.py'), html);
        await loadImages(nodes, doc);
        const href = await vscode.commands.executeCommand('zephyrLab.displayReader', path.basename(doc.fileName), nodes, fragment);
        if (!href) {
          await vscode.window.showTextDocument(doc, { viewColumn: column });
          return;
        }
        if (/^https?:\/\//i.test(href) || /^mailto:/i.test(href)) {
          await vscode.env.openExternal(vscode.Uri.parse(href));
          continue;
        }
        const local = localTarget(doc, href);
        if (!local) {
          vscode.window.showInformationMessage('Tento odkaz nevede do pracovního prostoru.');
          continue;
        }
        const info = await vscode.workspace.fs.stat(local.target);
        if (info.type & vscode.FileType.Directory) {
          await vscode.commands.executeCommand('revealInExplorer', local.target);
          return;
        }
        if (!/\.(md|markdown|mdown|mkd)$/i.test(local.target.path)) {
          await vscode.commands.executeCommand('vscode.open', local.target, column);
          return;
        }
        doc = await vscode.workspace.openTextDocument(local.target);
        fragment = local.fragment;
      }
    } catch (err) {
      vscode.window.showErrorMessage('Náhled Markdownu: ' + err.message);
    }
  }));
}

module.exports = { registerMarkdown };
