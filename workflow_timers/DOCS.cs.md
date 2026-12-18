# WorkFlow Timers guide

[Installation](README.md)

## Dashboard tab and ordinary card

The sidebar panel is registered automatically when the integration loads. To also
use the card in dashboards:

1. Enable Advanced mode in your Home Assistant user profile if Resources is hidden.
2. Open **Settings → Dashboards → Resources → Add resource**.
3. URL: `/local/workflow-timers/workflow-timers.js?v=1.2.4`; type: **JavaScript Module**.
4. Fully reload every Home Assistant browser window that was already open when
   the resource was added or updated (Ctrl+F5 on Windows). Switching views alone
   can leave an old resource list in memory and show a configuration error.
5. In the desired dashboard, create a view with layout **Panel (1 card)**.
6. Add a manual card:

```yaml
type: custom:workflow-timers-card
```

[examples/dashboard-view.yaml](examples/dashboard-view.yaml) contains a complete
view definition. For a regular dashboard, see the [single-card example](examples/card.yaml). Both locations
read the same server-side plans; they do not create duplicate timers.
Verify the dashboard by opening its URL directly in a fresh page, before visiting
the sidebar panel; the panel also registers the card when its module loads.

## Creating a plan

Choose an existing **Timer group** or **+ New group** in the editor to
keep related plans under one heading. **Ungrouped** removes a plan from its
group. Group names are also included in search. Grouping never changes the
scheduled actions or enables/disables other plans.

Under the target selector, expand **+ Create virtual switch**, enter a name,
and press **Create and select**. This creates a standard Home Assistant
`input_boolean` helper and selects it as a target for both scheduled actions.
Home Assistant generates a unique entity ID from the name; the editor displays
the actual ID. The helper can be used in automations, Node-RED and other timers,
and remains available under Settings → Devices & services → Helpers.
It is created immediately, independently of saving the timer, so cancelling
the editor or deleting the timer does not delete a helper used elsewhere.
Helpers restore their previous state after restarts. Administrator access and
the Home Assistant `input_boolean` integration are required.

Select **Edit overview**, then **New timer**. Enter a name, select weekdays
or a calendar date, choose both times and select devices. Each selected device
can have its own parameters. Brightness and fan percentage have number inputs;
other service parameters can be entered as JSON objects under the selected device.
For example, a light can use `{"color_temp_kelvin": 2700, "transition": 3}`.
Parameters must be supported by the entity's Home Assistant service. Targets
cannot be overridden in JSON parameters.

Light and switch targets use their `turn_on` and `turn_off` services; covers use
`open_cover` and `close_cover`. Target selection is entity-based. Climate devices,
arbitrary scripts and scenes are not included in this first editor.

**Mon–Fri** means Monday to Friday, including public holidays. Sunrise and sunset
require `sun.sun` and a correctly configured Home Assistant location. The offset
range is −120 to +120 minutes. Time calculations and day boundaries use Home
Assistant's time zone. A single-date plan stays visible after completion, paused.

## Pause and skip semantics

- The switch enables/disables the **plan**, without immediately changing the device.
  Disabling also suppresses its future off action. Use the device controls elsewhere
  in Home Assistant if you want to turn the device off immediately.
- **Skip today** skips remaining activations on today's calendar date. Scheduled
  `turn_off`/`close_cover` actions still run. It does not undo an activation that has
  already happened. **Restore today** cancels the skip; missed actions are not replayed.
- The skip date is determined and stored by the server. It survives restarts and
  automatically stops matching at local midnight, without a running browser.
- Saving a plan or enabling it at a scheduled minute can execute that minute's
  action, as in upstream Scheduler. This implementation uses two point-in-time
  actions, not a continuously enforced desired state. It does not replay an entire
  missed interval after a long shutdown.
- Both times apply to the selected **calendar days**. Daily plans can turn on in
  the evening and off the next morning. An overnight interval anchored to one
  selected weekday is not supported; the editor rejects that fixed-time case.
  For sun-based plans, the two events likewise run on the selected calendar days.
- Several plans may target the same entity. Each scheduled action runs independently;
  the latest executed action wins. The UI shows actual entity state, not a prediction.

WorkFlow only lists its own tagged plans. Existing Scheduler rules are retained
and remain managed by their existing card. Existing Node-RED/input_datetime
arrangements are not automatically migrated. When switching a device to WorkFlow,
disable its old Node-RED scheduling to avoid two systems controlling it.

## Updates, data and rollback

Update this add-on through the store and press **Start** again to copy the new
files, then restart Home Assistant Core. In Dashboard Resources, update the existing
WorkFlow JavaScript module URL to `/local/workflow-timers/workflow-timers.js?v=1.2.4`
and fully reload each browser. Edit the existing resource instead of adding a duplicate.
The sidebar panel receives the versioned URL automatically after Core restarts. Keep the slug `workflow_timers` unchanged.
The installer touches only `custom_components/scheduler` and `www/workflow-timers`.
It does not change `configuration.yaml` or the `.storage` directory.

