"""MQTT does not require a disk scan, an administrator token or a live broker."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server
import storage
import telemetry


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("storage.sync_dir"))
        self.enterContext(patch("server.subprocess.check_output", return_value="restic test"))
        self.enterContext(patch("server.list_mounts", return_value={}))
        self.paths = self.enterContext(patch("server.mounted_paths", return_value={"/media/source"}))
        self.control = server.Controller(self.data)
        self.control.engine.config = dict(server.DEFAULTS, jobs=[
            dict(source="/media/source", target="", enabled=False)])

    def test_identity_survives_restart_and_all_discovery_is_read_only(self):
        identity = self.control.telemetry._identity()
        self.assertEqual(identity, server.Controller(self.data).telemetry._identity())
        configs = dict(telemetry.discovery(identity, server.VERSION))
        self.assertEqual(len(configs), 12)
        self.assertEqual(len({c["unique_id"] for c in configs.values()}), 12)
        self.assertEqual(len({c["default_entity_id"] for c in configs.values()}), 12)
        for channel, config in configs.items():
            self.assertIn(identity, channel)
            self.assertNotIn("command_topic", config)
            self.assertTrue(config["availability_topic"].endswith("/availability"))
            self.assertEqual(config["device"]["identifiers"], [identity])

    def test_waiting_is_not_a_failure_and_private_job_data_stays_local(self):
        self.control.job.update(message="private", logs=["private"], plan={"token": "private"})
        state = self.control.telemetry_state()
        self.assertEqual(set(state), set(telemetry.SENSORS) | set(telemetry.BINARY))
        self.assertEqual(state["status"], "waiting_for_target")
        self.assertTrue(state["sources_connected"])
        self.assertFalse(state["targets_connected"] or state["problem"] or state["schedule"])
        self.assertIsNone(state["last_success"])
        self.assertNotIn("private", json.dumps(state))
        self.assertNotIn("/media", json.dumps(state))

    def test_missing_active_target_and_recovery(self):
        self.control.engine.config.update(enabled=True, jobs=[
            dict(source="/media/source", target=t, enabled=True) for t in ("/share/one", "/share/two")])
        state = self.control.telemetry_state()
        self.assertEqual((state["source_count"], state["target_count"]), (1, 2))
        self.assertTrue(state["problem"])
        self.paths.return_value.update({"/share/one", "/share/two"})
        self.assertFalse(self.control.telemetry_state()["problem"])
        self.control.engine.replacement = {"status": "interrupted"}
        state = self.control.telemetry_state()
        self.assertTrue(state["problem"] and state["replacement"])

    def test_last_success_survives_failed_backup_and_restart(self):
        with patch.object(self.control.engine, "backup"):
            self.control.job.update(action="backup", running=True)
            self.control._work("backup", {})
        timestamp = self.control.telemetry_state()["last_success"]
        self.assertTrue(timestamp)
        with patch.object(self.control.engine, "backup", side_effect=RuntimeError("test failure")):
            self.control._work("backup", {})
        state = server.Controller(self.data).telemetry_state()
        self.assertEqual(state["last_success"], timestamp)
        self.assertTrue(state["problem"])

    def test_disabled_never_contacts_supervisor(self):
        storage.save(self.data / "options.json", {"mqtt_enabled": False})
        with patch("telemetry.broker_config") as service:
            publisher = server.Controller(self.data).telemetry
            publisher.start()
            publisher.stop()
            self.assertEqual(publisher.info(), {"status": "disabled"})
            service.assert_not_called()

    def test_broker_failure_does_not_break_scheduler_or_expose_errors(self):
        storage.save(self.data / "options.json", {"mqtt_enabled": True})
        publisher = server.Controller(self.data).telemetry
        retry = threading.Event()
        with patch("telemetry.broker_config", side_effect=OSError("private")), \
                patch.object(publisher._stop, "wait", side_effect=lambda _: (retry.set(), publisher._stop.set())):
            publisher.start()
            self.assertTrue(retry.wait(3))
            publisher.stop()
        self.assertEqual(publisher.info(), {"status": "unavailable"})
        self.assertFalse(self.control.telemetry_state()["problem"])

    def test_heartbeat_only_reads_the_mount_table(self):
        types = {Path("/media/local"): {"autofs", "ntfs3"}, Path("/media/asleep"): {"autofs"},
                 Path("/media/alias"): {"cifs"}, Path("/share/other"): {"ext4", "cifs"}}
        with patch("storage._mount_types", return_value=types), patch("storage.shutil.disk_usage") as usage:
            self.assertEqual(storage.mounted_paths(), {str(Path("/media/local"))})
            usage.assert_not_called()
