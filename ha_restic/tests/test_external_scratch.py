"""File staging belongs to the selected volume, including failed and interrupted work."""
from contextlib import contextmanager
import errno
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import filecopy
from filecopy import FileCopy


@unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
class ExternalScratchTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.base / "source"
        self.root = self.base / "backup"
        self.catalog = self.root / "Katalog"
        self.source.mkdir()
        self.root.mkdir()
        self.payload = self.source / "private.txt"
        self.payload.write_bytes(b"first")
        self.key = b"cd" * 32 + b"\n"
        self.first, self.second = "1" * 32, "2" * 32
        self.backup = self.fresh()

    def fresh(self):
        return FileCopy(self.root, self.source, lambda: None, lambda *_: None, self.key)

    def commit_first(self):
        self.backup.prepare(self.first, "2026-01-01_120000-11111111")
        self.backup.apply()
        self.backup.recover({self.first})
        self.backup.verify(self.first)

    def check_clean(self):
        state = json.loads((self.catalog / "stav.json").read_bytes())["state"]
        self.assertIsNone(state["work"])
        self.assertIsNone(state["retirement"])
        self.assertEqual({p.name for p in self.catalog.iterdir()},
                         {"stav.json", state["active"]["token"] + ".sqlite"})

    def test_scans_atomic_writes_databases_and_staging_use_the_target(self):
        databases, writes, staged = [], [], []
        original_db, original_temp, original_copy = filecopy._db, tempfile.mkstemp, self.backup._copy

        @contextmanager
        def database(path, *args, **kwargs):
            self.assertEqual(path.parent, self.catalog)
            databases.append(path.suffix)
            with original_db(path, *args, **kwargs) as db:
                self.assertEqual(db.execute("PRAGMA temp_store").fetchone()[0], 2)
                yield db

        def temporary(*args, **kwargs):
            self.assertEqual(kwargs.get("dir"), self.catalog)
            fd, name = original_temp(*args, **kwargs)
            writes.append(Path(name))
            return fd, name

        def copy(source, src, dest, dst, *args, **kwargs):
            self.assertEqual(dest.path, self.root)
            stage = self.root / dst
            self.assertEqual(stage.parent.parent, self.catalog)
            self.assertEqual(stage.parent.suffix, ".stage")
            result = original_copy(source, src, dest, dst, *args, **kwargs)
            self.assertEqual(stage.read_bytes(), self.payload.read_bytes())
            staged.append(stage)
            return result

        with patch("filecopy._db", database), patch("storage.tempfile.mkstemp", temporary), \
                patch.object(self.backup, "_copy", copy), \
                patch("subprocess.Popen", side_effect=AssertionError("Unexpected external process")):
            self.commit_first()
            self.payload.write_bytes(b"second")
            self.backup.prepare(self.second, "2026-01-02_120000-22222222")
            self.backup.preflight_read()
            self.backup.apply()
            self.backup.recover({self.first, self.second})
            self.backup.verify(self.second)
            self.backup.retire(self.first, {self.second})
        self.assertIn(".scan", databases)
        self.assertIn(".sqlite", databases)
        self.assertTrue(writes)
        self.assertEqual(len(staged), 2)
        self.assertFalse(any(path.exists() for path in writes + staged))
        self.assertEqual({p.name for p in self.base.iterdir()}, {"source", "backup"})
        self.check_clean()

    def test_failed_staging_has_no_fallback_and_preserves_existing_generation(self):
        self.commit_first()
        self.payload.write_bytes(b"second")
        self.backup.prepare(self.second, "2026-01-02_120000-22222222")
        original = self.backup._copy

        def out_of_space(source, src, dest, dst, *args, **kwargs):
            original(source, src, dest, dst, *args, **kwargs)
            raise OSError(errno.ENOSPC, "simulated full volume", str(self.root / dst))

        with patch.object(self.backup, "_copy", side_effect=out_of_space) as attempt:
            with self.assertRaises(OSError) as exc:
                self.backup.apply()
            self.assertEqual(exc.exception.errno, errno.ENOSPC)
            attempt.assert_called_once()
        restarted = self.fresh()
        restarted.recover({self.first})
        restarted.verify(self.first)
        self.assertEqual((self.root / "Aktualni/private.txt").read_bytes(), b"first")
        self.assertEqual(self.payload.read_bytes(), b"second")
        self.check_clean()

    def test_changed_scan_is_rejected_before_it_can_drive_a_copy(self):
        self.commit_first()
        self.payload.write_bytes(b"next")
        self.backup.prepare(self.second, "2026-01-02_120000-22222222")
        scan, = self.catalog.glob("*.scan")
        with scan.open("ab") as output:
            output.write(b"changed")
        with patch.object(self.backup, "_copy") as attempt:
            with self.assertRaises(RuntimeError):
                self.backup.preflight_read()
            with self.assertRaises(RuntimeError):
                self.backup.apply()
            attempt.assert_not_called()
        self.fresh().recover({self.first})
        self.fresh().verify(self.first)
        self.check_clean()

    def test_disconnected_volume_must_not_recreate_folders_or_touch_replacement(self):
        self.commit_first()
        self.payload.write_bytes(b"new")
        self.backup.prepare(self.second, "2026-01-02_120000-22222222")
        moved = self.base / "disconnected"
        self.root.rename(moved)
        self.backup.guard = lambda: self.fail_guard()
        with self.assertRaisesRegex(RuntimeError, "drive removed"):
            self.backup.apply()
        self.assertFalse(self.root.exists())
        self.root.mkdir()
        foreign = self.root / "foreign"
        foreign.write_bytes(b"untouched")
        with self.assertRaisesRegex(RuntimeError, "drive removed"):
            self.backup.recover({self.first})
        self.assertEqual(list(self.root.iterdir()), [foreign])
        self.assertEqual(foreign.read_bytes(), b"untouched")
        self.root.rename(self.base / "unrelated")
        moved.rename(self.root)
        self.fresh().recover({self.first})
        self.fresh().verify(self.first)
        self.check_clean()

    @staticmethod
    def fail_guard():
        raise RuntimeError("drive removed")
