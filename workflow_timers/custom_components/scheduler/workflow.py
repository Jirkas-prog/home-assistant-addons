"""WorkFlow panel and persistent, server-dated skip-today command."""
import asyncio

import voluptuous as vol
from homeassistant.components import automation, websocket_api
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import config_validation as cv
from homeassistant.components.panel_custom import async_register_panel
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .workflow_layout import current_layout, save_layout, valid_layout
from .workflow_rules import MANAGED_TAG, SKIP_PREFIX


@websocket_api.websocket_command({vol.Required("type"): "scheduler/workflow_info"})
@callback
def websocket_info(hass, connection, msg):
    connection.send_result(msg["id"], {
        "version": "1.2.3",
        "layout": current_layout(hass.data["scheduler"]["coordinator"].store),
        "devices": hass.data["scheduler"]["coordinator"].store.workflow_devices
        if connection.user.is_admin else {},
        "today": dt_util.now().date().isoformat(),
        "time_zone": hass.config.time_zone,
    })


@websocket_api.websocket_command({
    vol.Required("type"): "scheduler/workflow_skip",
    vol.Required("schedule_id"): str,
    vol.Required("skip"): bool,
})
@websocket_api.async_response
async def websocket_skip(hass, connection, msg):
    connection.require_admin()
    coordinator = hass.data["scheduler"]["coordinator"]
    async with hass.data["scheduler"]["workflow_lock"]:
        if coordinator.async_get_schedule(msg["schedule_id"]) is None:
            connection.send_error(msg["id"], "not_found", "Časovač již neexistuje.")
            return
        tags = coordinator.async_get_tags_for_schedule(msg["schedule_id"])
        if MANAGED_TAG not in tags:
            connection.send_error(msg["id"], "invalid_format", "Tento časovač nespravuje WorkFlow.")
            return
        tags = [tag for tag in tags if not tag.startswith(SKIP_PREFIX)]
        if msg["skip"]:
            tags.append(SKIP_PREFIX + dt_util.now().date().isoformat())
        coordinator.async_assign_tags_to_schedule(msg["schedule_id"], tags)
        # Save before acknowledging; don't restart timers or replay current actions.
        await coordinator.store.async_save()
        hass.data["scheduler"]["schedules"][msg["schedule_id"]].async_write_ha_state()
        hass.bus.async_fire("scheduler_updated")
        connection.send_result(msg["id"], {"success": True})


_GROUP_SCHEMA = {vol.Required("name"): str, vol.Required("ids"): [str]}


@websocket_api.websocket_command({
    vol.Required("type"): "scheduler/workflow_layout",
    vol.Required("before"): [_GROUP_SCHEMA],
    vol.Required("layout"): [_GROUP_SCHEMA],
})
@websocket_api.async_response
async def websocket_layout(hass, connection, msg):
    connection.require_admin()
    data = hass.data["scheduler"]
    coordinator = data["coordinator"]
    async with data["workflow_lock"]:
        before = current_layout(coordinator.store)
        if before != msg["before"]:
            connection.send_error(msg["id"], "layout_conflict", "Layout has changed.")
            return
        if not valid_layout(before, msg["layout"]):
            connection.send_error(msg["id"], "invalid_format", "Invalid layout.")
            return
        changed = await save_layout(coordinator, before, msg["layout"])
        for sid in changed:
            if sid in data["schedules"]:
                data["schedules"][sid].async_write_ha_state()
        hass.bus.async_fire("scheduler_updated")
        connection.send_result(msg["id"], {"success": True})


@websocket_api.websocket_command({vol.Required("type"): "scheduler/workflow_usage"})
@callback
def websocket_usage(hass, connection, msg):
    """Count each HA automation once, including references to the parent device."""
    connection.require_admin()
    registry = er.async_get(hass)
    usage = {}
    for automation_id in hass.states.async_entity_ids("automation"):
        targets = set(automation.entities_in_automation(hass, automation_id))
        for device_id in automation.devices_in_automation(hass, automation_id):
            targets.update(entry.entity_id for entry in er.async_entries_for_device(registry, device_id))
        for entity_id in targets:
            usage[entity_id] = usage.get(entity_id, 0) + 1
    connection.send_result(msg["id"], usage)


@websocket_api.websocket_command({
    vol.Required("type"): "scheduler/workflow_device",
    vol.Required("entity_id"): cv.entity_id,
    vol.Required("include"): bool,
})
@websocket_api.async_response
async def websocket_device(hass, connection, msg):
    """Override membership of one target without editing plans or the HA registry."""
    connection.require_admin()
    data = hass.data["scheduler"]
    entity_id = msg["entity_id"]
    async with data["workflow_lock"]:
        store = data["coordinator"].store
        previous = store.workflow_devices
        if msg["include"] and (
            entity_id.partition(".")[0] not in {"switch", "light", "input_boolean", "fan", "cover"}
            or entity_id.startswith("switch.schedule_")
            or hass.states.get(entity_id) is None
            or any(s.get("entity_id") == entity_id for s in data["coordinator"].async_get_schedules())
        ):
            connection.send_error(msg["id"], "invalid_target", "Unsupported or missing device.")
            return
        store.workflow_devices = {**previous, entity_id: msg["include"]}
        try:
            await store.async_save()
        except Exception:
            store.workflow_devices = previous
            raise
        hass.bus.async_fire("scheduler_updated")
        connection.send_result(msg["id"], store.workflow_devices)


async def async_setup_workflow(hass):
    hass.data["scheduler"]["workflow_lock"] = asyncio.Lock()
    websocket_api.async_register_command(hass, websocket_info)
    websocket_api.async_register_command(hass, websocket_skip)
    websocket_api.async_register_command(hass, websocket_layout)
    websocket_api.async_register_command(hass, websocket_usage)
    websocket_api.async_register_command(hass, websocket_device)
    await async_register_panel(
        hass,
        frontend_url_path="workflow-timers",
        webcomponent_name="workflow-timers-panel",
        sidebar_title="WorkFlow Timers",
        sidebar_icon="mdi:timer-outline",
        module_url="/local/workflow-timers/workflow-timers.js?v=1.2.3",
        trust_external=True,
    )
