# App Memory Manager

Set a RAM limit and a separate swap allowance for individual Home Assistant apps. View the actual limits alongside the saved policy. Values in the editor are MiB. For example, 1024 MiB RAM and 512 MiB swap allow up to 1536 MiB combined. Limits are ceilings, not reservations.

## Setup

Install from this app repository, turn off protection mode for App Memory Manager, and enable start on boot. Open **App settings → General** in its web UI and copy the Home Assistant user ID shown under **Editing permissions**. In the app configuration add that ID to `editor_user_ids`, save and reopen the UI. Only listed accounts can change limits. The interface accepts Home Assistant ingress connections only. No host port is published.

The Docker socket grants broad control over the host. This app restricts its API to editing memory limits on Supervisor-managed app containers. Core, Supervisor, infrastructure containers and this manager are excluded. System swap configuration uses the Supervisor API.

## Use

- **Dashboard** shows available RAM, used swap and recent system swap activity.
- **Applications → All applications / Saved rules → application name** opens the application's own page. Its usage updates independently of the limit editor. Use **Back to list** to return with your search and sorting intact.
- **App settings → General** contains the interface language and editing permissions. **App settings → System swap** shows active capacity, the configured target and the size editor.

The Applications table initially sorts by measured RAM, including cache charged to each container. Sort by share of the RAM limit to find apps closest to their configured ceiling, or by name. With an explicit limit the row shows the percentage used and remaining headroom. Headroom is the difference between the limit and the sampled usage; Linux can reclaim some of the file cache. The detail view also shows inactive file cache when Docker reports it. Missing measurements appear as a dash and sort below measured apps.

The running-app RAM inventory is collected on demand while viewing the table. Browsers share a short-lived snapshot, with at most two one-shot Docker stats requests running at once per batch. The graph of host swap activity continues to sample independently.

The swap activity graph shows system-wide swap reads and writes in bytes per second. It samples the Linux VM counters every 15 seconds and retains ten minutes in memory, even when the panel is closed. A new measurement needs two consecutive samples. Restarting the manager clears the graph. Use the individual application details to check its current memory use. A full host swap file can coexist with very low transfer rates.

The Applications tab remembers your last list in this browser. The open app detail refreshes usage every 15 seconds while preserving unsaved edits.

Select an application and enter a RAM limit and an additional swap allowance. Enter zero swap to disable swap for that application. The manager checks the applied settings. A rule is matched by the installed app identifier, including the repository prefix. Rules live in persistent app data and are checked every ten seconds, including after a container is replaced or an app is updated. A stopped app may not have a container until its next start. Stop enforcing removes the rule and leaves the current container configuration intact.

The System swap page changes the swap file size on the Home Assistant OS data disk. A host reboot activates the new size. Swappiness is preserved.

Application RAM usage is the container usage reported by Docker. On kernels where Docker does not return per-container swap usage the detail view displays Unavailable. The interface language is stored in this browser.

## Development

Run `node --test tests/resource-limits.test.mjs` from the repository root. The runtime has no third-party JavaScript dependencies.
