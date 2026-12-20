"""Job metrics with synthetic Restic JSON and a local, simulated Supervisor."""
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server
import supervisor
import test_direct
import test_supervisor
from metrics import PhaseMetrics, PhaseProgress
from restic import Restic


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = 0
        clock = SimpleNamespace(monotonic=lambda: self.now)
        self.enterContext(patch("server.time", clock))
        self.enterContext(patch("metrics.time", clock))
        self.enterContext(patch("server.list_mounts", return_value={}))
        self.enterContext(patch("server.subprocess.check_output", return_value="restic 0.20.0"))
        self.control = server.Controller(self.root)
        self.control.job.update(action="backup", running=True, status="running")
        self.control._job_started = 0
        self.engine = self.control.engine
        self.engine._sources = ("/media/source",)
        self.engine._guard = lambda mounts: None

    def job(self):
        return self.control.state()["job"]

    def test_restic_scan_rate_native_eta_and_final_summary(self):
        def report(message, percent, status, sample):
            self.control.phase("target", self.engine._sources, "data", status, message, percent, sample)

        log = PhaseProgress(report)
        log("Backing up the data disk")
        history = []

        def stream():
            for second, done, total, eta in [(3, 300, 300, None), (6, 600, 800, None),
                                             (10, 1000, 4000, 27), (12, 1200, 4000, None)]:
                self.now = second
                event = dict(message_type="status", bytes_done=done, total_bytes=total,
                             percent_done=done / total, current_files=["private-file-name"])
                if eta:
                    event["seconds_remaining"] = eta
                yield json.dumps(event).encode()
                history.append(self.job()["phases"]["data"])
            self.now = 14
            yield json.dumps(dict(message_type="summary", snapshot_id="a" * 64, total_files_processed=5,
                                  total_bytes_processed=4000, data_added_packed=26)).encode()

        repository = self.root / "repository"
        repository.mkdir()
        with patch("restic.subprocess.Popen") as popen:
            process = popen.return_value.__enter__.return_value
            process.stdout = stream()
            process.wait.return_value = 0
            Restic(repository, self.root / "key", log).backup(self.root, "example")
            self.assertNotIn("--verbose=2", popen.call_args.args[0])
        for item in history[:2]:
            self.assertIsNone(item["progress"])
            self.assertIsNone(item["metrics"]["total_bytes"])
            self.assertIsNone(item["metrics"]["eta_seconds"])
            self.assertEqual(item["metrics"]["eta_reason"], "scanning")
            self.assertEqual(item["metrics"]["bytes_per_second"], 100)
        self.assertEqual(history[2]["progress"], 25)
        self.assertEqual(history[2]["metrics"]["eta_seconds"], 27)
        self.assertEqual(history[3]["metrics"]["eta_seconds"], 28)
        log("Data snapshot created", 100, "success")
        self.now = 100
        job = self.job()
        data = job["phases"]["data"]
        self.assertEqual(job["elapsed_seconds"], 100)
        self.assertEqual(data["metrics"]["elapsed_seconds"], 14)
        self.assertEqual(data["metrics"]["bytes_done"], 4000)
        self.assertEqual(data["metrics"]["total_bytes"], 4000)
        self.assertIsNone(data["metrics"]["eta_seconds"])
        self.assertIsNone(job["progress"])
        self.assertNotIn("private-file-name", json.dumps(job))
        self.assertEqual(len(job["logs"]), 2)

    def test_stalled_stream_resets_and_never_promises_completion(self):
        meter = PhaseMetrics("archive", 1)
        meter.record(("copy", 0, 2000, None), 10)
        meter.record(("copy", 200, 2000, None), 11)
        self.assertEqual(meter.snapshot(11)["eta_reason"], "sampling")
        meter.record(("copy", 600, 2000, None), 13)
        self.assertEqual(meter.snapshot(13)["eta_seconds"], 7)
        stalled = meter.snapshot(28)
        self.assertEqual(stalled["bytes_per_second"], 0)
        self.assertEqual(stalled["eta_reason"], "stalled")
        self.assertIsNone(stalled["eta_seconds"])
        meter.record(("verify", 0, 400, None), 29)
        self.assertIsNone(meter.snapshot(29)["bytes_per_second"])
        meter.record(("verify", 400, 400, None), 31)
        self.assertEqual(meter.snapshot(31)["eta_reason"], "finalizing")
        self.assertLess(meter.percent(), 100)
        self.assertEqual(meter.snapshot(31)["elapsed_seconds"], 30)

    def test_bad_restic_counters_and_dry_run_never_establish_a_total(self):
        samples = []
        log = PhaseProgress(lambda *args: samples.append(args[-1]))
        repository = self.root / "repository"
        repository.mkdir()
        repo = Restic(repository, self.root / "key", log)
        with patch("restic.subprocess.Popen") as popen:
            process = popen.return_value.__enter__.return_value
            process.wait.return_value = 0
            process.stdout = [
                json.dumps(dict(message_type="status", **data)).encode() for data in (
                    dict(bytes_done=-1), dict(bytes_done=True), dict(bytes_done="secret"),
                    dict(bytes_done=4, total_bytes=3, seconds_remaining=2**64 - 1),
                    dict(bytes_done=6, total_bytes=300, seconds_remaining=5, error_count=1),
                    dict(bytes_done=7, total_bytes=300, seconds_remaining=True),
                )
            ]
            repo.run("backup")
            self.assertEqual(samples, [("processed", 4, None, None),
                                       ("processed", 6, None, None), ("processed", 7, 300, None)])
            meter = PhaseMetrics("data", 0)
            for sample in samples:
                meter.record(sample, 5)
                self.assertIsNone(meter.snapshot(5)["eta_seconds"])
                self.assertIsNone(meter.percent())
            samples.clear()
            process.stdout = [b'{"message_type":"status","bytes_done":2,"total_bytes":42,"seconds_remaining":12}']
            repo.run("backup", "--dry-run")
            self.assertFalse(samples)

    def test_backup_duration_survives_reload_without_live_timers(self):
        self.control.job["started"] = "2026-12-19T23:59:59+01:00"
        self.now = 145
        with patch.object(self.engine, "backup"), patch("storage.sync_dir"):
            self.control._work("backup", {})
        self.now = 1000
        self.assertEqual(self.job()["elapsed_seconds"], 145)
        restored = server.Controller(self.root)
        self.assertEqual(restored.state()["job"]["elapsed_seconds"], 145)
        self.assertFalse(restored.job["running"])

    def test_bad_totals_and_clock_isolation_between_destinations(self):
        sources = self.engine._sources
        self.control.phase("one", sources, "data", "running", "Restic backup", None)
        self.now = 10
        self.control.phase("one", sources, "data", "running", None, None, ("processed", 300, 200, 999))
        self.assertIsNone(self.job()["phases"]["data"]["metrics"]["eta_seconds"])
        self.control.phase("one", sources, "data", "error", "Read failed", None)
        self.now = 30
        self.assertEqual(self.job()["phases"]["data"]["metrics"]["elapsed_seconds"], 10)
        self.control.phase("two", sources, None, "waiting", "", None)
        self.control.phase("two", sources, "archive", "running", "Starting", None)
        self.now = 34
        job = self.job()
        self.assertEqual(job["elapsed_seconds"], 34)
        self.assertEqual(job["phases"]["archive"]["metrics"]["elapsed_seconds"], 4)
        self.assertEqual(job["phases"]["data"]["status"], "waiting")
        self.assertNotIn("metrics", job["phases"]["data"])

    def test_local_copy_and_verification_have_distinct_totals_before_data(self):
        fixture = test_supervisor.SupervisorTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        samples = []

        def phase(target, sources, key, status, message, percent, sample):
            if sample:
                samples.append(sample)
            self.control.phase(target, sources, key, status, message, percent, sample)

        def backup(*args, **kwargs):
            self.assertEqual(self.job()["phases"]["archive"]["status"], "success")
            return {"snapshot_id": "a" * 64}

        self.engine.phase = phase
        archive, _ = self.engine._parallel(fixture.directory, 0, None, None, {},
                                           SimpleNamespace(backup=backup), [self.root], "run", [])
        size = len(fixture.backup)
        compressed = sum(len(data) for name, data in fixture.parts.items() if name.endswith(".gz"))
        self.assertIn(("copy", size, size, None), samples)
        self.assertIn(("verify", compressed, compressed, None), samples)
        self.assertEqual(archive.read_bytes(), fixture.backup)
        self.assertEqual(self.job()["phases"]["data"]["status"], "success")

    def test_direct_output_tracks_only_our_file_while_data_runs(self):
        fixture = test_direct.DirectTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.enterContext(patch("direct.check_capacity", return_value=12345))
        data_started, measured = Event(), Event()
        results = []

        class Writer:
            def backup(writer, *args, **kwargs):
                writer.log.measure("processed", 200, 5000, 48)
                data_started.set()
                if not measured.wait(5):
                    raise TimeoutError("Archive did not report progress")
                return {"snapshot_id": "a" * 64}

        def api(path, *args, **kwargs):
            if path == "/jobs/info" and not measured.is_set():
                self.assertTrue(data_started.wait(5))
                self.now = 5
                return {"jobs": [dict(uuid="job1", done=False, stage="home_assistant")]}
            return fixture.api(path, *args, **kwargs)

        def observe(seconds):
            results.append(self.job())
            measured.set()

        with patch.object(supervisor, "_api", api), patch.object(supervisor.time, "sleep", observe):
            self.engine._parallel(fixture.final, 0, None, fixture.route, {}, Writer(), [self.root], "run", [])
        job, = results
        archive = job["phases"]["archive"]["metrics"]
        self.assertEqual(archive["bytes_per_second"], len(fixture.raw) / 5)
        self.assertEqual(archive["eta_reason"], "unknown_total")
        self.assertIsNone(archive["eta_seconds"])
        self.assertIsNone(archive["total_bytes"])
        self.assertEqual(job["phases"]["data"]["metrics"]["bytes_done"], 200)
        self.assertIsNone(job["progress"])
        self.assertNotIn("export-", json.dumps(job))
