"""Admission, reporting and revalidation of explicit metadata repairs."""
import errno
import io
import json
import unittest
from contextlib import nullcontext
from unittest.mock import MagicMock, patch

import deep

ROW = dict(device="/dev/disk/by-id/usb-example-part1", uuid="TEST1", label="Example",
           number="8:1", generation="55", size=4000000000000)
ISSUE = dict(type="issue", path="/photos/example.jpg", kind="sequence", parent=47,
             record=890, expected=4, actual=3, key="ab" * 80)
SUMMARY = dict(type="summary", entries=200, directories=3, errors=1, other_errors=0)


class StreamTests(unittest.TestCase):
    def stream(self, data, status=2):
        process = MagicMock()
        process.__enter__.return_value = process
        process.wait.return_value = status
        process.stdout = io.BytesIO(b"".join(row if isinstance(row, bytes) else
                                           json.dumps(row).encode() + b"\n" for row in data))
        self.updates = []
        with patch("deep.subprocess.Popen", return_value=process) as run:
            result = deep._scan(7, lambda **fields: self.updates.append(fields))
            self.assertEqual(run.call_args.args[0], [deep.CHECKER, "/proc/self/fd/7"])
            self.assertEqual(run.call_args.kwargs["pass_fds"], (7,))
            self.assertNotIn("SUPERVISOR_TOKEN", run.call_args.kwargs["env"])
            return result

    def test_only_all_reciprocal_sequences_produce_a_private_plan(self):
        errors, plan = self.stream([ISSUE, SUMMARY])
        self.assertEqual(errors, 1)
        self.assertEqual(plan, (f"47 890 4 3 {ISSUE['key']}\n".encode(),))
        self.assertNotIn(ISSUE["key"], str(self.updates))
        for change in (dict(key=None), dict(path="/file\ncontrol"), dict(expected=3),
                       dict(kind="unreadable", actual=None), dict(key="zz")):
            self.assertEqual(self.stream([ISSUE | change, SUMMARY]), (1, ()))
        self.assertEqual(self.stream([ISSUE, SUMMARY | dict(errors=2, other_errors=1)]), (2, ()))
        self.assertEqual(self.stream([ISSUE, ISSUE, SUMMARY | dict(errors=2)]), (2, ()))
        self.assertEqual(self.stream([SUMMARY | dict(errors=0)], 0), (0, ()))

    def test_incomplete_or_inconsistent_runs_cannot_report_success(self):
        for rows, code in (([], 0), ([ISSUE], 2), ([SUMMARY], 8), ([ISSUE, SUMMARY], 0),
                ([SUMMARY, ISSUE], 2), ([SUMMARY | dict(directories=0)], 2),
                ([ISSUE | dict(actual=False), SUMMARY], 2), ([b"oops\n"], 2),
                ([b"X" * 67000], 2), ([ISSUE] * 33 + [SUMMARY], 2)):
            with self.subTest(code=code, count=len(rows)), self.assertRaises(ValueError):
                self.stream(rows, code)


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.checks = deep.DeepChecks()
        self.assertIsNone(self.checks.snapshot())
        self.enterContext(patch("deep.inventory", return_value=[ROW]))
        self.probe = self.enterContext(patch("deep.inspect_volume", return_value="clean"))
        self.guard = self.enterContext(patch("deep._exclusive", side_effect=lambda *a: nullcontext(7)))
        self.verify = self.enterContext(patch("deep._verified", return_value=True))
        self.scan = self.enterContext(patch("deep._scan", return_value=(1, (b"example",))))
        self.write = self.enterContext(patch("deep._write_link"))

    def preview(self):
        self.assertTrue(self.checks.begin(ROW, "deep", {}))
        self.assertFalse(self.checks.begin(ROW, "deep", {}))
        self.assertEqual(self.checks.run(ROW, "deep"), "deep_errors")
        self.probe.assert_called_with(ROW, False)
        self.guard.assert_called_with(ROW, False)
        self.write.assert_not_called()
        return dict(token=self.checks.snapshot()["token"], confirmation=ROW["uuid"], backup=True)

    def test_stale_plan_wrong_disk_unconfirmed_or_expired(self):
        data = self.preview()
        for change in (dict(confirmation=""), dict(token="bad"), dict(backup=False), dict(backup=1)):
            self.assertFalse(self.checks.begin(ROW, "repair_links", data | change))
        for field in ("uuid", "size", "device", "generation", "number"):
            self.assertFalse(self.checks.begin(ROW | {field: "other"}, "repair_links", data))
        with patch("deep.time.monotonic", return_value=self.checks.expires):
            self.assertFalse(self.checks.begin(ROW, "repair_links", data))
            self.assertFalse(self.checks.snapshot()["can_repair"])
        self.write.assert_not_called()

    def test_repair_needs_matching_rescan_and_clean_verification(self):
        data = self.preview()
        self.assertTrue(self.checks.begin(ROW, "repair_links", data))
        self.assertNotIn("token", self.checks.snapshot())
        self.scan.side_effect = [(1, (b"example",)), (0, ())]
        self.assertEqual(self.checks.run(ROW, "repair_links"), "links_repaired")
        self.guard.assert_called_with(ROW, True)
        self.write.assert_called_once_with(7, b"example")
        self.assertEqual(self.scan.call_count, 3)
        self.assertFalse(self.checks.begin(ROW, "repair_links", data))

    def test_changed_diagnosis_never_writes(self):
        data = self.preview()
        self.assertTrue(self.checks.begin(ROW, "repair_links", data))
        self.scan.return_value = (1, (b"different",))
        self.assertEqual(self.checks.run(ROW, "repair_links"), "links_changed")
        self.write.assert_not_called()

    def test_changed_partition_between_rescan_and_write(self):
        data = self.preview()
        self.assertTrue(self.checks.begin(ROW, "repair_links", data))
        self.verify.side_effect = [True, False]
        self.assertEqual(self.checks.run(ROW, "repair_links"), "links_changed")
        self.write.assert_not_called()

    def test_unverified_write_is_a_failure(self):
        data = self.preview()
        self.assertTrue(self.checks.begin(ROW, "repair_links", data))
        self.assertEqual(self.checks.run(ROW, "repair_links"), "links_failed")
        self.write.assert_called_once()
        self.assertFalse(self.checks.snapshot()["can_repair"])

    def test_no_scan_of_busy_or_hibernated_disk(self):
        for condition in ("hibernated", "dirty", "in_use", "identity", "mirror_difference"):
            self.probe.return_value = condition
            self.assertTrue(self.checks.begin(ROW, "deep", {}))
            self.assertEqual(self.checks.run(ROW, "deep"), condition)
        self.guard.assert_not_called()
        self.probe.return_value = "clean"
        self.guard.side_effect = OSError(errno.EBUSY, "in use")
        self.assertTrue(self.checks.begin(ROW, "deep", {}))
        self.assertEqual(self.checks.run(ROW, "deep"), "in_use")
        self.scan.assert_not_called()
        self.write.assert_not_called()
