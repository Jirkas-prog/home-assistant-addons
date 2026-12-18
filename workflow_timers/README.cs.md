# WorkFlow Timers

[Jirkas-prog](https://github.com/Jirkas-prog)

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/workflow_timers-icon.svg" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64` · `amd64`

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Setup guide](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/workflow_timers/DOCS.md) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/workflow_timers/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/workflow_timers/config.yaml)

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open WorkFlow Timers in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_workflow_timers&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open the app and confirm installation in Home Assistant. [Already using the .git URL?](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_workflow_timers&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git)

WorkFlow Timers 1.2.4 is an experimental installer for a customized version of Scheduler. Read the setup instructions before restarting Home Assistant.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/workflow_timers.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/workflow_timers.png" width="780" alt="App preview of WorkFlow Timers with sample data"></a><br><sub>App preview with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

The Home Assistant panel and dashboard card show the same timers on a timeline, a 24-hour dial or grouped cards. Under **Edit overview → View switcher**, choose header buttons, a dropdown menu, a floating bar or a visual picker. The browser remembers both the switcher and the last view.
Create a plan, choose one or more entities, set on/off times and selected weekdays,
and optionally configure sunrise/sunset offsets or a single calendar date.
No Node-RED wiring or per-timer YAML is needed.

This is an experimental distribution of the existing
[Scheduler integration](https://github.com/nielsfaber/scheduler-component)
with a new frontend and a persistent skip-today extension. It is installed through
the Home Assistant add-on store. The one-shot add-on installs files; scheduling
then runs inside Home Assistant Core, including when browsers are closed.

- Sidebar page: **WorkFlow Timers**.
- Dashboard card: `custom:workflow-timers-card`, including full-width Panel views.
- Fixed times, weekdays, weekends, a single date, sunrise/sunset with ±120 minutes.
- Lights, switches, fans, input booleans and covers; multiple targets in one plan.
- Search by device name or entity ID. Selected devices and their count stay at the top of the list.
- Per-target brightness/fan percentage and optional JSON service parameters.
- Enable/disable a plan, or skip today's activation while retaining its off action.
- Related timers grouped under a shared heading, with group selection in the editor.
- Create named virtual switches (native input boolean helpers) directly in the editor.
- Actual target states, search, filters, edit mode and a responsive layout.
- **Edit overview → Manage devices** lists names, entity IDs and separate timer and HA automation counts. Add or remove shortcuts without changing the devices or their schedules.

## Install from the existing repository

Repository: `https://github.com/Jirkas-prog/home-assistant-addons`

1. Back up Home Assistant before installation. Refresh **Settings → Apps/Add-ons → Store → Repositories**.
2. Install **WorkFlow Timers**, then press **Start** once.
3. Read the installation log. The add-on stops after copying the files; this is normal.
4. Restart **Home Assistant Core**.
5. Open **Settings → Devices & services → Add integration**, search for **Scheduler**,
   and add it. Existing Scheduler installations keep their existing integration entry.
6. Open **WorkFlow Timers** from the sidebar. Select **Edit overview → New timer**.

If an official Scheduler installation already exists, the installer refuses to
overwrite it by default. Make a Home Assistant backup, disable HACS updates for
Scheduler, enable **Replace an existing Scheduler installation** (`replace_existing_scheduler: true`) in this add-on's configuration,
and start the installer again. WorkFlow and official Scheduler use the same
integration domain and must not be updated independently.

See [DOCS.md](DOCS.md) for dashboard setup, update/restore instructions and exact
timer semantics. See [THIRD_PARTY.md](THIRD_PARTY.md) for source attribution.

## Interface language

Choose **EN** or **CZ** in the top bar. The initial language follows Home Assistant
(or the browser in the standalone demo). An explicit choice is remembered in that
browser. Custom card titles, timer names, groups, device names and JSON parameters
are kept exactly as entered. Changing language sends no scheduling commands.

If the Home Assistant profile language changes while an editor or confirmation is
open, the current form stays intact; the new language applies after it closes.

## Preview and checks

Run `python preview/serve.py`, then open the printed local URL. The demo uses
fictional entities and browser-local storage; it never connects to Home Assistant.
Append `?panel=1` to open the sidebar panel. Append `?many=1` to the preview URL to test selection with 400 extra devices.

```sh
npm ci
npm test
npx playwright install chromium
npm run test:browser
python -m unittest discover -s tests -p test_local.py
```

Linux tests against a real Home Assistant Python environment:

```sh
python tests/test_core.py
python tests/test_bootstrap.py
```

Version 1.2.4 was tested with isolated Home Assistant Core 2026.12.2 and
Python 3.14. The installer uses Python 3.13. Browser tests exercise the card
and sidebar panel with fictional devices. These checks do not establish
compatibility with every Supervisor installation or physical device.

## Updates and license

Back up Home Assistant, update the app, press **Start** once and restart Core.
Update the existing dashboard resource to
`/local/workflow-timers/workflow-timers.js?v=1.2.4` and fully reload the browser (Ctrl+F5 on Windows).
See the [guide](DOCS.md) for recovery. Distributed under [GPL-3.0](LICENSE).
Report problems in [Issues](https://github.com/Jirkas-prog/home-assistant-addons/issues).
