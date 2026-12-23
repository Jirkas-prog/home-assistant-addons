"""Exercise sample restores with real catalogs and synthetic, private disks only."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from engine import Engine
import filecopy
from filecopy import FileCopy
import filelayout

A, B = "/media/Photos", "/share/Music"
KEY = b"cd" * 32 + b"\n"


def describe(root):
    """Include inode and write timestamps to catch replacement or silent writes."""
    result = {}
    for path in root.rglob("*"):
        st = path.lstat()
        contents = hashlib.sha256(path.read_bytes()).digest() if path.is_file() else None
        result[path.relative_to(root)] = st.st_ino, st.st_mtime_ns, st.st_ctime_ns, contents
    return result


@unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
class SampleRestoreTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.scratch = self.home / "scratch"
        self.scratch.mkdir()
        self.enterContext(patch.object(filecopy, "_SAMPLE_DIR", self.scratch))
        self.engine = Engine(self.home, lambda *args: None)
        self.engine.key.write_bytes(KEY)
        self.engine.config.update(accepted=True, enabled=False, jobs=[])
        self.mounts = {}
        # The original source mounts are deliberately missing throughout.
        self.enterContext(patch("engine.list_mounts", side_effect=lambda **kw: dict(self.mounts)))
        self.dest = self.disk("first")
        self.index = 0

    def disk(self, name):
        target = self.home / name
        target.mkdir()
        self.engine._bindings[str(target)] = filelayout.initialize(target, KEY)
        self.mounts[str(target)] = dict(writable=True, dev=target.stat().st_dev, mount_id=name)
        return target

    def assign(self, source, target, enabled=True):
        self.engine.config["jobs"].append(dict(source=source, target=str(target), enabled=enabled))

    def pair(self, target, inputs, *, commit=True):
        self.index += 1
        run = uuid4().hex
        base = target / filelayout.ROOT
        folders = filelayout.folders(base, KEY, list(inputs), create=True)
        total = count = 0
        writers = []
        for source, files in inputs.items():
            with tempfile.TemporaryDirectory(dir=self.home) as directory:
                for name, content in files.items():
                    path = Path(directory) / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(content)
                writer = FileCopy(base / folders[source], Path(directory), lambda: None, lambda *a: None, KEY)
                plan = writer.prepare(run, f"2026-01-{self.index:02}_010000-{run[:8]}")
                writer.apply()
                writers.append(writer)
                total += plan["bytes"]
                count += plan["files"]
        archive = f"Home_Assistant/ha-202601{self.index:02}T010000Z-{run[:8]}.tar"
        tar = b"synthetic system backup " + run.encode()
        (base / archive).write_bytes(tar)
        row = dict(id=run, snapshot=run, source=next(iter(inputs)), sources=list(inputs),
                   format="files", folders=folders, files=count, bytes=total, archive=archive,
                   size=len(tar), sha256=hashlib.sha256(tar).hexdigest(),
                   time=f"2026-01-{self.index:02}T01:00:00+00:00")
        if commit:
            filelayout.commit(base, KEY, row)
            for writer in writers:
                writer.recover({run})
        return row

    def watch_temporary_files(self):
        handles = []
        create = tempfile.TemporaryFile

        def tracked(*args, **kwargs):
            self.assertTrue(all(h.closed for h in handles))
            stream = create(*args, **kwargs)
            self.assertEqual(os.fstat(stream.fileno()).st_nlink, 0)
            handles.append(stream)
            return stream

        self.enterContext(patch("filecopy.tempfile.TemporaryFile", tracked))
        return handles

    def test_latest_pair_per_enabled_source_and_target_without_original_media(self):
        other = self.disk("second")
        self.assign(A, self.dest)
        self.assign(B, self.dest)
        self.assign(A, other)
        self.assign(B, other, enabled=False)
        self.assign("/media/Paused", self.disk("paused"), enabled=False)
        self.pair(self.dest, {A: {"photo": b"old"}, B: {"song": b"music"}})
        self.pair(self.dest, {A: {"photo": b"latest", "empty": b""}})
        self.pair(other, {A: {"photo": b"more", "nested/two": b"data"}})
        before = describe(self.home)
        handles = self.watch_temporary_files()
        with patch.object(FileCopy, "recover", side_effect=AssertionError("Unexpected write recovery")):
            result = self.engine.test_restore()
        self.assertEqual(result, dict(files=4, bytes=19, targets=2))
        self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertEqual(len(handles), 4)
        self.assertTrue(all(h.closed for h in handles))
        self.assertEqual(describe(self.home), before)

    def test_latest_signed_pair_uses_history_when_a_candidate_is_uncommitted(self):
        self.assign(A, self.dest)
        self.pair(self.dest, {A: {"photo": b"first"}})
        self.pair(self.dest, {A: {"photo": b"uncommitted"}}, commit=False)
        before = describe(self.home)
        self.assertEqual(self.engine.test_restore(), dict(files=1, bytes=5, targets=1))
        self.assertEqual(describe(self.home), before)

    def test_random_sample_is_distinct_bounded_and_excludes_oversized_files(self):
        self.assign(A, self.dest)
        files = {f"x-{i}": b"small" for i in range(12)}
        files.update(huge=b"a" * 65, empty=b"")
        self.pair(self.dest, {A: files})
        restore = FileCopy._copy
        paths = []

        def observe(writer, tree, path, *args, **kwargs):
            paths.append(path)
            return restore(writer, tree, path, *args, **kwargs)

        with patch("filecopy._SAMPLE_LIMIT", 64), patch("filecopy.secrets.randbelow", return_value=0) as draw, \
                patch.object(FileCopy, "_copy", observe):
            self.assertEqual(self.engine.test_restore(), dict(files=3, bytes=15, targets=1))
        self.assertEqual(draw.call_count, 9)
        self.assertEqual(len(set(paths)), 3)
        self.assertTrue(all(name.startswith("Aktualni/x-") for name in paths))

    def test_no_testable_files_or_insufficient_free_space_never_reports_success(self):
        self.assign(A, self.dest)
        self.pair(self.dest, {A: {"large": b"x" * 65, "empty": b""}})
        with patch("filecopy._SAMPLE_LIMIT", 64), self.assertRaisesRegex(RuntimeError, "No nonempty"):
            self.engine.test_restore()
        space = shutil.disk_usage(self.scratch)
        low = space._replace(free=filecopy._SAMPLE_RESERVE + 1)
        with patch("filecopy.shutil.disk_usage", side_effect=[space, low]), \
                self.assertRaisesRegex(RuntimeError, "temporary space"):
            self.engine.test_restore()
        self.assertFalse(any(self.scratch.iterdir()))

    def test_source_corruption_and_bad_readback_close_every_temporary_handle(self):
        self.assign(A, self.dest)
        self.pair(self.dest, {A: {"photo": b"original"}})
        handles = self.watch_temporary_files()
        access = filecopy._SampleTarget.file

        def damage(target, name, write=False):
            if not write:
                target.stream.seek(0)
                target.stream.write(b"modified")
            return access(target, name, write=write)

        with patch.object(filecopy._SampleTarget, "file", damage), \
                self.assertRaisesRegex(RuntimeError, "Copied file"):
            self.engine.test_restore()
        payload = self.dest / "Zalohy/Photos/Aktualni/photo"
        self.assertEqual(payload.read_bytes(), b"original")
        payload.write_bytes(b"modified")
        with self.assertRaisesRegex(RuntimeError, "Backup file checksum"):
            self.engine.test_restore()
        self.assertEqual(len(handles), 2)
        self.assertTrue(all(h.closed for h in handles))
        self.assertFalse(any(self.scratch.iterdir()))

    def test_signature_and_pairing_are_mandatory_without_fallback_to_older_files(self):
        self.assign(A, self.dest)
        older = self.pair(self.dest, {A: {"photo": b"older"}})
        row = self.pair(self.dest, {A: {"photo": b"latest"}})
        base = self.dest / "Zalohy"
        (base / older["archive"]).unlink()
        self.assertEqual(self.engine.test_restore()["bytes"], 6)
        (base / row["archive"]).write_bytes(b"truncated")
        with self.assertRaisesRegex(RuntimeError, "truncated"):
            self.engine.test_restore()
        manifest = base / "Obnova/Katalog" / f"{row['id']}.json"
        data = json.loads(manifest.read_bytes())
        data["size"] = len(b"truncated")
        manifest.write_text(json.dumps(data))
        with self.assertRaisesRegex(RuntimeError, "signature"):
            self.engine.test_restore()

    def test_full_check_includes_archive_hash_while_sample_checks_only_its_pairing(self):
        self.assign(A, self.dest)
        row = self.pair(self.dest, {A: {"photo": b"good"}})
        self.assertIsNone(self.engine.check())
        archive = self.dest / "Zalohy" / row["archive"]
        archive.write_bytes(b"x" * row["size"])
        self.assertEqual(self.engine.test_restore()["files"], 1)
        with self.assertRaisesRegex(RuntimeError, "Archive verification failed"):
            self.engine.check(target=str(self.dest))

    def test_one_unavailable_target_does_not_skip_the_other_or_return_success(self):
        other = self.disk("second")
        self.assign(A, self.dest)
        self.assign(B, other)
        self.pair(other, {B: {"song": b"ok"}})
        self.mounts.pop(str(self.dest))
        handles = self.watch_temporary_files()
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            self.engine.test_restore()
        self.assertEqual(len(handles), 1)
        self.assertTrue(handles[0].closed)

    def test_idle_empty_and_pending_replacement_guards(self):
        with self.assertRaisesRegex(RuntimeError, "No active"):
            self.engine.test_restore()
        self.assign(A, self.dest)
        with self.assertRaisesRegex(RuntimeError, "No complete backup"):
            self.engine.test_restore()
        self.engine.replacement = {"status": "verified"}
        with self.assertRaisesRegex(RuntimeError, "replacement"):
            self.engine.test_restore()
