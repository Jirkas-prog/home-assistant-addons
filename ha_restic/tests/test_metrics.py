"""File-copy and archive metrics from an isolated controller and simulated Supervisor."""
import errno
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

project = Path(__file__).resolve().parents[1]
addon = project if (project / "app/server.py").is_file() else project / "ha_restic"
sys.path.insert(0, str(addon / "app"))
import server
import supervisor
import test_direct
import test_supervisor
from metrics import OperationProgress, PhaseMetrics, PhaseProgress


class FileCounterTests(unittest.TestCase):
    def test_raw_c1_from_a_filename_never_enters_a_terminal(self):
        import threading
        obj = SimpleNamespace(lock=threading.Lock(), job=server.idle())
        with patch("builtins.print") as output:
            server.Controller.log(obj, "Source changed: legacy\u009b2J")
        self.assertEqual(obj.job["message"], r"Source changed: legacy\u009b2J")
        output.assert_called_once_with(obj.job["message"], flush=True)

    def test_readback_of_short_files_keeps_the_speed_window(self):
        samples = []
        with patch("metrics.time.monotonic", return_value=0) as clock:
            progress = OperationProgress(lambda ctx, sample: samples.append(sample))
            progress.start(1000, 101)
            for _ in range(100):
                progress.advance(5)
                progress.readback(5)
                progress.complete()
            self.assertEqual(len(samples), 2)
            progress.advance(500)
            progress.readback(100)
            clock.return_value = 2
            progress.readback(500)
            self.assertEqual(samples[-1], ("rescue_verify", 500, None, None))
            progress.complete()
            self.assertEqual(samples[-1], ("operation", 1000, 1000, None, 101, 101))

    def test_completed_empty_files_are_throttled_until_the_last_confirmation(self):
        samples = []
        progress = PhaseProgress(lambda *args: samples.append(args[-1]))
        with patch("metrics.time.monotonic", return_value=0):
            for count in range(101):
                progress.measure("processed", 0, 0, files_done=count, total_files=100)
            progress.measure("verify", 0, 10)
        self.assertEqual(samples, [("processed", 0, 0, None, 0, 100),
                                   ("processed", 0, 0, None, 100, 100),
                                   ("verify", 0, 10, None)])

    def test_valid_zero_totals_are_distinct_from_unknown_or_invalid_counts(self):
        meter = PhaseMetrics("data", 0)
        self.assertIsNone(meter.snapshot(0)["total_files"])
        meter.record(("copy", 0, 0, None, 0, 0), 1)
        snapshot = meter.snapshot(1)
        self.assertEqual((snapshot["files_done"], snapshot["total_files"]), (0, 0))
        meter.record(("processed", 0, 0, None, 3, 4), 2)
        self.assertEqual(meter.percent(), 75)
        self.assertIsNone(meter.snapshot(2)["eta_seconds"])
        for invalid in [(0, None), (True, 1), (-1, 0), (3, 2), (1.0, 2), ()]:
            with self.subTest(invalid=invalid):
                meter.record(("copy", 10, 12, None, *invalid), 3)
                state = meter.snapshot(3)
                self.assertIsNone(state["files_done"])
                self.assertIsNone(state["total_files"])
                self.assertEqual(state["bytes_done"], 10)

    def test_counts_are_aggregated_across_sources_including_zero_byte_plans(self):
        for first_bytes, second_bytes in ((100, 20), (0, 0)):
            with self.subTest(first_bytes=first_bytes):
                samples = []

                def phase(target, sources, key, status, message, percent, sample):
                    if key == "data" and sample:
                        samples.append(sample)

                class Writer:
                    def __init__(self, size, count):
                        self.size, self.count = size, count

                    def apply(self):
                        self.log.measure("processed", self.size, self.size, files_done=0,
                                         total_files=self.count, force=True)
                        self.log.measure("processed", self.size, self.size, files_done=self.count,
                                         total_files=self.count, force=True)

                state = SimpleNamespace(phase=phase, config={"target": "/share/target"},
                                        _sources=("one", "two"), _guard=lambda _: None,
                                        _archive_options=lambda: {}, log=lambda *_: None)
                plans = {"one": dict(transfer=first_bytes, transfer_files=3, files=1000),
                         "two": dict(transfer=second_bytes, transfer_files=1, files=100)}
                writers = {"one": Writer(first_bytes, 3), "two": Writer(second_bytes, 1)}
                with patch("engine.create_archive", return_value=Path("test.tar")):
                    server.Engine._parallel(state, Path("archives"), 0, None, None, {}, writers, plans)
                size = first_bytes + second_bytes
                self.assertEqual(samples, [("copy", first_bytes, size, None, 0, 4),
                                           ("copy", first_bytes, size, None, 3, 4),
                                           ("copy", size, size, None, 3, 4),
                                           ("copy", size, size, None, 4, 4)])


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = 0
        clock = SimpleNamespace(monotonic=lambda: self.now)
        self.enterContext(patch("server.time", clock))
        self.enterContext(patch("metrics.time", clock))
        self.enterContext(patch("server.list_mounts", return_value={}))
        self.control = server.Controller(self.root)
        self.assertNotIn("restic", self.control.state())
        self.control.job.update(action="backup", running=True, status="running")
        self.control._job_started = 0
        self.engine = self.control.engine
        self.engine._sources = ("/media/source",)
        self.engine._guard = lambda mounts: None

    def job(self):
        return self.control.state()["job"]

    def test_read_errors_are_private_to_current_job_even_for_multiple_targets(self):
        def fail():
            for scan, dest in enumerate(("/share/one", "/share/two")):
                view = self.engine._view(dest, ["/media/source"])
                error = OSError(errno.EIO if scan else errno.EACCES, "fixture", "/media/source/private.jpg")
                with self.assertRaisesRegex(RuntimeError, "Incomplete backup"):
                    view._copy_error(Path("/media/source"), error, bool(scan))
            raise RuntimeError("Incomplete backup. Could not read all source files.")

        with patch.object(self.engine, "backup", side_effect=fail), patch("builtins.print") as console, \
                patch("storage.sync_dir"), patch("server.mounted_paths", return_value=set()):
            self.control._work("backup", {})
        job = self.job()
        self.assertEqual(job["status"], "error")
        self.assertIsNone(self.control.last_success)
        self.assertEqual([r["target"] for r in job["read_errors"]], ["/share/one", "/share/two"])
        self.assertEqual([r["counts"] for r in job["read_errors"]], [{"denied": 1}, {"io": 1}])
        self.assertEqual([r["examples"][0]["during"] for r in job["read_errors"]], ["archival", "scan"])
        self.assertIn("private.jpg", json.dumps(job["read_errors"]))
        with patch("server.mounted_paths", return_value=set()):
            public = self.control.telemetry_state()
        for value in (job["logs"], console.call_args_list, public, self.control.last_job.read_text()):
            self.assertNotIn("private.jpg", str(value))

    def test_file_copy_progress_combines_only_bytes_transferred_across_sources(self):
        fixture = test_supervisor.SupervisorTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.engine.phase = self.control.phase
        self.engine._sources = ("/media/source", "/media/pictures")
        phases = []

        class Writer:
            def __init__(writer, count, ticks):
                writer.count = count
                writer.ticks = ticks

            def apply(writer):
                for self.now, amount in writer.ticks:
                    writer.log.measure("copy", amount, writer.count)
                    phases.append(self.job()["phases"]["data"])

        first, second = self.engine._sources
        writers = {first: Writer(1000, [(1, 100), (4, 400), (10, 1000)]),
                   second: Writer(400, [(12, 200), (14, 400)])}
        plans = {first: dict(transfer=1000, bytes=45000), second: dict(transfer=400, bytes=9000)}
        self.engine._parallel(fixture.directory, 0, None, None, {}, writers, plans)
        self.assertEqual([p["metrics"]["bytes_done"] for p in phases], [100, 400, 1000, 1200, 1400])
        self.assertEqual([p["metrics"]["total_bytes"] for p in phases], [1400] * 5)
        self.assertAlmostEqual(phases[1]["progress"], 400 / 1400 * 100)
        self.assertEqual(phases[1]["metrics"]["bytes_per_second"], 100)
        self.assertEqual(phases[1]["metrics"]["eta_seconds"], 10)
        self.assertEqual(phases[-1]["metrics"]["eta_reason"], "finalizing")
        self.assertLess(phases[-1]["progress"], 100)
        self.now = 100
        job = self.job()
        data = job["phases"]["data"]
        self.assertEqual(job["elapsed_seconds"], 100)
        self.assertEqual(data["metrics"]["elapsed_seconds"], 14)
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["progress"], 100)
        self.assertEqual(data["metrics"]["bytes_done"], 1400)
        self.assertIsNone(data["metrics"]["eta_seconds"])
        self.assertIsNone(job["progress"])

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

    def test_rapid_counters_are_throttled_but_each_final_value_is_visible(self):
        samples = []
        log = PhaseProgress(lambda *args: samples.append(args[-1]))
        log.measure("copy", 10, 100)
        log.measure("copy", 20, 100)
        log.measure("copy", 100, 100)
        log.measure("verify", 0, 80)
        log.measure("verify", 5, 80)
        log.measure("verify", 80, 80)
        self.assertEqual(samples, [("copy", 10, 100, None), ("copy", 100, 100, None),
                                   ("verify", 0, 80, None), ("verify", 80, 80, None)])

    def test_outside_source_errors_cannot_disclose_backup_paths(self):
        report = []
        self.engine.on_read_error = lambda *args: report.append(args)
        outside = OSError(errno.EIO, "fixture", "/share/target/private.bin")
        with self.assertRaisesRegex(RuntimeError, "^Backup disk operation failed\\.$"):
            self.engine._copy_error(Path("/media/source"), outside, False)
        self.assertEqual(report, [])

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
        self.control.phase("one", sources, "data", "running", "Copying files", None)
        self.now = 10
        self.control.phase("one", sources, "data", "running", None, None, ("copy", 300, 200, None))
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

        self.engine.phase = phase
        archive = self.engine._parallel(fixture.directory, 0, None, None, {},
                                           {self.root: SimpleNamespace(apply=backup)})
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
            def apply(writer):
                writer.log.measure("copy", 200, 5000)
                data_started.set()
                if not measured.wait(5):
                    raise TimeoutError("Archive did not report progress")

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
            self.engine._parallel(fixture.final, 0, None, fixture.route, {}, {self.root: Writer()})
        job, = results
        archive = job["phases"]["archive"]["metrics"]
        self.assertEqual(archive["bytes_per_second"], len(fixture.raw) / 5)
        self.assertEqual(archive["eta_reason"], "unknown_total")
        self.assertIsNone(archive["eta_seconds"])
        self.assertIsNone(archive["total_bytes"])
        self.assertEqual(job["phases"]["data"]["metrics"]["bytes_done"], 200)
        self.assertIsNone(job["progress"])
        self.assertNotIn("export-", json.dumps(job))
