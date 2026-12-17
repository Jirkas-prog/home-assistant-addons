# O-Leaf for Home Assistant

Edit a LaTeX project in your browser and compile it locally with XeLaTeX. The editor supports syntax highlighting, autosave, PDF previews and navigation between source and output with SyncTeX.

## Installation

1. [Add the shared app repository](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) or follow the [manual instructions](https://github.com/Jirkas-prog/home-assistant-addons#installation).
2. In the Home Assistant app store, search for **O-Leaf**, select **Install** and wait for the build to finish.
3. Select **Start** and open the web interface. You can also enable **Show in sidebar**.

The first build downloads Node.js, TeX Live and supporting tools. Editing and compilation then work offline. The app supports `amd64` and `aarch64`. For Raspberry Pi, a Pi 4 or 5 with at least 4 GB of RAM and an SSD is recommended.

## Existing installations

A local installation (`local_oleaf`) and a repository installation have different private storage. Installation from this repository does not automatically transfer accounts, plugins or documents.

1. Before switching, back up O-Leaf and separately back up projects in `/media` and `/share`.
2. Export each private project as a ZIP from the existing app. Keep the original installation until you have verified the new one.
3. Start the new app. Set up your workspace, import the ZIP files and reopen shared folders in place. Configure accounts and plugins separately.
4. Open and compile a project before retiring the old installation. Avoid editing the same shared folder from both installations at once.

If you already use this repository with a `.git` suffix, keep that URL for updates. [Open O-Leaf for that installation](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_oleaf&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git).

## Projects

Select **Čeština / English** in the top bar to change the editor language. O-Leaf remembers the choice in this browser, including after an Ingress reload. It preserves the established Czech default for profiles without a saved choice. Changing the Supervisor language affects the app options, independently of this editor setting. Browser storage must be enabled to retain the choice. Switching language saves pending edits and reloads the current project; wait for any active compilation to finish first.

- Create a project in private storage or in a writable folder under `/media` or `/share`. A new project starts with `main.tex`.
- To use an existing folder, choose the project browser and select a Home Assistant folder. Saving or deleting files there changes the originals. Removing the project from the list only removes its registration.
- Set a default folder in settings. The initial suggestion is `/media/projekty/latex`. Changing it does not move existing projects.
- Import a project ZIP or export the sources for use elsewhere. Build artifacts are excluded from exports.
- Choose the main TeX file and compile. Use the log to locate errors and the PDF preview to inspect the result. SyncTeX links the source and preview when the build provides matching coordinates.
- Text files, images, PDFs, audio and video can be opened in the project panel. Unknown binary files have a read-only preview.

## Accounts, backups and recovery

The shared guest workspace is separate from signed-in workspaces. O-Leaf stores accounts, plugins and private projects in the app configuration volume mounted at `/config`. Home Assistant backs up that volume with the app stopped. Keep backups private. The documents are not encrypted.

For administrator-assisted password recovery, create `account-recovery.json` in this app's configuration folder with the fields `username` and `new_password`. O-Leaf reads the request, saves a salted password hash and replaces the file with a result message. Protect the file until the request has been processed.

## Trusted projects

Only compile sources and import templates you trust. Keep separate backups of shared projects. The compiler builds a private copy under a separate user ID. Installation and account access still require a trusted Home Assistant environment.

## Updates and removal

Before updating, create a Home Assistant backup of O-Leaf and a separate backup of shared projects in `/media` and `/share`. Select **Update** on the existing app. Keep its repository URL and slug unchanged. Version 0.9.0 uses the same data layout as 0.8.0; accounts, folder settings, plugins and documents stay in place.

If an update fails, restore the app backup in Home Assistant and restore shared files from their separate backup if needed. Export private projects as ZIP files before uninstalling. Removing the app can remove its private configuration volume; files in shared folders need their own backup and removal decision.

[Complete Czech guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/docs/catalog/oleaf-cs.md) · [Change history](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/oleaf/CHANGELOG.md)
