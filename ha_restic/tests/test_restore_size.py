"""Exercise the streaming Restic client without running a binary or accessing a repository."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from restic import Restic, validate_restore


SNAPSHOT = "a" * 64
SELECTED = SNAPSHOT + ":/media/data"


def item(size, path="/test"):
    return dict(message_type="verbose_status", action="restored", item=path, size=size)


def summary(count, size):
    return dict(message_type="summary", total_files=count, files_restored=count,
                total_bytes=size, bytes_restored=size)


class RestoreSizeTests(unittest.TestCase):
    def setUp(self):
        self.log = Mock()
        self.repo = Restic(Path("synthetic"), Path("unused"), self.log)
        self.process = MagicMock()
        self.process.__enter__.return_value = self.process
        self.process.wait.return_value = 0
        mocked = patch("restic.subprocess.Popen", side_effect=self.launch)
        self.addCleanup(mocked.stop)
        self.start = mocked.start()

    def launch(self, cmd, **kwargs):
        self.command = cmd
        if "--dry-run" in cmd:
            self.scratch = Path(cmd[cmd.index("--target") + 1])
            self.assertTrue(self.scratch.is_dir())
            self.assertFalse(any(self.scratch.iterdir()))
        return self.process

    def events(self, *records):
        self.process.stdout = (json.dumps(event).encode() + b"\n" for event in records)

    def test_selected_tree_individual_rounding_and_zero_size_links(self):
        self.events(item(4096, "/hardlink"), item(0, "/another-name"), item(0, "/dir"),
                    dict(message_type="status", percent_done=0.25), item(1), item(4097),
                    summary(5, 8194))
        result = self.repo.estimate_restore(SELECTED, 4096)
        self.assertEqual(result, dict(bytes=8194, allocated=16384, items=5, largest=4097))
        self.assertEqual(self.command, ["restic", "-r", "synthetic", "--json", "restore", SELECTED,
                                      "--dry-run", "--target", str(self.scratch),
                                      "--overwrite", "never", "--verbose=2"])
        self.assertFalse(self.scratch.exists())
        self.log.assert_called_once_with("Restic restore", 25)

    def test_many_small_files_and_one_large_file(self):
        self.events(item(8388608), *(item(1) for _ in range(1000)),
                    item(0), item(0), item(0), summary(1004, 8389608))
        result = self.repo.estimate_restore(SNAPSHOT, 4096)
        self.assertEqual(result, dict(bytes=8389608, allocated=8388608 + 1000 * 4096,
                                      items=1004, largest=8388608))
        self.assertIn(SNAPSHOT, self.command)
        self.log.assert_not_called()

    def test_invalid_allocation_unit_never_invokes_restic(self):
        for value in (0, -1, True, 1.5, "4096", None):
            with self.subTest(block=value), self.assertRaises(RuntimeError):
                self.repo.estimate_restore(SNAPSHOT, value)
        self.start.assert_not_called()

    def test_invalid_size_or_unexpected_item_aborts_stream(self):
        incomplete = item(0)
        del incomplete["size"]
        for record in (incomplete, item(None), item(True), item(-1), item(1.0), item("1"),
                       item(2**64), dict(item(1), action="unchanged"), [], {"message_type": "error"}):
            self.events(record, summary(1, 1))
            with self.subTest(record=record), self.assertRaisesRegex(RuntimeError, "estimate"):
                self.repo.estimate_restore(SELECTED, 4096)
            self.assertFalse(self.scratch.exists())
        self.process.kill.assert_called()

    def test_missing_inconsistent_or_empty_dry_run(self):
        good = summary(1, 1)
        for records in ((), (summary(0, 0),), (item(1),), (item(1), summary(2, 1)),
                        (item(1), summary(1, 2)), (item(1), dict(good, files_skipped=1)),
                        (item(1), good, good), (good, item(1))):
            self.events(*records)
            with self.subTest(records=records), self.assertRaisesRegex(RuntimeError, "estimate"):
                self.repo.estimate_restore(SELECTED, 4096)

    def test_omitted_zero_totals_require_explicitly_zero_sized_items(self):
        data = dict(message_type="summary", total_files=2, files_restored=2)
        self.events(item(0), item(0), data)
        estimate = self.repo.estimate_restore(SELECTED, 4096)
        self.assertEqual(estimate["bytes"], 0)
        validate_restore(data, estimate)
        self.events(item(0), item(1), data)
        with self.assertRaises(RuntimeError):
            self.repo.estimate_restore(SELECTED, 4096)

    def test_malformed_json_and_failed_verification_after_summary(self):
        self.process.stdout = iter([b'{"message_type":'])
        with self.assertRaisesRegex(RuntimeError, "estimate"):
            self.repo.estimate_restore(SELECTED, 4096)
        self.assertFalse(self.scratch.exists())
        self.events(summary(1, 1))
        self.process.wait.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "restore failed"):
            self.repo.run("restore", SELECTED, "--target", "unused", "--verify")


class RestoreValidationTests(unittest.TestCase):
    def test_complete_match_including_empty_files(self):
        for size in (0, 1, 2**40):
            actual = summary(1, size)
            validate_restore(actual, dict(items=1, bytes=size))
            validate_restore(dict(actual, files_skipped=0, bytes_skipped=0, files_deleted=0),
                             dict(items=1, bytes=size))

    def test_invalid_summary_and_estimate(self):
        good = summary(1, 1)
        estimate = dict(items=1, bytes=1)
        for field in good:
            missing = good.copy()
            del missing[field]
            with self.subTest(missing=field), self.assertRaisesRegex(RuntimeError, "incomplete"):
                validate_restore(missing, estimate)
        for field in ("total_bytes", "total_files", "bytes_restored", "files_restored",
                      "files_skipped", "files_deleted", "bytes_skipped"):
            for value in (None, -1, 2, True, 1.0, "1"):
                with self.subTest(field=field, value=value), self.assertRaises(RuntimeError):
                    validate_restore(dict(good, **{field: value}), estimate)
        for invalid in (None, [], {}, dict(good, message_type="status"), dict(good, dry_run=True)):
            with self.subTest(summary=invalid), self.assertRaises(RuntimeError):
                validate_restore(invalid, estimate)
        for invalid in (None, [], {}, dict(items=True, bytes=1), dict(items=1, bytes=2)):
            with self.subTest(estimate=invalid), self.assertRaises(RuntimeError):
                validate_restore(good, invalid)
        with self.assertRaises(RuntimeError):
            validate_restore(summary(0, 0), dict(items=0, bytes=0))
