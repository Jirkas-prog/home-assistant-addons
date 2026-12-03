# Home Assistant Add-ons

Custom add-ons for Home Assistant: **Fakturocel**, **MyBrowser**, **Knowledge Atlas**, **Knowledge Atlas Dev**, **WorkFlow Timers**, **WorkFlow FastShare**, **FastShare Play** and **Czech This View Publisher**.

## Add this repository to Home Assistant

1. Open **Settings → Add-ons → Add-on Store**.
2. Open the menu and select **Repositories**.
3. Add `https://github.com/Jirkas-prog/home-assistant-addons`.
4. Select the add-on you want to install.

## AI overview

[AI přehled](ai_prehled/README.md) opens on remaining quota by model in the Home Assistant sidebar. Inspect shared limits, account readings and local estimates, or switch to token history. The interface supports English and Czech.

## Zephyr Lab

[Zephyr Lab](zephyr_lab/README.md) provides a browser editor, file explorer, split views and terminal for building and running school projects on 64-bit Raspberry Pi. See the [first build guide](zephyr_lab/DOCS.md).

## Czech This View Publisher

[Czech This View Publisher](reality_twins/README.md) publishes the next photo from a numbered queue when an event starts in a selected Home Assistant calendar. Reorder by dragging, edit caption TXT files, and inspect publishing history in an English/Czech Ingress interface. Direct Instagram login uploads local photos without a domain or Meta app. The official Meta API remains an advanced alternative. New installations start paused. See the [setup guide](reality_twins/DOCS.md).

## WorkFlow FastShare

[WorkFlow FastShare](workflow_fastshare/README.md) brings an email-triggered FastShare download queue, visual search with image previews, and a live MQTT dashboard card to Home Assistant. Configure everything in its own Ingress web interface and add the card to a dashboard with one action. English is the default; Czech can be selected in Settings. See the [setup guide](workflow_fastshare/DOCS.md).

## FastShare Play

[FastShare Play](fastshare_play/README.md) combines the FastShare download queue, email monitoring, MQTT and dashboard card with a movie library, three cached video previews and saved playback positions. It can replace WorkFlow FastShare after migrating its private data. Both add-ons are installed and updated from this repository. See the [setup and migration guide](fastshare_play/DOCS.md).

## WorkFlow Timers

[WorkFlow Timers](workflow_timers/README.md) installs a Czech timer panel and dashboard card based on Scheduler. Create multi-device plans with on/off times, weekdays, calendar dates and sun offsets, without Node-RED wiring. It includes persistent skip-today controls and actual device states. Start the one-shot installer, restart Home Assistant Core, then add the Scheduler integration; the timer page appears in the sidebar. Version 1.0.0 is experimental. See the [installation and dashboard guide](workflow_timers/DOCS.md).

## Knowledge Atlas

[Knowledge Atlas](knowledge_atlas/README.md) is a Markdown knowledge and project workspace with a 2D/3D map, tasks, inventory, document viewers and work tools. New installations start empty. Complete backups include saved library data, managed documents, settings, history, trash and empty folders. Restore includes checksum verification, a preview and a rollback copy. Private archives stay separate from source and installation packages. See the [backup and restore guide](knowledge_atlas/docs/BACKUP-RESTORE.md).

| Add-on | Release channel | Current version | Update policy |
| --- | --- | --- | --- |
| [Knowledge Atlas](knowledge_atlas/README.md) | Stable | 5.0.1 | Promote a development major only after the owner explicitly confirms it is stable. |
| [Knowledge Atlas Dev](knowledge_atlas_dev/README.md) | Development | 5.0.1-dev.5 | Receive new development versions immediately, independently of stable. |

These two names and installation identities are permanent. A future `6.0.0-dev.1` updates **Knowledge Atlas Dev** while **Knowledge Atlas** stays on V5. Once V6 is explicitly approved as stable, the stable add-on updates in place to `6.0.0`; neither name changes and no V6 add-on is created. See [Release channels](knowledge_atlas_dev/docs/RELEASE-CHANNELS.md).

