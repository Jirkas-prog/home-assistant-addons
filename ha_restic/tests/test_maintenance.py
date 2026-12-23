"""Temporary data, simulated local dates and isolated Supervisor endpoints."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import maintenance
import server


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("storage.sync_dir"))
        self.mounts = self.enterContext(patch("server.list_mounts", return_value={}))
        self.clock = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)
        self.m = maintenance.Maintenance(self.base)

    def test_calendar_claims_independent_and_persistent(self):
        d = self.clock
        self.assertEqual(self.m.next_integrity(d), "2026-12-06T03:00:00")
        self.assertEqual(self.m.due(d, False), "check-smart")
        self.m.claim("check-smart", d)
        self.assertIsNone(self.m.due(d, False))
        self.assertIsNone(self.m.due(d - timedelta(minutes=1), True))
        self.assertEqual(self.m.due(d, True), "test-restore")
        self.m.claim("test-restore", d)
        self.assertIsNone(maintenance.Maintenance(self.base).due(d, True))
        sunday = d + timedelta(days=5)
        self.assertEqual(self.m.due(sunday - timedelta(minutes=1), True), "check-smart")
        self.assertEqual(self.m.due(sunday, True), "quick-check")
        self.m.claim("quick-check", sunday)
        self.assertEqual(self.m.next_integrity(sunday), "2027-01-03T03:00:00")
        self.assertEqual(self.m.due(sunday, True), "check-smart")
        self.assertEqual(self.m.due(datetime(2027, 1, 12, 1), True), "test-restore")
        self.m.configure({k: False for k in maintenance.DEFAULTS})
        self.assertIsNone(self.m.next_integrity(d))
        self.assertIsNone(maintenance.Maintenance(self.base).due(d + timedelta(days=40), True))

    def test_sunday_month_start_runs_both(self):
        now = datetime(2026, 11, 1, 3)
        self.assertEqual(self.m.due(now, True), "test-restore")
        self.m.claim("test-restore", now)
        self.assertEqual(self.m.due(now, True), "quick-check")

    def test_strict_settings(self):
        for config in ({}, dict(maintenance.DEFAULTS, sample=1), dict(maintenance.DEFAULTS, path="/bad")):
            with self.assertRaises(ValueError):
                self.m.configure(config)
        self.assertEqual(self.m.snapshot()["config"], maintenance.DEFAULTS)

    def test_delivery_backoff_and_cancel(self):
        d = self.clock
        self.m.record("backup", "error", d)
        m = maintenance.Maintenance(self.base)
        with patch("maintenance._alert", side_effect=OSError("offline")) as send:
            m.send(d)
            m.send(d)
            send.assert_called_once_with("backup")
        self.assertEqual(m.last["notify"]["status"], "error")
        self.assertEqual(m.pending(d + timedelta(minutes=1)), "backup")
        m.configure(dict(maintenance.DEFAULTS, notify=False))
        self.assertIsNone(maintenance.Maintenance(self.base).pending(d + timedelta(days=1)))

    def test_no_path_or_raw_error_in_czech_notification(self):
        calls = []
        @contextmanager
        def request(method, endpoint, payload=None, *, timeout):
            calls.append((method, endpoint, payload, timeout))
            yield BytesIO(b'{"language":"cs"}')
        with patch("supervisor._request", request):
            self.m.record("backup", "error", self.clock)
            self.m.send(self.clock)
            self.m.send(self.clock)
        self.assertEqual(len(calls), 2)
        method, endpoint, msg, timeout = calls[-1]
        self.assertEqual((method, endpoint), ("POST", "/core/api/services/persistent_notification/create"))
        self.assertEqual(msg["notification_id"], "drive_backup_backup")
        self.assertIn("Záloha", msg["message"])
        self.assertNotIn("/", msg["message"])
        self.assertEqual(self.m.last["notify"]["status"], "ok")

    def test_slot_checks_do_not_preempt_backups_or_review(self):
        c = server.Controller(self.base)
        c.engine.config.update(accepted=True, source="/media/test", target="/share/backup", enabled=False)
        c.last_success = self.clock.isoformat()
        self.mounts.return_value = {"/share/backup": {}}
        self.mounts.reset_mock()
        with patch.object(c, "start") as start:
            c.job["review"] = {"pending": True}
            c.tick(self.clock)
            start.assert_not_called()
            self.mounts.assert_not_called()
            c.job.pop("review")
            c._warm_until = float("inf")
            with patch("server.mounted_paths", return_value={"/share/backup"}):
                c.tick(self.clock)
            start.assert_called_once_with("test-restore", {}, scheduled_at=self.clock)
            c.engine.config["enabled"] = True
            c.tick(self.clock)
            start.assert_called_with("backup", {})
            self.mounts.assert_not_called()

    def test_missing_active_targets_preserve_both_slots_across_restart_and_allow_smart(self):
        now = self.clock + timedelta(days=5)  # Both monthly jobs are due.
        config = dict(accepted=True, enabled=False, jobs=[
            dict(source="/media/data", target="/share/first", enabled=True),
            dict(source="/media/data", target="/share/second", enabled=True),
            dict(source="/media/data", target="/share/paused", enabled=False),
        ])
        self.mounts.return_value = {"/media/data": {}, "/share/paused": {}, "/share/other": {}}
        (self.base / "last-success.json").write_text(json.dumps({"time": self.clock.isoformat()}))
        c = server.Controller(self.base)
        c.engine.config.update(config)
        with patch.object(c, "start") as start, patch.object(c.health, "check", return_value={}) as smart:
            c.tick(now)
            c.tick(now + timedelta(seconds=20))
            start.assert_not_called()
            smart.assert_called_once_with(self.mounts.return_value)
        self.assertEqual(c.maintenance.claims, {"smart": "2026-12-06"})
        self.assertFalse(c.maintenance.outbox)

        restarted = server.Controller(self.base)
        restarted.engine.config.update(config)
        with patch("server.threading.Thread") as thread, patch.object(restarted, "_daily_smart") as daily:
            restarted.tick(now)
            thread.assert_not_called()
            daily.assert_not_called()
            # Reconnecting a drive or restarting is never an implicit read request.
            seen = {"/share/first", "/share/second"}
            with patch("server.mounted_paths", return_value=seen):
                restarted.tick(now)
                thread.assert_not_called()
                with patch.object(restarted.engine, "backup"):
                    restarted._work("backup", {})
                restarted.tick(now)
                thread.return_value.start.assert_called_once_with()
                self.assertEqual(restarted.job["action"], "test-restore")
                with patch.object(restarted.engine, "quick_check", side_effect=RuntimeError("Drive changed")):
                    restarted._work("test-restore", {})
                self.assertIn("test-restore", restarted.maintenance.outbox)
                seen.remove("/share/second")
                restarted.tick(now)
                self.assertNotIn("integrity", restarted.maintenance.claims)
                seen.add("/share/second")
                restarted.tick(now)
                self.assertEqual(restarted.job["action"], "quick-check")
                self.assertEqual(thread.return_value.start.call_count, 2)
                self.assertEqual(maintenance.Maintenance(self.base).claims,
                                 {"smart": "2026-12-06", "sample": "2026-12", "integrity": "2026-12"})

    def test_quick_check_persists_partial_and_full_requires_explicit_request(self):
        c = server.Controller(self.base)
        c.engine.config.update(accepted=True, source="/media/test", target="/share/backup", enabled=False)
        partial = dict(status="partial", archives=1, samples=2, missing=1, bytes=10)
        with patch.object(c.engine, "quick_check", return_value=partial), patch.object(c.engine,"check") as full:
            c._work("quick-check", {})
            self.assertEqual(c.job["status"], "partial")
            self.assertEqual(c.job["quick"], partial)
            self.assertEqual(c.maintenance.last["integrity"]["mode"], "quick")
            self.assertEqual(c.maintenance.last["integrity"]["status"], "partial")
            for data in ({}, {"full": 1}, {"full": True, "unknown": True}):
                with self.assertRaises(ValueError):
                    c.start("check", data)
            with self.assertRaises(ValueError):
                c.start("check", {"full": True}, scheduled_at=self.clock)
            full.assert_not_called()
            with patch("server.threading.Thread") as thread:
                c.start("check", {"full": True})
                self.assertEqual(thread.call_args.kwargs["args"], ("check", {}))

    def test_poll_reuses_history_until_mount_generation_changes(self):
        c = server.Controller(self.base)
        with patch.object(c, "_disk_overview", wraps=c._disk_overview) as status:
            c.state()
            c.state()
            self.assertEqual(status.call_count, 1)
            self.mounts.return_value = {"/share/test": {"mount_id": "2", "dev": 1}}
            c.state()
            self.assertEqual(status.call_count, 2)
            self.mounts.return_value["/share/test"]["mount_id"] = "3"
            c.state()
            self.assertEqual(status.call_count, 3)

    def test_no_monthly_mount_probe_when_not_due(self):
        c = server.Controller(self.base)
        c.engine.config.update(accepted=True, source="/media/test", target="/share/backup", enabled=False)
        c.last_success = self.clock.isoformat()
        c.maintenance.claim("check-smart", self.clock)
        self.mounts.reset_mock()
        c.tick(self.clock - timedelta(minutes=1))
        self.mounts.assert_not_called()

    def test_actual_sample_worker_and_failure_queue(self):
        c = server.Controller(self.base)
        with patch.object(c.engine, "quick_check", return_value={"status":"ok", "files": 3, "bytes": 52, "targets": 1}):
            c._work("test-restore", {})
        self.assertEqual(c.maintenance.last["sample"]["files"], 3)
        self.assertIsNone(c.last_success)
        with patch.object(c.engine, "backup", side_effect=RuntimeError("test source unavailable")):
            c._work("backup", {})
        self.assertIn("backup", c.maintenance.outbox)
        self.assertEqual(c.job["status"], "error")
        self.assertIsNone(c.last_success)
        c._record("check", "ok", target="/share/single")
        self.assertNotIn("integrity", c.maintenance.last)

    def test_rescue_cannot_be_a_success(self):
        c = server.Controller(self.base)
        c.job["action"] = "rescue"
        r = dict(files=2, bytes=42, skipped=6, folder="/share/test/rescue", archive="a.tar")
        with patch.object(c.engine, "rescue", return_value=r, create=True):
            c._work("rescue", dict(target="/share/test", accepted=True))
        self.assertEqual(c.job["status"], "error")
        self.assertIsNone(c.last_success)
        self.assertEqual(c.job["rescue"], r)
        self.assertEqual(maintenance.Maintenance(self.base).rescue["skipped"], 6)
        self.assertIn("rescue", c.maintenance.outbox)

    def test_existing_rescue_neither_wakes_drives_nor_advances_success(self):
        source, target = "/media/test", "/share/backup"
        r = dict(files=2, bytes=42, skipped=6, folder=target + "/Zalohy/Obnova/Zachrana-a",
                 target=target, archive="a.tar")
        # Version 0.13.0 kept only this single last-rescue summary.
        self.m.path.write_text(json.dumps(dict(rescue=r)))
        c = server.Controller(self.base)
        c.engine.config.update(accepted=True, source=source, target=target, enabled=False)
        self.assertIsNone(c.last_success)
        self.assertEqual(c.engine.rescues, {target: [r["folder"]]})
        self.mounts.return_value = {target: {}}
        with patch.object(c, "start") as start, patch.object(c, "_daily_smart"):
            c.tick(self.clock)
            c.tick(self.clock + timedelta(days=5))
            start.assert_not_called()
            self.assertNotIn("sample", c.maintenance.claims)
            self.assertNotIn("integrity", c.maintenance.claims)
        second = dict(r, folder=r["folder"] + "2")
        second.pop("target")
        c._record("rescue", "error", second, target=target)
        restarted = server.Controller(self.base)
        self.assertEqual(restarted.engine.rescues[target], [r["folder"], second["folder"]])
        self.assertIsNone(restarted.last_success)
        restarted.engine.config.update(accepted=True, source=source, target=target + "2", enabled=False)
        with patch.object(restarted, "_daily_smart"), patch.object(restarted, "start") as start:
            restarted.tick(self.clock + timedelta(days=32))
            start.assert_not_called()

    def test_smart_alerts_only_for_measured_problems(self):
        c = server.Controller(self.base)
        with patch.object(c.health, "check", return_value={"system": dict(entity="", status="unknown")}):
            c._work("check-smart", {})
        self.assertEqual(c.maintenance.last["smart"]["status"], "unknown")
        self.assertNotIn("check-smart", c.maintenance.outbox)
        with patch.object(c.health, "check", return_value={"system": dict(entity="sensor.example", status="problem")}):
            c._work("check-smart", {})
        self.assertEqual(c.maintenance.last["smart"]["status"], "problem")
        self.assertIn("check-smart", c.maintenance.outbox)

    def test_smart_job_describes_coverage_across_assigned_physical_drives(self):
        c = server.Controller(self.base)
        target = "/share/backup"
        c.engine.config.update(jobs=[dict(source=s, target=target, enabled=True)
                                     for s in ("/media", "/share", "/media/data")])
        healthy = dict(entity="binary_sensor.disk", status="ok")
        offline = dict(entity="binary_sensor.disk", status="unknown", reason="offline")
        source = {"/media/data": healthy}
        for disks, expected in ((source, "partial"), ({"system": offline}, "unknown"),
                                ({**source, "system": healthy, target: offline}, "partial"),
                                ({**source, "system": healthy, target: healthy}, "ok"),
                                ({target: dict(healthy, status="problem")}, "problem")):
            with self.subTest(expected=expected), patch.object(c.health, "check", return_value=disks):
                c._work("check-smart", {})
                self.assertEqual(c.job["smart"], expected)
                self.assertEqual(c.maintenance.last["smart"]["status"], expected)
                self.assertEqual(c.job["message"] == "SMART check complete", expected == "ok")
        with patch.object(c.health, "check", side_effect=RuntimeError("unavailable")):
            c._work("check-smart", {})
        self.assertEqual(c.job["smart"], "error")

    def test_request_guard(self):
        c = server.Controller(self.base)
        c.engine.config = dict(c.engine.config, accepted=True, source="/media/test", target="/share/backup")
        with patch("server.threading.Thread") as thread, patch.object(c.engine, "target_status", return_value={"/share/backup": "ready"}):
            for action, payload in (("check-smart", {"fake": True}), ("rescue", {"target": "/share/backup"}),
                                    ("rescue", {"target": "/share/backup", "accepted": 1}),
                                    ("rescue", {"target": "/share/foreign", "accepted": True}),
                                    ("test-restore", {"target": "/share/backup"})):
                with self.assertRaises(ValueError):
                    c.start(action, payload)
            thread.assert_not_called()
            c.start("rescue", {"target": "/share/backup", "accepted": True})
            thread.return_value.start.assert_called_once_with()
            self.assertEqual(c.job["target"], "/share/backup")
            self.assertEqual(c.job["sources"], ["/media/test"])
            with self.assertRaises(RuntimeError):
                c.start("test-restore", {})