Scheduler data is stored in Home Assistant's `.storage/scheduler.storage`, which
belongs to the Home Assistant backup. An add-on-only backup does **not** contain
these plans. Take a full Home Assistant backup before first installation or update.
The installer keeps copies of replaced code in its private `/data/backups` directory,
along with a `files.json` journal. A failed file copy rolls completed writes back.
A process or power failure during installation may require restarting the installer
before restarting Core. Uninstalling the installer does not remove the installed
integration or its data.

For a full rollback, restore a Home Assistant backup. To return to official
Scheduler, remove WorkFlow skip tags or cancel active skips first, restore official
Scheduler files, remove the WorkFlow dashboard resource/card and restart Core.
The sidebar entry goes away when the modified integration is no longer loaded.
Keep the original Scheduler data if you want its plans to remain available.

## Troubleshooting

- No sidebar entry: check the installer log, restart Core, and add the Scheduler
  integration under Devices & services. Refresh the browser.
- Unknown custom card: add the resource as a JavaScript module and reload the page.
- No devices: supported domains are light, switch, fan, input_boolean and cover.
- Read-only view: changes in the WorkFlow UI require an administrator account.
- A device stays unavailable: the row reports its real HA state. Check the device
  integration and Home Assistant logs; saving a timer does not prove service execution.
- Skip is missing after an update: an official HACS Scheduler update may have
  replaced the WorkFlow backend. Run this installer again and restart Core.

No long-lived access token, extra exposed port, Supervisor API permission or
external JavaScript CDN is needed. The panel and card use your signed-in Home Assistant session. Neither requires Ingress.

[License](LICENSE) · [Support](https://github.com/Jirkas-prog/home-assistant-addons/issues)

## Device selection

Search uses the Home Assistant entity friendly name and entity ID, ignoring case
and accents. Names are displayed above IDs; the stored entity IDs are never renamed.
Selected devices remain at the top even when they do not match the current search.
The selection count always includes all selected devices. Unchecking returns an
entity to name order (or hides it when it does not match the current search).

Dropdowns use native keyboard behavior with an application-themed picker where
customizable select is supported. Other browsers retain their native picker.

Imported plans may include shared on/off state conditions. The editor shows them
under Conditions and preserves them unless unchecked. Per-device checkboxes select
which of the two scheduled actions applies; this supports off-only companion
devices while retaining at least one action at each scheduled time.

## Timer views

Use the header to choose Timeline, Dial or Groups. The browser remembers the last view. Schedules, language and permissions stay the same. The dial shows up to twelve intervals including the selection. Select any other timer in the list. An ≈ indicates an estimated position based on the next solar event. Scheduler continues to run the timer.

Select **Edit overview → View switcher** in the sidebar panel or card to save your choice in this browser. To lock the style on a particular card and hide this preference, set `view_switcher` in the card configuration. Use `tabs` (default), `menu` (dropdown), `dock` (bottom bar) or `gallery` (visual picker).

~~~yaml
type: custom:workflow-timers-card
view_switcher: tabs
~~~

## Timeline and editing

The buttons in the header switch between Timeline, Dial and Groups. The timeline always shows the full day and all groups. Search and status filters apply only to Dial and Groups. **Edit overview** highlights the page in amber and reveals the timeline style selector. Your browser remembers the style. The indicator on the left shows the device state. Select it for the target names, individual states, repeat days and exact solar rules. The switch on the right enables the plan. A device can be on while the current plan is paused or outside its interval.

The timer editor is only available in **Edit overview** mode. Choose **Edit**, select a timeline name or interval, or use **New timer**. The editor uses **Schedule** and **Devices** tabs on every screen, with **Rows** as the default action layout. Finish editing to return to the regular view.

In the regular view, select the device indicator on the left to turn individual targets on or off immediately. This leaves the plan and its next action intact. The switch on the right of the row enables the timer.

In **Arrange**, drag a handle or use the arrows. Use a timer's group menu to move it to another group. Removing a group keeps all its timers under **Ungrouped**. You can undo changes or cancel before saving. An administrator saves the order for all three views on the server. If another user has changed the groups, reopen the organizer before trying again.

### Multiple intervals and manual control

Select **Add interval** to add another on and off pair. **Rows** gives each action its own line. **Pairs** shows the two times side by side. Switching preserves your draft. All intervals in a plan share days, targets, conditions and parameters. The trash button removes both actions of a pair. Use fixed times for multiple intervals on a single date. The editor checks fixed intervals for overlaps. Solar times can overlap as the seasons change.

Under **Devices**, the switch next to a selected target sends a command immediately. Closing the editor does not undo that command. For covers, the switch opens or closes the cover. The timer continues to follow the schedule. Unavailable targets have disabled switches.

### Manage devices

Open **Edit overview → Manage devices**. The list starts with the targets of your WorkFlow timers. Use **Add devices** to search supported Home Assistant entities by name or ID. A plus or minus saves the change immediately for this Home Assistant instance. The editor offers listed devices just below the checked targets. Removing a device from the list leaves all plans, automations and entities intact.

**Timers** counts distinct WorkFlow timers, including disabled ones. Multiple intervals in one timer count once. **HA automations** counts loaded automations with a direct reference to the entity or its parent device, once per automation. Indirect references through scripts, areas, templates and Node-RED may be absent. A dash means the count is unavailable.