English is the default. A fresh installation asks for English or Czech once; existing libraries keep their language during updates. The choice can always be changed in application settings.

Stable uses the permanent slug `knowledge_atlas_v5`; Dev uses `knowledge_atlas_dev`. Each channel has its own configuration volume and library. Use **Backup and restore** to transfer a library between channels.

## Fakturocel

Fakturocel is a self-hosted invoicing application with invoices and quotes, annual reports, PDF and encrypted Excel export, archived-document reprinting, encrypted backups, calculators, review tasks, and a visual invoice-template editor.

It starts with an empty database and contains no personal business data. English is the default interface language; Czech can be selected under **Settings and data → Language**, and the preference is stored with the application data. See the [Fakturocel documentation](fakturocel/DOCS.md) for installation, configuration, backup, recovery, and security details.

## MyBrowser

MyBrowser is a Home Assistant setup-page panel for local devices, external websites, and hosted projects. Its default screen has persistent pinned tabs above the live device page, without another navigation sidebar. The library, historical offline archive, and hosting manager remain available through edit mode.

English is the default language. Open **Edit panel → Interface language** to switch MyBrowser to Czech. The preference is stored in the add-on data and survives restarts and upgrades.

## Features

- pinned setup tabs with HTTP availability indicators and edit-only layout controls;
- separate Brave targets that retain unfinished forms while switching pages;
- one library for hosted websites and external links;
- website previews, view counters, and last-visit timestamps;
- favorites with drag-and-drop ordering;
- automatic alphabetical ordering for other items;
- a persistent full Brave desktop for external links, hosted websites, and web searches;
- optional blocking of known advertising sources for each link;
- immutable historical offline versions with common images, styles, fonts, and scripts;
- static/SPA servers and npm or Bun projects;
- immediate drag-and-drop uploads that continue in the background;
- file browser with folders, search, downloads, rename, copy, move, and bulk deletion;
- automatic startup for selected hosted websites;
- a removable **MyBrowser Guide** website created once on a fresh installation;
- English and Czech user interfaces.

## Installation

The recommended installation method is the custom repository described above. For a manual installation:

1. Copy the `mybrowser` directory to `/addons/mybrowser` on Home Assistant OS.
2. Reload the Add-on Store.
3. Install the local **MyBrowser** add-on.
4. Adjust `/share/Websites`, the public gateway port, and upload/archive limits on the **Configuration** tab if needed.
5. Start the add-on, enable automatic startup, and open its Web UI.

A package produced by `package.ps1` extracts to `/addons/mybrowser` with `config.yaml` and `Dockerfile` directly inside that directory.

## Library and favorites

Use **Edit panel** to add device links, pin or unpin pages, and drag tabs into order. Saved but unpinned pages remain accessible through **Library**. Existing favorites are pinned once on upgrade; subsequent pinning and favorite changes are independent.

Under **Edit panel → Library and hosting management**, the **Add** button provides two choices:

- **Hosted website** — a static/SPA website or an npm/Bun project.
- **Website link** — an external HTTP/HTTPS page with automatically loaded title, description, Open Graph image, or favicon.

The star adds an item to Favorites. Favorite cards can be reordered by dragging them on Home or the Favorites page. Non-favorite items are sorted alphabetically according to the selected interface language.

The three-dot menu can hide an item from Home without deleting it, open settings, copy its address, open it separately, save it offline, or remove it completely. Hidden items remain available under **Hosted** or **Links**.

## Brave browser and ad blocking

External links and hosted websites are rendered by Brave inside the add-on and streamed by Selkies. The setup panel uses kiosk/fullscreen mode so native browser tab controls do not duplicate the pinned strip. It does not rewrite the device's HTML, JavaScript, or API calls. The desktop is embedded behind Home Assistant Ingress; its internal streaming and DevTools ports are loopback-only.

