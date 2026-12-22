"""Estimate one file generation from its signed catalog on an isolated Linux filesystem."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from filecopy import FileCopy
from storage import restore_capacity


@unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
class RestoreSizeTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.base / "source"
        self.root = self.base / "backup"
        self.out = self.base / "restore"
        for path in (self.source, self.root, self.out):
            path.mkdir()
        self.writer = FileCopy(self.root, self.source, lambda: None, lambda *_: None, b"a" * 64 + b"\n")
        self.runs = set()

    def commit(self, number):
        run = f"{number:032x}"
        self.writer.prepare(run, f"2026-01-01_120000-{number:08x}")
        self.writer.apply()
        self.runs.add(run)
        self.writer.recover(self.runs)
        return run

    def test_rounding_directories_and_independent_copies_of_links(self):
        folder = self.source / "nested"
        folder.mkdir()
        (folder / "empty").mkdir()
        (folder / "zero").touch()
        (folder / "first").write_bytes(b"x" * 4097)
        os.link(folder / "first", self.source / "second")
        (self.source / "exact").write_bytes(b"x" * 4096)
        (self.source / "one").write_bytes(b"x")
        run = self.commit(1)
        for block, blocks in ((512, 29), (4096, 8), (8192, 6)):
            with self.subTest(block=block):
                self.assertEqual(self.writer.estimate(run, block),
                                 dict(bytes=12291, allocated=blocks * block, items=7, largest=4097))
        self.writer.restore(run, self.out)
        self.assertFalse((self.out / "second").samefile(self.out / "nested/first"))
        self.assertTrue((self.out / "nested/empty").is_dir())
        self.assertEqual((self.out / "nested/zero").stat().st_size, 0)
        self.assertEqual(sum(p.stat().st_size for p in self.out.rglob("*") if p.is_file()), 12291)

    def test_sparse_file_and_small_files_need_full_portable_allocation(self):
        with (self.source / "sparse").open("xb") as file:
            file.truncate(1024 * 1024 + 1)
        for i in range(128):
            (self.source / f"tiny-{i}").write_bytes(b"x")
        run = self.commit(1)
        estimate = self.writer.estimate(run, 4096)
        self.assertEqual(estimate, dict(bytes=1048705, allocated=(257 + 128) * 4096,
                                       items=129, largest=1048577))
        with patch("storage.shutil.disk_usage") as usage:
            usage.return_value.free = estimate["bytes"]
            capacity = restore_capacity(self.out, estimate)
            self.assertEqual(capacity["reason"], "space")
            self.assertGreater(capacity["required"], estimate["allocated"])
            usage.return_value.free = capacity["required"]
            self.assertTrue(restore_capacity(self.out, estimate)["fits"])

    def test_old_size_survives_change_and_removal_without_source(self):
        changed = self.source / "changed"
        deleted = self.source / "deleted"
        changed.write_bytes(b"old")
        deleted.write_bytes(b"d" * 8193)
        first = self.commit(1)
        changed.write_bytes(b"new contents")
        deleted.unlink()
        (self.source / "new").touch()
        second = self.commit(2)
        self.source.rename(self.base / "unmounted")
        self.assertEqual(self.writer.estimate(first, 4096),
                         dict(bytes=8196, allocated=16384, items=2, largest=8193))
        self.assertEqual(self.writer.estimate(second, 4096),
                         dict(bytes=12, allocated=4096, items=2, largest=12))
        self.writer.restore(first, self.out)
        self.assertEqual((self.out / "changed").read_bytes(), b"old")
        self.assertEqual((self.out / "deleted").read_bytes(), b"d" * 8193)
        self.assertFalse((self.out / "new").exists())
        self.writer.retire(first, {second})
        with self.assertRaises(RuntimeError):
            self.writer.estimate(first, 4096)
        self.assertEqual(self.writer.estimate(second, 4096)["bytes"], 12)

    def test_empty_files_still_require_inodes_and_metadata(self):
        for name in ("a", "b"):
            (self.source / name).touch()
        run = self.commit(1)
        estimate = self.writer.estimate(run, 4096)
        self.assertEqual(estimate, dict(bytes=0, allocated=0, items=2, largest=0))
        with patch("storage.os.statvfs") as stats, patch("storage.shutil.disk_usage") as usage:
            usage.return_value.free = 1024
            stats.return_value.f_files = 100
            stats.return_value.f_favail = 1
            self.assertEqual(restore_capacity(self.out, estimate)["reason"], "inodes")
            stats.return_value.f_favail = 2
            self.assertTrue(restore_capacity(self.out, estimate)["fits"])

    def test_invalid_block_size_never_opens_catalog(self):
        with patch.object(self.writer, "_open") as opened:
            for value in (0, -1, True, 1.5, "4096", None):
                with self.subTest(block=value), self.assertRaises(RuntimeError):
                    self.writer.estimate("a" * 32, value)
            opened.assert_not_called()

    def test_unknown_generation_and_corrupt_catalog_fail_before_restore(self):
        (self.source / "data").write_bytes(b"important")
        run = self.commit(1)
        for invalid in ("", "b" * 32, None, "../other"):
            with self.subTest(run=invalid), self.assertRaises(RuntimeError):
                self.writer.estimate(invalid, 4096)
        db, = (self.root / "Katalog").glob("*.sqlite")
        with db.open("ab") as stream:
            stream.write(b"altered")
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.writer.estimate(run, 4096)
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.writer.restore(run, self.out)
        self.assertFalse(any(self.out.iterdir()))

    def test_size_alone_does_not_authorize_silent_corruption(self):
        (self.source / "payload").write_bytes(b"good")
        run = self.commit(1)
        (self.root / "Aktualni/payload").write_bytes(b"evil")
        self.assertEqual(self.writer.estimate(run, 4096)["bytes"], 4)
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.writer.restore(run, self.out)
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.writer.verify(run)
