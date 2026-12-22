"""A simulated clock and temporary files. No live Supervisor or storage devices."""
from contextlib import contextmanager
import errno
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

project = Path(__file__).resolve().parents[1]
addon = project if (project / "app/rescue.py").is_file() else project / "ha_restic"
sys.path.insert(0, str(addon / "app"))
import rescue
from metrics import PhaseMetrics, PhaseProgress


class RescueMetricsTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        clock = SimpleNamespace(monotonic=lambda: self.now)
        self.enterContext(patch("metrics.time", clock))
        self.enterContext(patch("rescue.time", clock))
        self.events = []
        self.meters = {}

    def phase(self, key, status, message, percent, sample):
        if key not in self.meters:
            self.meters[key] = PhaseMetrics(key, self.now)
        meter = self.meters[key]
        if sample:
            meter.record(sample, self.now)
        self.events.append((key, status, message, meter.snapshot(self.now, status=status)))
        if status != "running":
            del self.meters[key]

    def test_long_readback_has_its_own_rate_without_advancing_copy(self):
        job = rescue.Rescue.__new__(rescue.Rescue)
        job.total, job.in_flight, job.to_copy = 6, 12, 30
        job.files, job.planned_files = 1, 3
        job.data_progress = PhaseProgress(lambda msg, pct, status, sample:
                                          self.phase("data", status, msg, pct, sample))
        job._tick = lambda: setattr(self, "now", self.now + 2)
        job._measure()
        with patch("filecopy._BLOCK", 4):
            job._verify_file(io.BytesIO(b"abcdefgh1234"))
        readings = [m for *_, m in self.events if m["basis"] == "verify"]
        self.assertEqual(readings[-1]["bytes_per_second"], 2)
        self.assertTrue(all(m["eta_seconds"] is None and m["eta_reason"] == "verifying" for m in readings))
        self.assertTrue(all((m["bytes_done"], m["total_bytes"]) == (18, 30) for *_, m in self.events))
        self.assertTrue(all((m["files_done"], m["total_files"]) == (1, 3) for *_, m in self.events))
        self.assertEqual(self.events[-1][-1]["basis"], "copy")

    def test_partial_file_retraction_bypasses_throttle_and_resets_speed(self):
        progress = PhaseProgress(lambda msg, pct, status, sample:
                                 self.phase("data", status, msg, pct, sample))
        progress.measure("copy", 0, 120, files_done=0, total_files=3)
        self.now = 3
        progress.measure("copy", 60, 120, files_done=1, total_files=3)
        self.assertEqual(self.events[-1][-1]["eta_seconds"], 3)
        progress.measure("copy", 30, 50, files_done=1, total_files=2, force=True)
        last = self.events[-1][-1]
        self.assertEqual((last["bytes_done"], last["total_bytes"]), (30, 50))
        self.assertEqual((last["files_done"], last["total_files"]), (1, 2))
        self.assertIsNone(last["bytes_per_second"])
        self.assertIsNone(last["eta_seconds"])

    def test_returning_from_long_verification_is_not_a_stalled_transfer(self):
        meter = PhaseMetrics("data", 0)
        meter.record(("copy", 10, 30, None), 1)
        meter.record(("rescue_verify", 3, None, None), 4)
        meter.record(("rescue_verify", 10, None, None), 35)
        meter.record(("copy", 10, 30, None), 35)
        self.assertEqual(meter.snapshot(35)["eta_reason"], "sampling")
        meter.record(("copy", 0, 0, None), 36)
        self.assertEqual(meter.snapshot(36)["total_bytes"], 0)
        self.assertIsNone(meter.snapshot(36)["eta_seconds"])

    def make_job(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source, self.target = home / "source", home / "rescue"
        self.source.mkdir()
        self.target.mkdir()
        self.job = rescue.Rescue(self.target, [str(self.source)], lambda: None,
                                 lambda *_: self.fail("Unexpected duplicate log"), 0, "ext4", phase=self.phase)
        self.excluded = {str(self.source): set()}
        self.enterContext(patch("rescue._BLOCK", 4))
        original = rescue._Tree.file

        @contextmanager
        def delayed(tree, name, write=False, source=False):
            with original(tree, name, write=write, source=source) as stream:
                if not source:
                    yield stream
                    return

                def read(size):
                    if name == "private-bad" and stream.tell():
                        raise OSError(errno.EIO, "synthetic", name)
                    block = stream.read(size)
                    if block:
                        self.now += 2
                    return block
                yield SimpleNamespace(fileno=stream.fileno, read=read)

        self.enterContext(patch.object(rescue._Tree, "file", delayed))

    def export(self, ensure):
        ensure(40)
        self.job.archive_progress.measure("archive", 0)
        self.now += 10
        path = self.target / "Home_Assistant/fixture.tar"
        path.write_bytes(b"x" * 40)
        self.job.archive_progress.measure("archive", 40)
        return path

    @unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
    def test_scan_export_live_blocks_and_completion_have_separate_counters(self):
        self.make_job()
        (self.source / "empty-folder").mkdir()
        (self.source / "private-good").write_bytes(b"0123456789ab")
        result = self.job.run(self.excluded, self.export)
        self.assertEqual(result["bytes"], 12)
        first = self.events[0][-1]
        self.assertEqual(first["eta_reason"], "scanning")
        self.assertIsNone(first["total_files"])
        self.assertIsNone(first["eta_seconds"])
        archive = next(m for key, _, _, m in self.events
                       if key == "archive" and m["basis"] == "archive" and m["bytes_done"] == 40)
        self.assertEqual(archive["bytes_per_second"], 4)
        self.assertEqual(archive["eta_reason"], "unknown_total")
        self.assertIsNone(archive["files_done"])
        self.assertIsNone(archive["eta_seconds"])
        first_block = next(m for key, _, _, m in self.events if key == "data" and m["bytes_done"] == 4)
        self.assertEqual((first_block["total_bytes"], first_block["bytes_per_second"],
                          first_block["eta_seconds"]), (12, 2, 4))
        self.assertEqual((first_block["files_done"], first_block["total_files"]), (0, 1))
        completed_bytes = next(m for key, _, _, m in self.events if key == "data" and m["bytes_done"] == 12)
        self.assertEqual(completed_bytes["files_done"], 0)
        self.assertEqual(self.events[-1][-1]["files_done"], 1)
        self.assertEqual([k for k, s, *_ in self.events if s == "success"], ["archive", "data"])
        self.assertIsNone(self.events[-1][-1]["eta_seconds"])
        self.assertFalse(self.meters)
        self.assertNotIn("private-good", str(self.events))

    @unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
    def test_failed_partial_read_is_not_reported_as_rescued(self):
        self.make_job()
        (self.source / "private-good").write_bytes(b"abcd")
        (self.source / "private-bad").write_bytes(b"abcdefgh")
        result = self.job.run(self.excluded, self.export)
        self.assertEqual((result["bytes"], result["skipped"]), (4, 1))
        final = self.events[-1][-1]
        self.assertEqual((final["bytes_done"], final["total_bytes"]), (4, 4))
        self.assertEqual((final["files_done"], final["total_files"]), (1, 1))
        self.assertTrue(any(m["total_files"] == 2 for *_, m in self.events))
        self.assertNotIn("private-bad", str(self.events))

    @unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
    def test_only_empty_files_are_counted_and_directories_never_are(self):
        self.make_job()
        (self.source / "folder").mkdir()
        (self.source / "folder/first").touch()
        (self.source / "second").touch()
        (self.source / "link").symlink_to("second")
        result = self.job.run(self.excluded, self.export)
        self.assertEqual((result["files"], result["bytes"], result["skipped"]), (2, 0, 1))
        first = next(m for *_, m in self.events if m["total_files"] is not None)
        self.assertEqual((first["files_done"], first["total_files"]), (0, 2))
        final = self.events[-1][-1]
        self.assertEqual((final["files_done"], final["total_files"]), (2, 2))
        self.assertEqual((final["bytes_done"], final["total_bytes"]), (0, 0))

    @unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
    def test_every_file_skipped_reports_a_known_zero_even_on_failure(self):
        self.make_job()
        (self.source / "private-bad").write_bytes(b"abcdefgh")
        with self.assertRaisesRegex(rescue.RescueError, "No readable files"):
            self.job.run(self.excluded, self.export)
        self.assertEqual(self.events[-1][:2], ("data", "error"))
        final = self.events[-1][-1]
        self.assertEqual((final["files_done"], final["total_files"]), (0, 0))
        self.assertEqual((final["bytes_done"], final["total_bytes"]), (0, 0))

    @unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
    def test_failed_export_closes_active_phase_without_exposing_a_path(self):
        self.make_job()
        (self.source / "private-good").write_bytes(b"abcd")
        def fail(_):
            raise OSError(errno.EIO, "error", "private-archive")
        with self.assertRaises(OSError):
            self.job.run(self.excluded, fail)
        self.assertEqual(self.events[-1][:2], ("archive", "error"))
        self.assertNotIn("private-", str(self.events))
        self.assertFalse(self.meters)
