"""Ingress, scheduler and recovery guards use only disposable local fixtures."""
from datetime import datetime
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from engine import Engine, DEFAULTS, validate_settings
import server
from storage import save, validate_pair


class ServiceTests(unittest.TestCase):
    def test_manifest_uses_a_supported_supervisor_stage(self):
        manifest = server.MANIFEST.read_text(encoding="utf-8").splitlines()
        stages = [line.split(":", 1)[1].strip() for line in manifest if line.startswith("stage:")]
        self.assertEqual(len(stages), 1)
        self.assertIn(stages[0], {"experimental", "stable", "deprecated"})

    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("storage.sync_dir"))
        self.config = dict(DEFAULTS, enabled=True, accepted=True, source="/media/source", target="/share/dest")
        self.control = server.Controller(self.data)

    def test_local_folders_are_not_disks_or_smart_sensors(self):
        source = dict(path="/media", dev=22, mount_id="example", volume=None, writable=False,
                      local_folder=True, total=1000, free=200, filesystem="ext4")
        with patch("server.localfolders.local_mounts", return_value={"/media": source}), \
                patch("server.list_mounts", return_value={}), \
                patch.object(self.control.discovery, "info", return_value={}):
            view = self.control.state()
        self.assertEqual(view["mounts"], [])
        self.assertEqual(view["local_folders"][0]["path"], "/media")
        self.assertNotIn("mount_id", view["local_folders"][0])
        self.assertNotIn("volume", view["local_folders"][0])
        self.assertNotIn("/media", view["maintenance"]["disks"])
        self.control.engine.config = dict(self.config, jobs=[
            dict(source="/media", target="/share/dest", enabled=True)])
        with patch("server.mounted_paths", return_value={"/share/dest"}), \
                patch("server.localfolders.local_mounts", return_value={"/media": source}):
            self.assertTrue(self.control.telemetry_state()["sources_connected"])
        with self.assertRaises(ValueError):
            self.control.start("smart", dict(path="/media", entity="binary_sensor.media_smart"))

    def test_local_folder_restore_is_never_a_physical_replacement(self):
        self.control.engine.config = self.config
        args = dict(source="/media", target="/share/dest", destination="/share/spare",
                    id="a"*32, empty_root=False, expected_device=42)
        with patch("server.threading.Thread") as thread:
            for bad in (dict(args, source="/media/../etc"), dict(args, destination="/share"),
                        dict(args, destination="/media"), dict(args, source="/media", empty_root=True)):
                with self.assertRaises(ValueError):
                    self.control.start("restore", bad)
            with self.assertRaises(ValueError):
                self.control.start("plan-restore", dict(args, empty_root=True))
            thread.assert_not_called()
            self.control.start("restore", args)
            thread.return_value.start.assert_called_once_with()

    def test_schedule_once_per_day_even_after_restart_and_clock_change(self):
        save(self.control.engine.settings, dict(self.config, format="files"))
        self.control.engine.config = self.config
        with patch.object(server.Controller, "start") as start:
            self.control.tick(datetime(2026, 10, 25, 0, 59))
            start.assert_not_called()
            self.control.tick(datetime(2026, 10, 25, 1, 0))
            self.control.tick(datetime(2026, 10, 25, 2, 30))
            other = server.Controller(self.data)
            other.tick(datetime(2026, 10, 25, 2, 30, fold=1))
            start.assert_called_once_with("backup", {})
            other.job["running"] = True
            other.tick(datetime(2026, 10, 26, 1, 0))
            self.assertEqual(start.call_count, 1)
            other.job["running"] = False
            other.tick(datetime(2026, 10, 26, 4, 15))
            self.assertEqual(start.call_count, 2)

    def test_schedule_pauses_on_recovered_job(self):
        save(self.control.engine.settings, dict(self.config, format="files"))
        save(self.control.last_job, dict(server.idle(), action="backup", running=True))
        restored = server.Controller(self.data)
        self.assertFalse(restored.engine.config["enabled"])
        self.assertFalse(restored.job["running"])
        with patch.object(restored, "start") as start:
            restored.tick(datetime(2026, 12, 17, 15))
            start.assert_not_called()

    def test_reject_unsafe_input(self):
        for override in (dict(accepted=False), dict(enabled=1), dict(extra=1), dict(reserve_gb=True),
                         dict(reserve_gb=0), dict(schedule="20:60"), dict(schedule="24:00")):
            with self.assertRaises(ValueError):
                validate_settings({**self.config, **override})
        mounts = {"/media/sample": dict(dev=1, writable=False), "/share/dest": dict(dev=1, writable=True)}
        for path in ("/media/sample", "/etc", "/share/dest/../.."):
            with self.assertRaises(RuntimeError):
                validate_pair(mounts, path, "/share/dest")
        self.control.engine.config = self.config
        with self.assertRaises(ValueError):
            self.control.start("restore", {"id": "a" * 32, "destination": "/share/d", "empty_root": "false"})
        self.control.job["running"] = True
        with self.assertRaises(RuntimeError):
            self.control.start("config", self.config)

    def test_active_job_keeps_its_destination_and_running_state(self):
        self.control.job["running"] = True
        with patch.object(self.control.engine, "set_archive") as configure:
            for action in ("prepare", "verify", "local"):
                with self.assertRaisesRegex(RuntimeError, "current operation"):
                    self.control.mount_drive({"target": "/share/dest", "action": action}, archive=True)
            configure.assert_not_called()
        self.assertTrue(self.control.job["running"])
        self.assertFalse(self.control.mounting)

    def test_ingress_and_protected_actions(self):
        app = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        app.control = self.control
        app.control.start = Mock()
        self.enterContext(patch("server.list_mounts", return_value={}))
        threading.Thread(target=app.serve_forever, daemon=True).start()
        self.addCleanup(app.server_close)
        self.addCleanup(app.shutdown)

        def request(path, data=None, token=True):
            connection = http.client.HTTPConnection(*app.server_address, timeout=5)
            headers = {"Content-Type": "application/json"}
            if token:
                headers["X-Restic-UI"] = "1"
            connection.request("POST" if data is not None else "GET", path, data, headers)
            reply = connection.getresponse()
            body = reply.read()
            connection.close()
            return reply.status, body

        self.assertEqual(request("/")[0], 403)
        with patch("server.INGRESS", "127.0.0.1"):
            for path in ("/", "/app.js", "/styles.css", "/wizard.js", "/expander.js", "/drives.js",
                         "/plans.js", "/plan-view.css", "/disk-view.css", "/disk-view.js",
                         "/history-view.css", "/history-view.js", "/operation-view.css", "/operation-view.js",
                         "/dm-sans-latin.woff2", "/dm-sans-latin-ext.woff2"):
                self.assertEqual(request(path)[0], 200)
            self.assertEqual(request("/restic-license")[0], 404)
            self.assertEqual(request("/../data/recovery.key")[0], 404)
            self.assertEqual(request("/api/backup", "{}", False)[0], 403)
            self.assertEqual(request("/api/direct", "{}", False)[0], 403)
            self.assertEqual(request("/api/direct", '{"action":"prepare","target":"/share/test"}')[0], 400)
            self.assertEqual(request("/api/direct", '{"action":"verify","password":"ignored"}')[0], 400)
            self.assertEqual(request("/api/config", "[0]")[0], 400)
            self.assertEqual(request("/api/backup", "0" * 9000)[0], 400)
            self.assertEqual(request("/api/backup", "{}")[0], 200)
            self.control.start.assert_called_once_with("backup", {})
            state = json.loads(request("/api/state")[1])
            self.assertNotIn("restic", state)
            self.assertEqual(state["config"], DEFAULTS)
            self.assertFalse(state["ready"])
            self.assertNotIn("recovery.key", str(state))

    def test_upgrade_waits_for_explicit_consent_and_leaves_schedule_off(self):
        save(self.control.engine.settings, self.config)
        previous = self.control.engine.settings.read_bytes()
        restored = server.Controller(self.data)
        self.assertFalse(restored.engine.file_backup_ready())
        self.assertFalse(restored.engine.config["enabled"])
        for action, payload in (("backup", {}), ("file-mode", {"accepted": 1}),
                                ("file-mode", {}), ("file-mode", {"accepted": True, "extra": 1})):
            with self.assertRaises((ValueError, RuntimeError)):
                restored.start(action, payload)
        self.assertEqual(previous, restored.engine.settings.read_bytes())
        restored.start("file-mode", {"accepted": True})
        confirmed = server.Controller(self.data)
        self.assertTrue(confirmed.engine.file_backup_ready())
        self.assertFalse(confirmed.engine.config["enabled"])
        with self.assertRaises(ValueError):
            confirmed.start("file-mode", {"accepted": True})

    def test_only_exact_current_bulk_review_can_be_approved(self):
        control = self.control
        control.engine.config = self.config
        control.job.update(action="backup", status="error")
        plans = {"/media/source": dict(changed=22, added=0, deleted=0, previous_files=100, changeset="a"*64)}
        with self.assertRaisesRegex(RuntimeError, "confirmation"):
            control.engine._review_changes(plans, None)
        review = control.job["review"]
        for payload in (dict(target=review["target"], changeset="b"*64), dict(changeset=review["changeset"])):
            with self.assertRaisesRegex(ValueError, "plan changed"):
                control.start("backup", payload)
        control.engine._review_changes(plans, review["changeset"])
        plans["/media/source"]["changeset"] = "b" * 64
        with self.assertRaisesRegex(RuntimeError, "confirmation"):
            control.engine._review_changes(plans, review["changeset"])
        self.assertNotEqual(review, control.job["review"])
        with self.assertRaisesRegex(ValueError, "plan changed"):
            control.start("backup", {k: review[k] for k in ("target", "changeset")})

    def test_interrupted_legacy_rotation_is_never_resumed(self):
        base = self.data / "ResticBackup"
        history = base / "history"
        history.mkdir(parents=True)
        marker = history / ("c" * 32 + ".retiring")
        marker.write_bytes(b"legacy data")
        engine = Engine(self.data, Mock())
        engine.config = dict(self.config, target=str(self.data))
        engine._fingerprint = "a" * 64
        engine._files = False
        with patch.object(engine, "_mounts"), patch.object(engine, "_legacy_base", return_value=base):
            self.assertEqual(engine._history(), [])
        self.assertEqual(marker.read_bytes(), b"legacy data")
