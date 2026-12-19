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
        self.enterContext(patch("server.subprocess.check_output", return_value="restic 0.20.0 compiled for testing"))
        self.enterContext(patch("storage.sync_dir"))
        self.config = dict(DEFAULTS, enabled=True, accepted=True, source="/media/source", target="/share/dest")
        self.control = server.Controller(self.data)

    def test_schedule_once_per_day_even_after_restart_and_clock_change(self):
        save(self.control.engine.settings, self.config)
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
        save(self.control.engine.settings, self.config)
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
                         "/dm-sans-latin.woff2", "/dm-sans-latin-ext.woff2", "/restic-license"):
                self.assertEqual(request(path)[0], 200)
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
            self.assertEqual(state["config"], DEFAULTS)
            self.assertFalse(state["ready"])
            self.assertNotIn("recovery.key", str(state))

    def test_interrupted_rotation_reconciles_both_outcomes(self):
        from engine import signature
        from storage import atomic
        base = self.data / "root"
        history = base / "history"
        history.mkdir(parents=True)
        engine = Engine(self.data, Mock())
        key = b"9" * 64 + b"\n"
        atomic(engine.key, key)
        repo = Mock()
        engine._guard = Mock()
        row = dict(id="c" * 32, snapshot="a" * 64, time="2026-12-17T01:00:00+00:00",
                   archive="HA/ha-20261217T010000Z-00112233.tar", source="/media/source")
        marker = history / (row["id"] + ".retiring")
        save(marker, dict(row, signature=signature(key, row)))
        repo.snapshots.return_value = {row["snapshot"]: dict(hostname="ha-restic", paths=[row["source"]],
                                                            tags=["ha-restic:" + row["id"]])}
        with patch("engine.sync_dir"):
            engine._resume_rotation(base, repo, {})
            self.assertTrue(marker.with_suffix(".json").exists())
            repo.run.assert_not_called()
            marker.with_suffix(".json").rename(marker)
            repo.snapshots.return_value = {}
            engine._resume_rotation(base, repo, {})
            self.assertFalse(marker.exists())
            self.assertEqual(repo.run.call_args.args[0], "prune")