Each saved setup page has a separate Brave target. Switching pages preserves the current document, internal navigation, and unfinished form values during the running session. Unsaved forms are not guaranteed to survive a restart. The desktop and login profile are shared across simultaneous viewers, so use one active operator at a time. Downloads are stored in `/share/MyBrowser/Downloads`.

Brave provides its normal Shields protection while browsing. The **Block ads** option also filters known advertising resources and containers when MyBrowser creates an offline version. This is a practical filter rather than a guarantee that every advertisement is removed.

## Offline archive

**Save offline** creates a new immutable historical version. MyBrowser stores the main HTML document and common images, stylesheets, fonts, and scripts. Links to other pages remain external. Dynamic applications that depend on APIs, authentication, DRM, or service workers may not be fully available offline.

Every download receives its own directory. Older versions remain available until they are individually deleted. The setup panel presents copies as read-only references with scripts, form controls, links, and redirects disabled. They cannot control disconnected hardware. LAN devices can still be used without internet while Home Assistant and the devices are reachable; that is distinct from viewing an archive. The archive downloader does not inherit authenticated Brave sessions.

The default per-version limit is 100 MB and can be changed with `max_archive_mb`. There is no automatic retention period.

## Hosted websites

Hosted website management is available under **Server Management**:

- a static server expects `index.html` and can use SPA fallback;
- an npm/Bun project expects `package.json` and a configured start script;
- the default public address uses the shared gateway, for example `http://192.0.2.10:3000/my-website/` (replace the documentation address with your server address);
- a custom public reverse-proxy URL or a dedicated port can be selected instead;
- npm/Bun projects behind the gateway receive an internal `PORT`, `HOST=127.0.0.1`, `HOSTNAME=127.0.0.1`, and `BASE_PATH=/my-website/`;
- dedicated-port projects receive `HOST=0.0.0.0`;
- dependencies can be installed and projects built from the Logs tab;
- large uploads are split into smaller chunks for Home Assistant Ingress and display real percentage progress;
- a custom card image can be uploaded, otherwise MyBrowser captures a static 1900 × 1069 PNG preview after files change.

On a fresh installation, MyBrowser creates a normal managed website named **MyBrowser Guide**. It demonstrates the gateway, uploads, previews, startup, and the integrated browser. It can be edited or removed; removal is remembered and the guide is not recreated automatically.

Accessible storage roots are `/share`, `/media`, and the add-on's public `/config`. The default `/share/Websites` directory can be changed in add-on configuration.

## Network and security

MyBrowser uses `host_network: true`. The shared public gateway uses port `3000` by default and can be changed with `gateway_port`. Port `8099` is reserved for the management Ingress. Websites using dedicated ports can listen on user-selected ports from 1024 through 65535. Brave uses internal loopback ports `6080`–`6082` and `9221`; they are not exposed as public add-on ports.

Private and local links are allowed by default so addresses on LAN, Tailscale/VPN, localhost, and Home Assistant itself can be added, previewed, and archived. Set `allow_private_links: false` on the add-on Configuration tab to restore public-internet-only metadata and offline fetching. Keep MyBrowser limited to trusted Home Assistant users while private access is enabled.

Hosted websites do not automatically receive authentication or HTTPS. Expose them only inside a trusted LAN/VPN or place your own reverse proxy in front of them. npm and Bun projects are executable code with access to the add-on's mapped folders; run only trusted projects.

## Development and verification

```powershell
cd D:\Projects\home-assistant-addons\mybrowser
npm test

cd ..
.\package.ps1
```

The test suite covers static, npm, and Bun hosting; uploads; file operations; favorites and ordering; private-link metadata; ad filtering; view counters; preserved offline versions; Brave Ingress path rewriting; icon loading; localization preference persistence; and one-time guide installation.
