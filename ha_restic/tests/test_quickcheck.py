"""Synthetic layouts only. No HA, block devices or mounted backup disks."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import filecopy as fc
import filelayout as layout
import quickcheck

KEY = b"cd" * 32 + b"\n"
A, B = "/media/Photos", "/share/Music"
FAILED = r"^Quick check failed\.$"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, *rows):
    path.write_bytes(b"".join(json.dumps(row).encode() + b"\n" for row in rows))


def archive(root):
    path = root / "Home_Assistant/ha-20261222T142021Z-12345678.tar"
    path.parent.mkdir(exist_ok=True)
    with tarfile.open(path, "w") as tar:
        info = tarfile.TarInfo("backup.json")
        info.size = 2
        tar.addfile(info, io.BytesIO(b"{}"))
    return path


@unittest.skipUnless(sys.platform == "linux", "HA OS drive checks require Linux")
class QuickCheckTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        target = self.home / "target"
        target.mkdir()
        layout.initialize(target, KEY)
        self.base = layout.open_layout(target, KEY)
        self.recovery = self.base / "Obnova"
        self.expected = []

    def check(self, sources=(A,), *, restore=False, deadline=None, guard=None):
        return quickcheck.run(self.base, KEY, guard or (lambda: self.base), list(sources), self.expected,
                              time.monotonic() + 15 if deadline is None else deadline, restore=restore)

    def rescue(self, count=1, skipped=0, content=b"sample"):
        root = self.recovery / "Zachrana-2026-12-22_152021-12345678"
        dest = root / "Data" / A.lstrip("/")
        dest.mkdir(parents=True)
        tar = archive(root)
        rows = []
        for i in range(count):
            name = f"sample-{i}.jpg"
            (dest / name).write_bytes(content)
            rows.append(dict(source=A, path=name, bytes=len(content), mtime_ns=1, sha256=sha(content)))
        write(root / "Soubory.jsonl", *rows)
        write(root / "Chyby.jsonl", *(dict(source=A, path=f"skipped-{i}", errno=5, reason="read")
                                       for i in range(skipped)))
        write(root / "Vysledek.json", dict(folder=str(root), type="rescue",
                                          archive=str(tar), archive_sha256=sha(tar.read_bytes()),
                                          files=count, bytes=count * len(content), skipped=skipped))
        self.expected.append(str(root))
        return root

    def normal(self):
        folders = layout.folders(self.base, KEY, [A], create=True)
        src = self.home / "source"
        src.mkdir()
        (src / "example").write_bytes(b"hello")
        dest = self.base / folders[A]
        run = uuid4().hex
        writer = fc.FileCopy(dest, src, lambda: None, lambda *args: None, KEY)
        writer.prepare(run, "2026-12-22_120000-12345678")
        writer.apply()
        tar = archive(self.base)
        row = dict(id=run, snapshot=run, format="files", time="2026-12-22T12:00:00+00:00",
                   source=A, sources=[A], folders=folders, archive=tar.relative_to(self.base).as_posix(),
                   size=tar.stat().st_size, sha256=sha(tar.read_bytes()), bytes=5, files=1)
        layout.commit(self.base, KEY, row)
        writer.recover({run})
        return dest, self.recovery / "Katalog" / (run + ".json"), tar

    def test_normal_and_rescue_no_full_catalog_hash_walk_or_recovery(self):
        dest, manifest, tar = self.normal()
        self.rescue()
        with patch.object(fc._Tree, "walk", side_effect=AssertionError), \
                patch.object(fc.FileCopy, "_hash", side_effect=AssertionError), \
                patch.object(fc.FileCopy, "recover", side_effect=AssertionError), \
                patch.object(layout, "records", side_effect=AssertionError):
            self.assertEqual(self.check(), dict(status="ok", sets=2, archives=2, samples=2, bytes=11,
                                                skipped=0, missing=0, unfinished=0, limited=False))
        payload = dest / "Aktualni/example"
        for path in (payload, manifest, tar, dest / "Katalog/stav.json", next(dest.rglob("*.sqlite"))):
            original = path.read_bytes()
            for value in (None, b"X" * len(original)):
                with self.subTest(path=path, absent=value is None):
                    if value is None:
                        path.unlink()
                    else:
                        path.write_bytes(value)
                    with self.assertRaisesRegex(RuntimeError, FAILED):
                        self.check()
                    path.write_bytes(original)

    def test_unfinished_report_not_opened_skips_and_missing_sources_visible(self):
        self.rescue(skipped=2)
        unfinished = self.recovery / "Zachrana-2026-12-22_152021-abcd1234"
        unfinished.mkdir()
        (unfinished / "Soubory.jsonl").symlink_to(self.home / "absent")
        self.assertEqual(self.check((A, B)), dict(status="partial", sets=1, archives=1, samples=1, bytes=6,
                                                 skipped=2, missing=1, unfinished=1, limited=False))
        self.expected.append(str(unfinished))
        with self.assertRaisesRegex(RuntimeError, FAILED):
            self.check()
        self.expected[-1] += "ffff"
        with self.assertRaisesRegex(RuntimeError, FAILED):
            self.check()

    def test_missing_corrupt_or_redirected_rescue_files_fail(self):
        root = self.rescue()
        sample = next(root.rglob("*.jpg"))
        for path in (root / "Vysledek.json", root / "Soubory.jsonl", root / "Chyby.jsonl",
                     next(root.rglob("*.tar")), sample):
            original = path.read_bytes()
            for value in (None, b"x" * max(1, len(original))):
                with self.subTest(path=path, absent=value is None):
                    if value is None:
                        path.unlink()
                    else:
                        path.write_bytes(value)
                    with self.assertRaisesRegex(RuntimeError, FAILED):
                        self.check()
                    path.write_bytes(original)
        outside = self.home / "outside"
        sample.rename(outside)
        sample.symlink_to(outside)
        with self.assertRaisesRegex(RuntimeError, FAILED):
            self.check()
        sample.unlink()
        os.link(outside, sample)
        with self.assertRaisesRegex(RuntimeError, FAILED):
            self.check()

    def test_read_budget_sparse_archive_huge_listing_and_small_payloads(self):
        root = self.rescue(8, content=b"x" * (256 * 1024))
        listing, report = root / "Soubory.jsonl", root / "Vysledek.json"
        values = json.loads(report.read_bytes())
        write(report, values | dict(files=343000, bytes=343000 * 256 * 1024))
        with listing.open("r+b") as stream:
            stream.truncate(128 * 1024**2)
        with next(root.rglob("*.tar")).open("r+b") as stream:
            stream.truncate(4 * 1024**3)
        reads = []
        pread = os.pread

        def watch(fd, count, offset):
            path = Path(os.readlink(f"/proc/self/fd/{fd}"))
            reads.append((path.suffix, count, offset))
            return pread(fd, count, offset)

        with patch.object(os, "pread", watch):
            result = self.check()
        self.assertEqual((result["status"], result["samples"], result["bytes"]), ("ok", 2, 512 * 1024))
        self.assertEqual([r for r in reads if r[0] == ".jsonl"], [(".jsonl", 16 * 1024, 0)])
        self.assertEqual([r for r in reads if r[0] == ".tar"], [(".tar", 512, 0)])
        self.assertEqual([r for r in reads if r[0] == ".jpg"], [(".jpg", 256 * 1024, 0)] * 2)

    def test_deadline_and_oversize_never_claim_success(self):
        result = self.check(deadline=0, guard=lambda: self.fail("expired before any I/O"))
        self.assertEqual((result["status"], result["limited"], result["samples"]), ("partial", True, 0))
        self.rescue(content=b"x" * (256 * 1024 + 1))
        result = self.check(restore=True, guard=lambda: self.fail("duplicate drive identity read"))
        self.assertEqual((result["status"], result["limited"], result["bytes"]), ("partial", True, 0))
        with patch.object(time, "monotonic", side_effect=[0, 11]), self.assertRaisesRegex(RuntimeError, FAILED):
            self.check(deadline=90, guard=lambda: self.home)

    def test_restore_reads_back_anonymous_scratch_and_leaves_backup_unchanged(self):
        self.rescue(4)
        before = {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in self.base.rglob("*")}
        scratch = tempfile.TemporaryFile
        handles = []

        def temporary(**kw):
            self.assertEqual(kw["dir"], "/tmp")
            self.assertTrue(all(f.closed for f in handles))
            handle = scratch(**kw)
            handles.append(handle)
            return handle

        with patch.object(tempfile, "TemporaryFile", temporary):
            result = self.check(restore=True)
        self.assertEqual((result["status"], result["samples"], result["bytes"]), ("ok", 2, 12))
        self.assertEqual(len(handles), 2)
        self.assertTrue(all(f.closed for f in handles))
        self.assertEqual(before, {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in self.base.rglob("*")})

        class BadScratch:
            def __enter__(self):
                self.handle = scratch(dir="/tmp", buffering=0)
                return self

            def __exit__(self, *exc):
                self.handle.close()

            def __getattr__(self, name):
                return getattr(self.handle, name)

            def read(self, size):
                return b"x" * size

        with patch.object(tempfile, "TemporaryFile", return_value=BadScratch()), \
                self.assertRaisesRegex(RuntimeError, FAILED):
            self.check(restore=True)
