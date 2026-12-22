"""Synthetic SMART reports and private temporary settings. No hardware or live HA."""
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import health
from health import Health


DISK = "/media/data"
BACKUP = "/share/backup"
SENSOR = "sensor.data_smart_status"
BINARY = "binary_sensor.backup_smart_problem"
SMART = "binary_sensor.drive_health_1234567890abcdef1234_smart"
TEMPERATURE = "sensor.drive_health_1234567890abcdef1234_temperature"


def report(entity=SENSOR, state="PASSED", **attributes):
    return dict(entity_id=entity, state=state, attributes=attributes,
                last_reported=datetime.now(timezone.utc).isoformat())


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        if os.name != "posix":
            self.enterContext(patch("storage.sync_dir"))
        self.mounts = {
            DISK: dict(volume="ext4:1234", free=0, total=100, mount_id="1", dev=1001),
            BACKUP: dict(volume="ntfs3:5678", free=100, total=100, mount_id="2", dev=1002),
        }
        self.rows = {SENSOR: report(), BINARY: report(BINARY, "on", device_class="problem")}
        self.candidates = [SENSOR, BINARY]
        self.temperature_pairs = []
        self.api = self.enterContext(patch("supervisor._request", side_effect=self.request))
        self.health = Health(self.data)

    def request(self, method, path, body=None, *, timeout):
        self.assertEqual(timeout, 5)
        if method == "POST":
            self.assertEqual(path, "/core/api/template")
            query = {"template": health._SUGGEST}
            if self.temperature_pairs:
                query["variables"] = {"drive_temperatures": self.temperature_pairs}
            self.assertEqual(body, query)
            value = self.candidates
        else:
            self.assertEqual(method, "GET")
            self.assertIsNone(body)
            self.assertTrue(path.startswith("/core/api/states/"))
            value = self.rows[path.removeprefix("/core/api/states/")]
        if isinstance(value, Exception):
            raise value
        return io.BytesIO(value if isinstance(value, bytes) else json.dumps(value).encode())

    def configure(self, path=DISK, entity=SENSOR):
        self.health.configure(dict(path=path, entity=entity), self.mounts)

    def test_idle_snapshot_and_unconfigured_capacity_are_not_smart(self):
        self.assertEqual(self.health.suggestions(), [])
        initial = self.health.snapshot(self.mounts)
        self.assertEqual(set(initial), {"system", DISK, BACKUP})
        for item in initial.values():
            self.assertEqual(item, dict(status="unknown", reason="not_configured", entity="", checked=None))
        self.api.assert_not_called()
        self.assertEqual(self.health.check(self.mounts), initial)
        self.assertEqual(self.api.call_count, 1)
        self.assertEqual(self.health.suggestions(), sorted(self.candidates))

    def test_check_polarity_freshness_persistence_and_private_cache(self):
        self.configure()
        self.configure(BACKUP, BINARY)
        self.configure("system", "sensor.ssd_smart")
        self.rows["sensor.ssd_smart"] = report("sensor.ssd_smart", "FAILED", secret="do not disclose")
        self.assertEqual(self.health.snapshot(self.mounts)[DISK]["reason"], "pending")
        self.api.assert_not_called()
        results = self.health.check(self.mounts)
        self.assertEqual(results[DISK]["status"], "ok")
        for path in (BACKUP, "system"):
            self.assertEqual(results[path]["status"], "problem")
            self.assertEqual(datetime.fromisoformat(results[path]["checked"]).tzinfo, timezone.utc)
        self.assertNotIn("do not disclose", json.dumps(results))
        self.assertNotIn("do not disclose", self.health.path.read_text())
        self.assertNotIn("ext4:1234", self.health.path.read_text())
        self.assertNotIn("checked", self.health.path.read_text())
        self.assertEqual(self.api.call_count, 4)
        results[DISK]["status"] = "problem"
        self.health.suggestions().clear()
        self.assertEqual(self.health.snapshot(self.mounts)[DISK]["status"], "ok")
        self.assertTrue(self.health.suggestions())
        self.assertEqual(self.api.call_count, 4)
        reloaded = Health(self.data)
        self.assertEqual(reloaded.snapshot(self.mounts)[DISK]["reason"], "pending")
        self.assertEqual(reloaded.snapshot(self.mounts)[BACKUP]["entity"], BINARY)
        self.rows[BINARY]["state"] = "off"
        self.assertEqual(reloaded.check(self.mounts)[BACKUP]["status"], "ok")

    def test_unsupported_states_never_imply_a_healthy_disk(self):
        self.configure()
        for state, attrs, reason in [
            ("on", {}, "unsupported"), ("0", {}, "unsupported"), ("0%", {}, "unsupported"),
            ("ok", {"device_class": "temperature"}, "unsupported"),
            ("good", {"unit_of_measurement": "GB"}, "unsupported"),
            ("PASSED with errors", {}, "unsupported"), ("PASSED", {"restored": True}, "unavailable"),
            ("unknown", {}, "unavailable"), ("unavailable", {}, "unavailable"),
        ]:
            with self.subTest(state=state, attrs=attrs):
                self.rows[SENSOR] = report(SENSOR, state, **attrs)
                result = self.health.check(self.mounts)[DISK]
                self.assertEqual((result["status"], result["reason"]), ("unknown", reason))
        self.configure(DISK, BINARY)
        for attrs in ({}, {"device_class": "connectivity"}, {"device_class": "battery"}):
            self.rows[BINARY] = report(BINARY, "off", **attrs)
            self.assertEqual(self.health.check(self.mounts)[DISK]["reason"], "unsupported")

    def test_drive_health_temperature_uses_existing_query_and_cache(self):
        self.configure(DISK, SMART)
        self.configure("system", SMART)
        self.rows[SMART] = report(SMART, "off", device_class="problem")
        self.temperature_pairs = [(SMART, TEMPERATURE)]
        stamp = self.rows[SMART]["last_reported"]
        row = [SMART, TEMPERATURE, "95", "°F", stamp]
        self.candidates = dict(ids=[SMART], temperatures=[row])
        result = self.health.check(self.mounts)
        self.assertEqual(self.health.suggestions(), [SMART])
        self.assertEqual(result[DISK]["temperature"], 35)
        self.assertEqual(result["system"]["temperature"], 35)
        self.assertNotIn("temperature", result[BACKUP])
        self.assertNotIn("temperature", self.health.path.read_text())
        self.assertIn("device_id(sibling) == device", health._SUGGEST)
        self.assertIn("get('device_class') == 'temperature'", health._SUGGEST)
        result[DISK]["temperature"] = 100
        self.assertEqual(self.health.snapshot(self.mounts)[DISK]["temperature"], 35)
        self.assertNotIn("temperature", self.health.snapshot({})[DISK])
        self.assertEqual(self.api.call_count, 2)
        self.rows[SMART]["state"] = "on"
        row[2:4] = ["42.5", "°C"]
        result = self.health.check(self.mounts)[DISK]
        self.assertEqual((result["status"], result["temperature"]), ("problem", 42.5))
        self.assertEqual(self.api.call_count, 4)
        self.rows[SMART]["state"] = "unavailable"
        self.temperature_pairs = []
        self.assertNotIn("temperature", self.health.check(self.mounts)[DISK])

    def test_missing_stale_or_mismatched_temperature_never_overrides_smart(self):
        self.configure(DISK, SMART)
        self.rows[SMART] = report(SMART, "off", device_class="problem")
        self.temperature_pairs = [(SMART, TEMPERATURE)]
        now = datetime.now(timezone.utc)
        valid = [SMART, TEMPERATURE, "29", "°C", now.isoformat()]
        for index, value in [(0, BINARY), (1, "sensor.other_temperature"), (2, "NaN"),
                             (2, "Infinity"), (2, "-300"), (2, "unavailable"), (2, True),
                             (3, "GB"), (4, "2024-01-01"), (4, ""), (4, None),
                             (4, (now - timedelta(hours=37)).isoformat()),
                             (4, (now + timedelta(minutes=10)).isoformat())]:
            with self.subTest(index=index, value=value):
                row = valid.copy()
                row[index] = value
                self.candidates = dict(ids=[SMART], temperatures=[None, [], row])
                result = self.health.check(self.mounts)[DISK]
                self.assertEqual(result["status"], "ok")
                self.assertNotIn("temperature", result)
        self.candidates = TimeoutError()
        self.assertEqual(self.health.check(self.mounts)[DISK]["status"], "ok")

    def test_report_time_and_cached_results_expire(self):
        self.configure()
        now = datetime.now(timezone.utc)
        row = self.rows[SENSOR]
        row["last_updated"] = now.isoformat()
        for bad in ((now - timedelta(hours=37)).isoformat(), (now + timedelta(minutes=6)).isoformat(),
                    "invalid", "2026-03-03T12:31:00"):
            row["last_reported"] = bad
            result = self.health.check(self.mounts)[DISK]
            self.assertEqual((result["status"], result["reason"]), ("unknown", "stale"))
        del row["last_reported"]
        self.assertEqual(self.health.check(self.mounts)[DISK]["status"], "ok")
        with patch("health.datetime") as clock:
            clock.now.return_value = now + timedelta(hours=37)
            self.assertEqual(self.health.snapshot(self.mounts)[DISK]["reason"], "stale")
        del row["last_updated"]
        self.assertEqual(self.health.check(self.mounts)[DISK]["reason"], "stale")

    def test_api_failure_clears_a_previous_pass_and_does_not_leak_details(self):
        self.configure()
        self.assertEqual(self.health.check(self.mounts)[DISK]["status"], "ok")
        for raw, reason in [
            (health.supervisor._NotFound("private"), "missing"),
            (TimeoutError("private"), "api_error"), (RuntimeError("private"), "api_error"),
            (report("sensor.other"), "api_error"), (b"{", "api_error"), ([], "api_error"),
            (b" " * (health._LIMIT + 1), "api_error"),
        ]:
            with self.subTest(reason=reason):
                self.rows[SENSOR] = raw
                result = self.health.check(self.mounts)[DISK]
                self.assertEqual((result["status"], result["reason"]), ("unknown", reason))
                self.assertNotIn("private", json.dumps(result))

    def test_disconnect_replacement_and_removal_do_not_reuse_old_health(self):
        self.configure()
        self.assertEqual(self.health.check(self.mounts)[DISK]["status"], "ok")
        self.api.reset_mock()
        self.assertEqual(self.health.check({})[DISK]["reason"], "offline")
        self.assertEqual(self.api.call_count, 1)  # Only the suggestions query.
        self.mounts[DISK]["volume"] = "ext4:4321"
        self.assertEqual(self.health.snapshot(self.mounts)[DISK]["reason"], "drive_changed")
        self.assertEqual(self.health.check(self.mounts)[DISK]["reason"], "drive_changed")
        self.assertEqual(self.api.call_count, 2)
        self.configure()
        self.assertEqual(self.health.snapshot(self.mounts)[DISK]["reason"], "pending")
        self.assertEqual(self.health.check(self.mounts)[DISK]["status"], "ok")
        self.health.configure(dict(path=DISK, entity=""), {})
        self.assertEqual(self.health.snapshot(self.mounts)[DISK]["reason"], "not_configured")
        self.assertNotIn(DISK, Health(self.data).snapshot({}))

    def test_ephemeral_volume_binding_expires_on_remount_or_process_restart(self):
        self.mounts[DISK]["volume"] = None
        self.configure()
        self.assertEqual(self.health.check(self.mounts)[DISK]["status"], "ok")
        self.assertEqual(Health(self.data).snapshot(self.mounts)[DISK]["reason"], "drive_changed")
        self.mounts[DISK]["mount_id"] = "88"
        self.assertEqual(self.health.snapshot(self.mounts)[DISK]["reason"], "drive_changed")

    def test_requests_are_limited_to_validated_entity_ids_and_known_drives(self):
        for entity in ("sensor.a/../../services", "switch.plug", "light.test", "sensor.ABC",
                       "binary_sensor.", "sensor.a?token=x", "sensor.a#x", "sensor.a\r\n",
                       "sensor.a b", "sensor." + "a" * 250, 1, None, {}):
            with self.subTest(entity=entity), self.assertRaises(ValueError):
                self.configure(DISK, entity)
        for path in ("/dev/sda", "/media/not_present", DISK + "/sub", "/share/../system", ["system"]):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.configure(path)
        for bad in (None, {}, [], dict(path=DISK, entity=SENSOR, status="ok")):
            with self.assertRaises(ValueError):
                self.health.configure(bad, self.mounts)
        self.api.assert_not_called()
        self.assertFalse(self.health.path.exists())

    def test_suggestions_cannot_inject_an_endpoint_or_override_manual_selection(self):
        self.configure()
        self.candidates = [SENSOR, "switch.door", BINARY, BINARY, "sensor.bad/../id", 1, None]
        self.health.check(self.mounts)
        self.assertEqual(self.health.suggestions(), sorted([SENSOR, BINARY]))
        self.assertNotIn(SENSOR, health._SUGGEST)
        self.assertNotIn("/api/states", health._SUGGEST)
        self.candidates = TimeoutError()
        self.assertEqual(self.health.check(self.mounts)[DISK]["status"], "ok")
        self.assertEqual(self.health.suggestions(), [])
        self.assertEqual(self.api.call_count, 4)

    def test_stale_worker_cannot_publish_after_user_changes_selection(self):
        self.configure()
        def reconfigure(method, path, payload, **kwargs):
            if method == "GET":
                self.configure(DISK, BINARY)
            return self.request(method, path, payload, **kwargs)

        self.api.side_effect = reconfigure
        result = self.health.check(self.mounts)[DISK]
        self.assertEqual((result["entity"], result["reason"]), (BINARY, "pending"))
        self.api.side_effect = self.request
        self.assertEqual(self.health.check(self.mounts)[DISK]["status"], "problem")

    def test_corrupt_config_and_failed_persistence_never_activate_untrusted_settings(self):
        self.configure()
        with patch("health.save", side_effect=OSError("private")), self.assertRaisesRegex(
                RuntimeError, "^Could not save SMART settings[.]$"):
            self.configure(DISK, BINARY)
        self.assertEqual(self.health.snapshot(self.mounts)[DISK]["entity"], SENSOR)
        self.health.path.write_text(json.dumps({DISK: dict(entity="sensor.bad/../id", drive="a" * 64)}))
        broken = Health(self.data)
        self.assertEqual(broken.snapshot(self.mounts)[DISK]["reason"], "config_error")
        with self.assertRaisesRegex(RuntimeError, "Invalid SMART settings file"):
            broken.configure(dict(path=DISK, entity=SENSOR), self.mounts)
        self.api.assert_not_called()
