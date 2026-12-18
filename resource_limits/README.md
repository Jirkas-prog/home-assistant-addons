# App Memory Manager

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/resource_limits/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64` · `amd64`

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/resource_limits/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/resource_limits/config.yaml)

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open App Memory Manager in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_resource_limits&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open the app and confirm installation in Home Assistant. [Already using the .git URL?](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_resource_limits&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git)

A limit is a ceiling. Setting it too low can stop an app.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/resource_limits.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/resource_limits.png" width="780" alt="App preview of App Memory Manager with sample data"></a><br><sub>App preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

Set a RAM limit and a separate swap allowance for individual Home Assistant apps. View the actual limits alongside the saved policy. Values in the editor are MiB. For example, 1024 MiB RAM and 512 MiB swap allow up to 1536 MiB combined. The system does not reserve this memory for the app.

## Setup

Install from this app repository, turn off protection mode for App Memory Manager, and enable start on boot. Open **Settings** in its web UI and copy the Home Assistant user ID shown under **Editing permissions**. In the app configuration add that ID to `editor_user_ids`, save and reopen the UI. Only listed accounts can change limits. The interface accepts Home Assistant ingress connections only. No host port is published.

The Docker socket grants broad control over the host. This app restricts its API to editing memory limits on Supervisor-managed app containers. Core, Supervisor, infrastructure containers and this manager are excluded. System swap configuration uses the Supervisor API.

## Language and navigation

Choose **English**, **Čeština** or **Use browser language** in the top bar or under **Settings → Interface language**. The browser setting selects Czech for a Czech browser and English otherwise. A previous language selection carries over after an update. Each browser remembers its own choice. If storage is blocked, the choice lasts until you reload the panel. Read-only users can also change the language.

Use the sidebar or open the menu on a small screen. Search for an app or setting in the top bar.

- **Overview** shows available RAM, used swap, recent swap activity and the status of saved rules. Open a rule to compare its saved values with the limits in effect.
- **Applications → All applications / Saved rules → application name** opens the application's own page. Its usage updates independently of the limit editor. Use **Back to list** to return with your search and sorting intact.
- **Help** explains setup, safe limits, chart readings and how to troubleshoot missing measurements or pending rules.
- **Settings** contains the interface language and editing permissions. **App settings → System swap** shows active capacity, the configured target and the size editor.

## Read memory usage

The Applications table initially sorts by measured RAM, including cache charged to each container. Sort by share of the RAM limit to find apps closest to their configured ceiling, or by name. With an explicit limit the row shows the percentage used and remaining headroom. Headroom is the difference between the limit and the sampled usage. Linux can reclaim some of the file cache. The detail view also shows inactive file cache when Docker reports it. Missing measurements appear as a dash and sort below measured apps. If Docker cannot report swap usage for an individual app, the detail view displays **Unavailable**.

The manager collects the running-app RAM inventory on demand while viewing the overview or application list. Browsers share a short-lived snapshot, with at most two one-shot Docker stats requests running at once per batch.

## Read the charts

Choose **10 min**, **1 h** or **6 h** independently for each chart. The browser remembers those choices. Hover, tap or use the arrow keys to inspect a sample.

- **RAM and swap usage** shows the percentage of each host resource in use. RAM usage is total memory minus Linux's estimate of available memory, divided by total memory. Swap usage is the fraction of total swap space in use. When there is no swap capacity, the swap series is unavailable.
- **Swap activity** shows system-wide swap reads and writes in bytes per second. It needs two consecutive readings of the Linux VM counters. A full swap file can coexist with very low transfer rates.

Both charts sample every 15 seconds, even when the panel is closed. Up to six hours of readings stay in the manager's RAM. Restarting or updating the manager clears the history. Gaps indicate missing readings. Saved rules and limits survive a restart.

## Manage limits

The open app detail refreshes usage every 15 seconds while preserving unsaved edits.

Select an application and enter a RAM limit and an additional swap allowance. Enter zero swap to disable swap for that application. The manager checks the applied settings. A rule is matched by the installed app identifier, including the repository prefix. Rules live in persistent app data and are checked every ten seconds, including after a container is replaced or an app is updated. A stopped app may not have a container until its next start. Stop enforcing removes the rule and leaves the current container configuration intact.

The System swap page changes the swap file size on the Home Assistant OS data disk. A host reboot activates the new size. Swappiness is preserved.

## Development

Run `node --test tests/resource-limits.test.mjs` from the repository root. The runtime has no third-party JavaScript dependencies. The interface serves DM Sans locally under the [SIL Open Font License](web/dm-sans-LICENSE.txt).
