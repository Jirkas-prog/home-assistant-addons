# 1.2.4

- Fix Home Assistant automation counts, saving the shared device list, arranging timers and skipping today. These commands use Home Assistant's built-in administrator check.
- Test all four commands through Home Assistant's WebSocket dispatcher for both administrators and non-administrators.
- Run the installer once, restart Core and update the dashboard resource to /local/workflow-timers/workflow-timers.js?v=1.2.4.

# 1.2.3

- Manage a shared device list from Edit overview. Search by name or ID and see distinct WorkFlow timer and Home Assistant automation counts. Removing a list entry leaves the entity and its schedules unchanged.
- Upgrade from 1.0.6 with three views, grouped ordering, multiple intervals, quick controls and a separate edit mode. Existing schedules are preserved.
- Run the installer once, restart Core and update the dashboard resource to /local/workflow-timers/workflow-timers.js?v=1.2.3.

# 1.2.2

- Show all groups across the full day on the timeline. Keep search and status filters in Dial and Groups.
- Highlight edit mode with a tinted background, a labeled bar and a checkmark to finish. Choose the timeline style in edit mode.
- Run the installer once, restart Core and update the dashboard resource to /local/workflow-timers/workflow-timers.js?v=1.2.2.

# 1.2.1

- Open the timer editor only in Edit overview mode. Use the same tabbed editor on desktop and mobile, with actions shown in rows by default.
- Control each device directly from the timeline status popover. Manual commands leave the schedule and its next action intact.
- Run the installer once, restart Core and update the dashboard resource to /local/workflow-timers/workflow-timers.js?v=1.2.1.

# 1.2.0

- Add multiple on/off intervals to one timer. Switch between individual action rows and side-by-side pairs without losing edits.
- Control selected devices directly in the editor without modifying the schedule.
- Pick a timeline style, see device state separately from the plan switch and read the times directly on the chart.
- Arrange timers and groups by dragging, using arrows or choosing a destination. Removing a group keeps its timers. Layout changes do not reschedule actions.
- Edit schedules and targets side by side or switch between them on a small screen.
- Run the installer once, restart Core and update the dashboard resource to /local/workflow-timers/workflow-timers.js?v=1.2.0.

# 1.1.0

- Switch between Timeline, Dial and Groups in the dashboard card and sidebar panel. The browser remembers the last view independently of timer data.
- Choose tabs, a menu, a floating dock or a visual picker in Edit overview. Searches and timer settings survive view changes.
- Run the installer once, restart Core and update the existing dashboard module to /local/workflow-timers/workflow-timers.js?v=1.1.0. Reload the browser.

# 1.0.6

- Show the Scheduler replacement option and backup instructions in English and Czech in Supervisor.
- Show saving progress and localized JSON errors in the dashboard card and sidebar panel. Ignore inactive fields when validating a plan and wrap long labels on small screens.
- Remove an unused network session and deprecated configuration flow metadata. The integration keeps its existing plans, tags and entity IDs.
- After updating, run the installer once, restart Core and update the existing dashboard module URL to `/local/workflow-timers/workflow-timers.js?v=1.0.6`. Fully reload the browser.

# 1.0.5

- Add English/Czech interface selection, following Home Assistant by default and remembering explicit browser choices.
- Translate editor labels, validation messages, calendar labels and the standalone preview without changing user-defined names or service data.
- Preserve open forms during external language changes; changing language sends no scheduling commands.
- Use the permanent WorkFlow Timers product name in the sidebar and English documentation labels.
- Verify the existing scheduler model and installer preservation checks plus browser language regressions. Scheduling rules and storage formats are unchanged.

# 1.0.4

- Create named Home Assistant toggle helpers directly in the timer editor and select them automatically.
- Organize related timers into named groups, with group selection and creation in the editor.

# 1.0.3

- Fix sidebar panel creation in Home Assistant by setting host attributes after the custom element is connected.

# Changelog

## 1.0.2

- Preserve shared on/off state conditions when editing imported schedules.
- Support per-device on-only and off-only actions without adding unintended actions during edits.

## 1.0.1

- Made device names prominent, with secondary entity IDs and accent-insensitive search by either.
- Pinned selected devices above results, including during search, with an always-visible selection count.
- Restored unchecked devices to their alphabetical position and retained missing selected entities for removal.
- Improved editor text readability and styled dropdown pickers in supporting browsers, with native fallbacks.
- Added a 400-device preview fixture (`?many=1`) and selection regression checks.

## 1.0.0

- Added a Czech full-width timer panel and matching dashboard card.
- Added multi-entity on/off plans, per-entity parameters, weekdays, calendar dates
  and sunrise/sunset offsets.
- Added persistent server-side skip-today behavior that preserves off actions.
- Added a one-shot Home Assistant add-on installer with source backups and rollback.
- Based scheduling on the GPL-3.0 Scheduler integration; fixed rename identity,
  action-queue initialization and missing-sun timestamp indexing in this distribution.
- Verified standalone checks, UI creation/editing and isolated Home Assistant
  Core 2026.10.3 setup. Initial release remains experimental pending deployment
  on Home Assistant Supervisor and verification with physical devices.
