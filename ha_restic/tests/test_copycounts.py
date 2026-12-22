"""Transfer counters on synthetic files, including failed and zero-byte copies."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from filecopy import FileCopy
from metrics import PhaseProgress


@unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
class CopyCountTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = scratch / "source"
        self.target = scratch / "target"
        self.source.mkdir()
        self.target.mkdir()
        self.log = Mock()
        self.writer = FileCopy(self.target, self.source, lambda: None, self.log, b"x" * 32)
        self.committed = set()

    def prepare(self, number):
        self.log.reset_mock()
        self.run_id = f"{number:032x}"
        return self.writer.prepare(self.run_id, f"2026-01-01_120000-{number:08x}")

    def finish(self):
        self.writer.apply()
        self.committed.add(self.run_id)
        self.writer.recover(self.committed)
        self.writer.verify(self.run_id)

    def test_only_new_and_changed_regular_files_count_even_if_empty(self):
        (self.source / "empty directory").mkdir()
        (self.source / "unchanged").write_bytes(b"keep")
        (self.source / "removed").write_bytes(b"delete")
        (self.source / "changed").write_bytes(b"prior")
        first = self.prepare(1)
        self.assertEqual((first["transfer"], first["transfer_files"]), (15, 3))
        self.finish()
        (self.source / "removed").unlink()
        (self.source / "changed").write_bytes(b"")
        (self.source / "new").touch()
        (self.source / "new directory").mkdir()
        second = self.prepare(2)
        self.assertEqual((second["files"], second["bytes"]), (3, 4))
        self.assertEqual((second["transfer_files"], second["transfer"]), (2, 0))
        self.assertEqual([second[k] for k in ("added", "changed", "unchanged", "deleted")], [1, 1, 1, 1])
        self.writer.preflight_read()
        self.log.measure.assert_not_called()
        self.finish()
        self.assertEqual([call.kwargs["files_done"] for call in self.log.measure.call_args_list], [0, 1, 2])
        self.log.measure.assert_called_with("processed", 0, 0, files_done=2, total_files=2, force=True)
        third = self.prepare(3)
        self.assertEqual((third["transfer_files"], third["transfer"]), (0, 0))
        self.finish()
        self.log.measure.assert_called_once_with("processed", 0, 0, files_done=0, total_files=0, force=True)

    def test_final_byte_precedes_verified_file(self):
        (self.source / "data").write_bytes(b"123456")
        self.prepare(1)
        with patch("filecopy._BLOCK", 2):
            self.finish()
        events = self.log.measure.call_args_list
        self.assertEqual([call.args[1] for call in events], [0, 2, 4, 6, 6])
        self.assertTrue(all(call.args[2] == 6 and call.kwargs["total_files"] == 1 for call in events))
        self.assertTrue(all(not call.kwargs["files_done"] and not call.kwargs["force"] for call in events[:-1]))
        self.log.measure.assert_called_with("processed", 6, 6, files_done=1, total_files=1, force=True)

    def test_many_empty_files_publish_the_final_count_without_flooding_the_ui(self):
        samples = []
        self.writer.log = PhaseProgress(lambda *event: samples.append(event[-1]) if event[-1] else None)
        for index in range(100):
            (self.source / str(index)).touch()
        self.prepare(1)
        with patch("metrics.time.monotonic", return_value=10.0):
            self.finish()
        self.assertEqual(samples, [("processed", 0, 0, None, 0, 100),
                                   ("processed", 0, 0, None, 100, 100)])

    def test_failed_readback_never_credits_the_file_or_replaces_the_old_copy(self):
        (self.source / "data").write_bytes(b"safe")
        self.prepare(1)
        self.finish()
        (self.source / "data").write_bytes(b"new")
        self.prepare(2)
        copy = self.writer._copy

        def bad_readback(*args, **kwargs):
            # Only the staged file fails. Catalog hashes stay valid for rollback.
            with patch("filecopy._digest", return_value="0" * 64):
                return copy(*args, **kwargs)

        with patch.object(self.writer, "_copy", bad_readback), self.assertRaisesRegex(RuntimeError, "checksum"):
            self.writer.apply()
        self.log.measure.assert_called_with("processed", 3, 3, files_done=0, total_files=1, force=False)
        self.assertEqual((self.target / "Aktualni/data").read_bytes(), b"safe")
        self.writer.verify(f"{1:032x}")

    def test_failing_metrics_do_not_change_the_copy(self):
        (self.source / "data").write_bytes(b"complete")
        self.prepare(1)
        self.log.measure.side_effect = RuntimeError("offline observer")
        self.finish()
        self.log.measure.assert_called_once()
        self.assertEqual((self.target / "Aktualni/data").read_bytes(), b"complete")
