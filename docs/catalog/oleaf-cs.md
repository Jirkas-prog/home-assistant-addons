# O-Leaf for Home Assistant

[O-Leaf overview](../../oleaf/README.md) · [All apps](../../README.md) · [More projects](https://github.com/Jirkas-prog)

## Editor language

Starting with **0.9.0**, you can choose English or Czech in the header. Your browser remembers the choice, even when you reopen Ingress. Older profiles without a saved preference continue to use Czech. Home Assistant controls the language of the app options in Supervisor separately.

Finish any active compilation before switching languages. O-Leaf saves pending edits and reopens the same project. It leaves TeX sources, project and file names, and compiler output unchanged. Enable browser storage to save your language preference.

## Installation

Add the [shared repository](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons), search for **O-Leaf** and confirm installation. Start the app when the build finishes. The first build requires internet access to download Node.js and TeX Live. After installation, you can work offline.

[![Open O-Leaf in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_oleaf&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

If your repository URL already ends in `.git`, keep it and use the [link for your existing installation](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_oleaf&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git).

## Updates and removal

Before an update, back up O-Leaf in Home Assistant and separately back up projects in `/media` and `/share`. Choose **Update** on the existing app. Version 0.9.0 keeps the data paths, accounts, plugins and folder settings from 0.8.0. Keep the existing repository registration.

If something goes wrong, restore the app backup and, if necessary, the separate backup of shared files. Export private projects as ZIP files before uninstalling. Removing the app can also remove its private storage. O-Leaf is experimental. Compile only projects you trust and keep copies of your source files. Third-party components have their own licenses.

If you have a local installation (`local_oleaf`), back up the app and your documents before switching. The repository installation has its own private storage. Export private projects as ZIP files, import them into the new installation and reopen shared folders in place. See the [migration guide](../../oleaf/DOCS.md#existing-installations).

## Data storage

O-Leaf mounts its `addon_config` directory with write access. Other Home Assistant administration tools see the files of a GitHub installation under `/addon_configs/<repository-id>_oleaf/`. A local installation uses the following layout.

```text
/addon_configs/local_oleaf/
├── account-recovery.json
├── auth/
│   ├── users.json
│   └── sessions.json
├── plugins/
└── workspaces/
    ├── guest/projects/
    └── users/<internal-id>/projects/
```

Anonymous visitors share a single, separate `guest` workspace. Signed-in users see only their own private projects. Documents are unencrypted, so an administrator can use standard file tools to back them up and restore them. A Home Assistant backup of the app automatically includes this data. O-Leaf stops during the backup (`backup: cold`).

The browser cookie contains only a random session token. O-Leaf stores a separate salt and a scrypt hash for each password in `users.json`. Storing passwords in plain text would expose them to processes and backups with access to the app's files.

## Administrator-assisted password recovery

Create or replace `/addon_configs/<repository-id>_oleaf/account-recovery.json`. For a local installation, use `/addon_configs/local_oleaf/account-recovery.json`. Replace the example values with the account name and a new password.

```json
{
  "username": "example-user",
  "new_password": "replace-with-a-long-unique-password"
}
```

Within five seconds, O-Leaf reads the request, hashes the new password and replaces the plain-text request with a confirmation. Protect the file until processing finishes. You do not need the old password. The user's documents remain intact.

## Projects

- **Open project** shows recent projects, a search field and the **Home Assistant folder** option.
- **Home Assistant folder** browses mounted storage under `/media` and `/share`. It opens at the default folder set in your preferences. Type a path, select a breadcrumb, filter folders, move up a level or create a subfolder. Choose **Open this folder** to register it as a project. O-Leaf edits the files in place. **Edits and deletions affect the originals.**
- **Settings → Project folders** saves the default path on the server separately for the guest workspace and each local account. Choose an existing writable folder. If it does not exist, select **Browse**, navigate to `/media` or `/share` and create the required subfolders. The initial suggestion is `/media/projekty/latex`. The app's `projects_directory` option applies until a workspace saves its own preference. Changing the default leaves existing projects in place.
- **New project** opens a form for the name and location. It creates a new folder containing `main.tex` and never overwrites an existing folder. Choose **Save to the app's private workspace** to use the original storage method.
- **Import ZIP** creates a project from a standard Overleaf ZIP archive.
- **Export ZIP** downloads the source files without internal build artifacts.
- **Main file** lists the project's actual `.tex` files and remembers your selection. On first opening a folder, O-Leaf prefers `main.tex`.
- **Find file** filters the entire tree, including subfolders. Folders and file types use a consistent set of SVG icons. Pinned files appear above the tree.
- The compiler uses XeLaTeX with Biber/BibLaTeX and disables shell escape.
- Expand, collapse and create subfolders directly in the left pane.
- Use the pin icon to pin individual files. Each project remembers its own list under **Pinned files** above the full tree.
- Open any project file in the left pane. You can edit valid UTF-8 text even without a recognized extension, including `.tex`, `.txt`, `.md`, `.csv`, `.json`, `.yaml`, `.sty` and log files. The pane displays PDFs as continuous documents, shows images directly and plays audio or video in a built-in player. Unknown binary files have a size, type, brief hexadecimal preview and a button to download the original. O-Leaf never rewrites them as text. Text files over 5 MB open in read-only mode for safety.
- The left pane has an always-visible scrollbar. Use the mouse wheel, drag the scrollbar thumb, drag an empty area with the mouse or swipe on a touchscreen.
- Use the arrow on the navigation pane's edge to hide or show it. On a phone, the pane opens over your work. Tap outside it or press `Escape` to close it.
- The top bar fits without scrolling. Narrow screens show icons alone and wider screens add labels. Tooltips and screen readers provide action names.
- Drag the divider between the editor and PDF with a mouse or touch. In split view, the left arrow shows only the PDF and the right arrow shows only the editor. In a single-pane view, the single arrow restores the saved split and the double arrow opens the opposite pane. Use `←` and `→` to move the divider, hold `Shift` for larger steps, press `Home` for the PDF, `End` for the editor and `Enter` to restore split view.
- The browser remembers the split ratio, pane mode and navigation state separately for narrow screens (up to 700 px) and wide screens. With very narrow panes, O-Leaf temporarily limits the split to keep controls inside each pane.
- The pointer uses the system cursor and changes to match the available action.
- On narrower screens, use **PDF/Editor** to switch panes. After a successful build, the new PDF opens automatically. All pages form one continuously scrolling document. O-Leaf preloads adjacent pages and caches rendered bitmaps on the server.
- Zoom the editor and PDF independently with `−` and `+`, `Ctrl` and the mouse wheel over the relevant pane, or a pinch gesture. The browser remembers both zoom levels. Horizontal and vertical scrollbars in both panes use O-Leaf's styling. You can also pan the PDF with a mouse or touch.
- Local Poppler rendering provides PDF previews independently of browser PDF plugins.
- SyncTeX links the source and PDF in both directions. Click in the source to open the corresponding PDF page with a target marker. Click or tap the PDF to open the matching source file and highlight its line for a few seconds. On a phone, the result pane opens automatically.
- Navigation requires a `.synctex.gz` map. Recompile each project once after upgrading from an older version. If you have edited the source since the last build, positions may still refer to the previous version.
- The bottom console streams the compiler's full stdout and stderr together with PDF loading diagnostics. Use the copy button to copy its contents.
- In **Settings**, adjust the color theme, font size, line wrapping and console height.

### Shared folders, permissions and backups

Users who can reach the app through Home Assistant Ingress share `/media` and `/share` across local O-Leaf accounts. Private projects, preferences and registered folder lists remain separate. Updates leave existing private projects in place.

When compiling a shared project, O-Leaf creates a private working copy of the sources and runs TeX under the workspace's user ID. Ownership and permissions of the original shared folders stay unchanged. The PDF and SyncTeX map correspond to that build. The next build reads the current contents of the original folder. O-Leaf refuses to open symbolic links and reports a compilation error for projects that contain them.

Include `/media` and `/share` in the relevant Home Assistant backup to protect shared sources. Backing up O-Leaf's private data alone leaves external storage unprotected. Disconnecting a project through the API removes only its registration and working copy. Deleting an individual file in the editor deletes the original.

### Upgrading a local installation to 0.8

Copy the new sources into the existing `/addons/oleaf` folder, refresh the local app list, then update or rebuild O-Leaf. The new storage mounts and server changes require a new image. Restarting the old image alone will not apply them. Keep the existing `oleaf` slug and the data in `addon_config`.

## Plugins

A plugin is a ZIP archive with the following structure.

```text
oleaf-plugin.json
template/
  main.tex
  other-files...
```

A minimal manifest looks like this.

```json
{
  "schemaVersion": 1,
  "id": "my-template",
  "name": "My template",
  "version": "1.0.0",
  "description": "Plugin description",
  "contentRoot": "template",
  "entrypoint": "main.tex"
}
```

Import the plugin in the left pane. Select it, open the destination project and choose **Apply**. You can add missing files only or confirm that files with matching names should be overwritten.

## Security model

- The web interface is available only through Home Assistant Ingress. It has no exposed LAN port.
- Home Assistant authenticates access to the panel first.
- Optional O-Leaf accounts provide a second layer of separation for private documents.
- Builds run under separate Linux user IDs with shell escape disabled to keep user-supplied TeX away from password hashes and other accounts' private documents.
- ZIP import rejects absolute paths, `..`, symbolic links and excessive uncompressed content.

Keep O-Leaf off the public internet. For remote access, use a secured Home Assistant connection, a VPN or Home Assistant Cloud.

## Scope of version 0.5

This early release focused on individual writing. It lacked simultaneous editing with multiple cursors, comments, Git-style history and Overleaf cloud synchronization. Documents, accounts, plugins, compilation and PDF previews all ran locally, independently of the online Overleaf service.
