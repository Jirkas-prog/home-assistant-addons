"""Isolated Linux integration startup test; never connects to a real household."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
import logging
from pathlib import Path
import shutil
import tempfile

from homeassistant import bootstrap, loader
from homeassistant.core import HomeAssistant


async def main():
    logging.basicConfig(level=logging.WARNING)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        source = Path(__file__).resolve().parents[1]
        shutil.copytree(source / "custom_components", root / "custom_components", ignore=shutil.ignore_patterns("__pycache__"))
        hass = HomeAssistant(folder)
        loader.async_setup(hass)
        try:
            result = await bootstrap.async_from_config_dict({
                "homeassistant": {"name": "Timer QA", "time_zone": "Europe/Prague", "latitude": 50.0, "longitude": 15.0, "elevation": 100, "unit_system": "metric"},
                "http": {"server_host": "127.0.0.1", "server_port": 18773},
                "frontend": {},
                "automation": [{
                    "alias": "Device usage",
                    "triggers": [{"trigger": "state", "entity_id": "switch.qa"}],
                    "actions": [{"action": "switch.turn_off", "target": {"entity_id": "switch.qa"}}],
                }],
            }, hass)
            assert result is not None
            flow = await hass.config_entries.flow.async_init("scheduler", context={"source": "user"}, data={})
            assert flow["type"] == "create_entry", flow
            await hass.async_block_till_done()
            assert "scheduler" in hass.data, (flow, flow["result"].reason)
            coordinator = hass.data["scheduler"]["coordinator"]
            coordinator.async_create_schedule({"name": "QA timer", "weekdays": ["daily"], "repeat_type": "repeat", "start_date": None, "end_date": None, "tags": ["workflow-timers:v1"], "timeslots": [{"start": "07:00:00", "actions": [{"entity_id": "switch.qa", "service": "switch.turn_on", "service_data": {}}]}, {"start": "09:00:00", "actions": [{"entity_id": "switch.qa", "service": "switch.turn_off", "service_data": {}}]}]})
            await hass.async_block_till_done()
            schedules = coordinator.async_get_schedules()
            assert len(schedules) == 1, schedules
            schedule = schedules[0]
            assert schedule["entity_id"] and len(schedule["timestamps"]) == 2, schedule
            entity_id = schedule["entity_id"]
            coordinator.async_edit_schedule(schedule["schedule_id"], {"name": "Renamed QA timer"})
            await hass.async_block_till_done()
            assert coordinator.async_get_schedules()[0]["entity_id"] == entity_id
            assert coordinator.async_get_schedules()[0]["name"] == "Renamed QA timer"
            assert "workflow-timers" in hass.data["frontend_panels"]
            from custom_components.scheduler.workflow import websocket_layout
            from custom_components.scheduler.workflow_layout import current_layout
            from custom_components.scheduler.store import ScheduleStorage
            sid = schedule["schedule_id"]
            times = ["07:00:00", "09:00:00", "12:00:00", "13:00:00", "17:00:00", "20:00:00"]
            actions = [{"start": start, "actions": [{"entity_id": "switch.qa", "service": "switch.turn_off" if i % 2 else "switch.turn_on", "service_data": {}}]} for i, start in enumerate(times)]
            coordinator.async_edit_schedule(sid, {"timeslots": actions, "tags": ["workflow-timers:v1", "other", "workflow-skip:2030-01-01"]})
            await hass.async_block_till_done()
            prior = deepcopy(coordinator.async_get_schedules()[0])
            assert len(prior["timestamps"]) == 6
            assert "scheduler/workflow_layout" in hass.data["websocket_api"]
            history = []
            connection = SimpleNamespace(require_admin=lambda: history.append("admin"), send_result=lambda *args: history.append("saved"), send_error=lambda _, code, text: history.append(code))
            before = current_layout(coordinator.store)
            assert before == [{"name": "", "ids": [sid]}]
            after = [{"name": "Pond", "ids": [sid]}, {"name": "Empty", "ids": []}]
            handle = websocket_layout
            while hasattr(handle, "__wrapped__"):
                handle = handle.__wrapped__
            for layout in [[], after, after]:
                await handle(hass, connection, {"id": 1, "before": before, "layout": layout})
            assert history == ["admin", "invalid_format", "admin", "saved", "admin", "layout_conflict"], history
            saved = coordinator.async_get_schedules()[0]
            assert saved["timeslots"] == prior["timeslots"] and saved["timestamps"] == prior["timestamps"]
            assert set(saved["tags"]) == set(prior["tags"]) | {"workflow-group:Pond"}
            from custom_components.scheduler.workflow import websocket_device, websocket_usage
            assert not coordinator.store.workflow_devices
            assert "scheduler/workflow_usage" in hass.data["websocket_api"]
            history.clear()
            results = []
            connection.send_result = lambda _, value: results.append(value)
            usage = websocket_usage
            while hasattr(usage, "__wrapped__"):
                usage = usage.__wrapped__
            usage(hass, connection, {"id": 1})
            assert results[-1].get("switch.qa") == 1, results
            change = websocket_device
            while hasattr(change, "__wrapped__"):
                change = change.__wrapped__
            hass.states.async_set("light.spare", "off")
            for target, include in [("switch.qa", False), ("light.spare", True), ("sensor.invalid", True)]:
                await change(hass, connection, {"id": 1, "entity_id": target, "include": include})
            assert history == ["admin", "admin", "admin", "admin", "invalid_target"], history
            assert hass.states.get("light.spare").state == "off"
            restored = ScheduleStorage(hass)
            await restored.async_load()
            assert current_layout(restored) == after
            assert restored.workflow_devices == {'switch.qa': False, 'light.spare': True}
            assert [slot["start"] for slot in restored.async_get_schedule(sid)["timeslots"]] == times
            assert await hass.config_entries.async_unload(flow["result"].entry_id)
            print("PASS: full Home Assistant bootstrap, config flow, schedule entity, six actions, layout persistence, conflict checks, rename, sidebar panel and unload")
        finally:
            await hass.async_stop(force=True)


if __name__ == "__main__":
    asyncio.run(main())
