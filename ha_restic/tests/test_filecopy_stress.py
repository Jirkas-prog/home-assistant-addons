"""Crash and reference-model tests for ordinary files on private Linux scratch space."""
from contextlib import contextmanager
import errno
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
from filecopy import FileCopy, _Tree


def run_id(n):
    return f"{n:032x}"


def stamp(n):
    return f"2026-12-01_120000-{n:08x}"


def snapshot(folder):
    """Independent model: contents and every empty directory, no catalog reads."""
    return {str(p.relative_to(folder)): p.read_bytes() if p.is_file() else None
            for p in folder.rglob("*")}


# A hard exit bypasses context managers, buffered writes, and Python exception
# recovery. Every child operates only in its test's own temporary directory.
CRASH = r"""
import os
from pathlib import Path
import sys
from filecopy import FileCopy, _Tree

base, stop = Path(sys.argv[1]), sys.argv[2]
writer = FileCopy(base / "WD", base / "source", lambda: None, lambda *args: None, b"k" * 32)
save, move = writer._save, _Tree.move

def journal(state):
    save(state)
    pending = state["retirement"] or state["work"]
    if pending and pending["phase"] == stop:
        os._exit(89)

def transfer(tree, old, new, **options):
    move(tree, old, new, **options)
    if stop == "old-moved" and new.startswith("Historie/"):
        os._exit(89)
    if stop == "new-moved" and old.startswith("Katalog/"):
        os._exit(89)
    if stop == "undo-new" and new.startswith("Katalog/"):
        os._exit(89)
    if stop == "undo-old" and old.startswith("Historie/"):
        os._exit(89)

writer._save = journal
_Tree.move = transfer
first, second = f"{1:032x}", f"{2:032x}"
if stop in ("build", "cleanup"):
    writer.retire(first, {second})
else:
    writer.prepare(second, "2026-12-01_120000-00000002")
    writer.apply()
    writer.recover({first, second} if stop == "commit" else {first})
raise AssertionError("Crash boundary was not reached")
"""


@unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
class FileCopyResilience(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.base / "source"
        self.root = self.base / "WD"
        self.source.mkdir()
        self.root.mkdir()
        self.live = self.root / "Aktualni"
        self.known = set()

    def open(self):
        return FileCopy(self.root, self.source, lambda: None, lambda *args: None, b"k" * 32)

    def put(self, rel, contents):
        path = self.source / rel
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(contents)
        return path

    def save(self, n):
        writer = self.open()
        plan = writer.prepare(run_id(n), stamp(n))
        writer.apply()
        self.known.add(run_id(n))
        self.open().recover(self.known)
        return plan

    def check_restore(self, n, expected):
        with tempfile.TemporaryDirectory(dir=self.base) as out:
            self.open().restore(run_id(n), Path(out))
            self.assertEqual(snapshot(Path(out)), expected)
        estimate = self.open().estimate(run_id(n), 4096)
        self.assertEqual(estimate["items"], len(expected))
        self.assertEqual(estimate["bytes"], sum(len(v) for v in expected.values() if v is not None))

    def crash(self, phase):
        # Use the same module directory whether invoked from the source tree
        # or from an image with /tests and /app mounted separately.
        result = subprocess.run([sys.executable, "-B", "-c", CRASH, str(self.base), phase],
                                env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
                                timeout=30, capture_output=True, text=True)
        self.assertEqual(result.returncode, 89, result.stderr)

    def test_hard_exit_across_publication_rollback_and_rotation(self):
        self.put("a", b"before")
        self.put("dir/sub/old", b"remove")
        self.put("file", b"was a file")
        before = snapshot(self.source)
        self.save(1)
        self.put("a", b"after")
        shutil.rmtree(self.source / "dir")
        self.put("dir", b"now a file")
        (self.source / "file").unlink()
        self.put("file/child", b"new")
        after = snapshot(self.source)
        for phase in ("scan", "prepared", "move", "old-moved", "new", "new-moved",
                      "published", "undo-new", "undo-old", "abort"):
            with self.subTest(phase=phase):
                self.crash(phase)
                for _ in range(2):
                    self.open().recover(self.known)
                self.assertEqual(snapshot(self.live), before)
                self.check_restore(1, before)
                self.assertFalse(any((self.root / "Historie").iterdir()))
                self.assertFalse(any((self.root / "Katalog").glob("*.stage")))
        self.crash("commit")
        self.known.add(run_id(2))
        self.open().recover(self.known)
        self.check_restore(1, before)
        self.check_restore(2, after)
        self.assertEqual(snapshot(self.live), after)
        self.known.remove(run_id(1))
        for phase in ("build", "cleanup"):
            with self.subTest(phase=phase):
                self.crash(phase)
                self.open().recover(self.known)
                self.check_restore(2, after)
        self.open().retire(run_id(1), self.known)
        with self.assertRaises(RuntimeError):
            self.open().verify_catalog(run_id(1))

    def test_recovery_does_not_depend_on_interrupted_writable_database(self):
        self.put("a", b"old")
        self.save(1)
        self.put("a", b"new")
        self.crash("new-moved")
        folder = self.root / "Katalog"
        work = json.loads((folder / "stav.json").read_bytes())["state"]["work"]
        (folder / (work["token"] + ".sqlite")).write_bytes(b"partial database write")
        journal = folder / (work["token"] + ".scan")
        saved = journal.read_bytes()
        journal.write_bytes(b"invalid undo records")
        with self.assertRaisesRegex(RuntimeError, "journal"):
            self.open().recover(self.known)
        self.assertEqual((self.live / "a").read_bytes(), b"new")
        self.assertEqual((self.root / "Historie" / stamp(2) / "Zmenene/a").read_bytes(), b"old")
        journal.write_bytes(saved)
        self.open().recover(self.known)
        self.open().verify(run_id(1))
        self.assertEqual((self.live / "a").read_bytes(), b"old")

    def test_modified_staging_does_not_replace_the_last_healthy_file(self):
        self.put("a", b"old")
        self.save(1)
        self.put("a", b"new")
        writer = self.open()
        writer.prepare(run_id(2), stamp(2))
        prepare = writer._prepare_database

        def tamper(*args):
            prepare(*args)
            staged, = (self.root / "Katalog").glob("*.stage/*")
            timestamp = staged.stat().st_mtime_ns
            staged.unlink()
            staged.write_bytes(b"bad")
            os.utime(staged, ns=(timestamp, timestamp))

        with patch.object(writer, "_prepare_database", tamper), self.assertRaisesRegex(RuntimeError, "Staged"):
            writer.apply()
        self.open().verify(run_id(1))
        self.assertEqual((self.live / "a").read_bytes(), b"old")
        self.assertFalse(any((self.root / "Historie").iterdir()))

    def test_detect_same_size_corruption_with_preserved_mtime_before_rotation(self):
        self.put("a", b"old")
        self.save(1)
        path = self.live / "a"
        timestamp = path.stat().st_mtime_ns
        time.sleep(0.01)
        path.write_bytes(b"bad")
        os.utime(path, ns=(timestamp, timestamp))
        with self.assertRaisesRegex(RuntimeError, "Current file changed"):
            self.open().prepare(run_id(2), stamp(2))
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.open().validate_kept(self.known)

    def test_late_target_write_and_storage_error_are_not_source_failures(self):
        self.put("base", b"stay")
        self.save(1)
        self.put("new", b"new")
        writer = self.open()
        writer.prepare(run_id(2), stamp(2))
        original = _Tree.file

        @contextmanager
        def disk_full(tree, name, *args, **kwargs):
            if tree.path == self.root and kwargs.get("write"):
                raise OSError(errno.ENOSPC, "Destination full")
            with original(tree, name, *args, **kwargs) as stream:
                yield stream

        with patch.object(_Tree, "file", disk_full), self.assertRaises(OSError) as exc:
            writer.apply()
        self.assertEqual(exc.exception.errno, errno.ENOSPC)
        self.assertTrue(Path(exc.exception.filename).is_relative_to(self.root))
        self.open().verify(run_id(1))
        writer.prepare(run_id(2), stamp(2))
        foreign = self.live / "base"
        foreign.write_bytes(b"oops")
        with self.assertRaisesRegex(RuntimeError, "Current file changed"):
            writer.apply()
        self.assertFalse((self.live / "new").exists())
        self.assertEqual(foreign.read_bytes(), b"oops")

    def test_reference_model_across_mixed_changes_aborts_and_retention_gaps(self):
        rng = random.Random(25361)
        models = {}
        self.put("anchor", b"never changes")
        for n in range(1, 25):
            # A slot alternates between absent, a file, an empty directory
            # and nested files. Other slots share revisions across generations.
            for index in rng.sample(range(12), 5):
                name = f"album-{index:02}"
                path = self.source / name
                if path.is_dir():
                    shutil.rmtree(path)
                elif path.exists():
                    path.unlink()
                choice = rng.randrange(5)
                if choice == 1:
                    self.put(name, rng.randbytes(rng.choice((0, 7, 4097, 16384))))
                elif choice == 2:
                    (path / "empty").mkdir(parents=True)
                elif choice >= 3:
                    self.put(name + "/Český/řeka.jpg", rng.randbytes(10))
                    self.put(name + "/tiny", b"")
                    if choice == 4:
                        self.put(name + "/new/deep/x", bytes([n]))
            expected = snapshot(self.source)
            old = snapshot(self.live) if self.live.exists() else {}
            writer = self.open()
            stats = writer.prepare(run_id(n), stamp(n))
            if len(models) >= 6:
                # The current generation must stay available until commit.
                retired = rng.choice(sorted(models)[:-1])
                self.known.remove(run_id(retired))
                writer.validate_kept(self.known)
                writer.retire(run_id(retired), self.known)
                del models[retired]
            if n % 4 == 0:
                writer.apply()
                self.open().recover(self.known)
                self.assertEqual(snapshot(self.live), old)
                writer = self.open()
                retry = writer.prepare(run_id(n), stamp(n))
                self.assertEqual(stats["changeset"], retry["changeset"])
            writer.apply()
            models[n] = expected
            self.known.add(run_id(n))
            self.open().recover(self.known)
            self.assertEqual(snapshot(self.live), expected)
            self.assertEqual(stats["files"], sum(v is not None for v in expected.values()))
            self.assertEqual(stats["previous_files"], sum(v is not None for v in old.values()))
            self.open().validate_kept(self.known, read_data=True)
            selected = rng.choice(sorted(models))
            self.check_restore(selected, models[selected])
        shutil.rmtree(self.source)
        for n, expected in models.items():
            self.check_restore(n, expected)

    def test_many_small_files_reuse_revisions_and_recheck_only_changed_metadata(self):
        for i in range(1200):
            self.put(f"photos-{i // 100:02}/{i:04}.jpg", i.to_bytes(4, "little"))
        initial = self.save(1)
        self.assertEqual(initial["transfer"], 4800)
        writer = self.open()
        with patch.object(writer, "_hash", wraps=writer._hash) as hashing:
            plan = writer.prepare(run_id(2), stamp(2))
            self.assertEqual((plan["unchanged"], plan["transfer"]), (1200, 0))
            writer.apply()
            self.assertFalse(any(c.args[0].startswith("Aktualni/") for c in hashing.call_args_list))
        self.known.add(run_id(2))
        self.open().recover(self.known)
        self.put("photos-00/0001.jpg", b"new")
        (self.source / "photos-04/0456.jpg").unlink()
        changed = self.save(3)
        self.assertEqual((changed["changed"], changed["deleted"], changed["transfer"]), (1, 1, 3))
        self.open().retire(run_id(2), {run_id(1), run_id(3)})
        self.open().verify(run_id(1))
        self.open().verify(run_id(3))
        self.assertEqual(len(list((self.root / "Katalog").glob("*.sqlite"))), 1)
        self.assertEqual(len(list((self.root / "Historie").rglob("*.jpg"))), 2)

    def test_multi_terabyte_inventory_streams_into_target_catalog(self):
        # Exercise 64-bit totals and bounded-memory inventory without allocating
        # multi-terabyte payloads. The optional large run uses 350k metadata rows.
        count = 350_000 if os.environ.get("DRIVE_BACKUP_LARGE_TEST") == "1" else 3500
        size = 3_010_000_000_000 // count

        def walk(tree, excludes):
            for i in range(count):
                yield f"photo-{i:08}.jpg", (1, size, 123, 456, 0o640, str(i + 1))

        writer = self.open()
        with patch.object(_Tree, "walk", walk):
            result = writer.prepare(run_id(1), stamp(1))
        self.assertEqual(result["bytes"], 3_010_000_000_000)
        self.assertEqual(result["files"], count)
        self.assertEqual(result["transfer"], result["bytes"])
        self.assertGreater(result["required"], result["bytes"])
        self.open().recover(set())
        self.assertEqual([p.name for p in (self.root / "Katalog").iterdir()], ["stav.json"])

    def test_missing_staging_before_or_after_publication_restores_old_payload(self):
        self.put("a", b"before")
        self.save(1)
        self.put("a", b"after")
        self.put("new", b"never committed")
        writer = self.open()
        writer.prepare(run_id(2), stamp(2))
        prepare = writer._prepare_database

        def lose_staging(*args):
            prepare(*args)
            stage, = (self.root / "Katalog").glob("*.stage")
            shutil.rmtree(stage)

        with patch.object(writer, "_prepare_database", lose_staging), self.assertRaises(FileNotFoundError):
            writer.apply()
        self.open().recover(self.known)
        self.open().verify(run_id(1))
        self.assertEqual(snapshot(self.live), {"a": b"before"})
        writer.prepare(run_id(2), stamp(2))
        writer.apply()
        stage, = (self.root / "Katalog").glob("*.stage")
        stage.rmdir()
        self.open().recover(self.known)
        self.open().verify(run_id(1))
        self.assertEqual(snapshot(self.live), {"a": b"before"})

    def test_private_catalog_rejects_replaced_parent_and_linked_database(self):
        from filecopy import _db

        actual = self.base / "other-app"
        actual.mkdir()
        catalog = self.root / "Katalog"
        catalog.symlink_to(actual, target_is_directory=True)
        with self.assertRaises(RuntimeError), _db(catalog / "new.sqlite", write=True):
            self.fail("A symlink may not redirect a catalog write")
        self.assertFalse(any(actual.iterdir()))
        catalog.unlink()
        catalog.mkdir()
        other = actual / "unrelated"
        other.write_bytes(b"keep me")
        linked = catalog / "work.sqlite"
        os.link(other, linked)
        with self.assertRaises(RuntimeError), _db(linked, write=True, existing=True):
            self.fail("An unrelated hard link may not become a catalog")
        self.assertEqual(other.read_bytes(), b"keep me")
