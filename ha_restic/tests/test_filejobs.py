"""Cross-drive file transactions run only against isolated Linux tmpfs mounts."""
from datetime import datetime, timedelta, timezone
from itertools import count
from pathlib import Path
import errno
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from engine import Engine
from filecopy import FileCopy
import filelayout
from storage import list_mounts
from test_multidisk import A, B, T, job, proposal


@unittest.skipUnless(os.environ.get("HA_RESTIC_INTEGRATION") == "1" and Path("/.dockerenv").is_file(),
                     "requires isolated Docker test mounts")
class FileJobs(unittest.TestCase):
    def test_batch_approval_rollback_and_commit_boundary(self):
        disks = list_mounts()
        mounts = {line.split()[4]: line.split(" - ")[1].split()[0]
                  for line in Path("/proc/self/mountinfo").read_text().splitlines()}
        for disk in (A, B, T, "/data", "/share/replaced"):
            self.assertEqual(mounts.get(disk), "tmpfs")
            self.assertFalse(any(Path(disk).iterdir()))
        days = count()
        archives = []
        reports, reviews, samples = [], [], []

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return (datetime(2026, 11, 1, 12, tzinfo=timezone.utc) + timedelta(days=next(days))).astimezone(tz)

        def export(folder, progress, reserve, ensure_space):
            ensure_space(4096)
            archive = folder / f"ha-20261101T120000Z-{len(archives):08x}.tar"
            archive.write_bytes(b"fixture")
            archives.append(archive)
            return archive

        self.enterContext(patch("engine.datetime", Clock))
        self.enterContext(patch("engine.create_archive", export))
        engine = Engine(Path("/data"), lambda *_: None)
        engine.phase = lambda *args: samples.append(args[-1]) if isinstance(args[-1], tuple) else None
        engine.on_review = reviews.append
        engine.on_read_error = lambda target, report: reports.append((target, report))
        engine.manage(proposal(job(A, T), job(B, T)), {s: disks[s]["dev"] for s in (A, B, T)})
        for index in range(25):
            (Path(A) / f"{index}.txt").write_bytes(b"aaa")
        (Path(B) / "druhý.txt").write_bytes(b"bbb")
        engine.backup()
        self.assertIn(("copy", 78, 78, None, 26, 26), samples)
        first, = engine.history()
        root = Path(T) / "Zalohy" / first["folders"][A]
        current = root / "Aktualni"

        # Neither the UI nor a stale approval can decide what the new scan contains.
        for index in range(20):
            (Path(A) / f"{index}.txt").unlink()
        with self.assertRaisesRegex(RuntimeError, "confirmation"):
            engine.backup()
        self.assertEqual(reviews[-1]["deleted"], 20)
        (Path(A) / "nový.txt").write_bytes(b"new")
        with self.assertRaisesRegex(RuntimeError, "confirmation"):
            engine.backup(T, reviews[-1]["changeset"])
        self.assertNotEqual(reviews[0], reviews[1])
        self.assertEqual(len(archives), 1)
        self.assertEqual(len(list(current.iterdir())), 25)

        # First disk has already applied its changes when the second read fails.
        original = FileCopy.apply
        def unreadable(writer):
            if writer.source == Path(B):
                raise OSError(errno.EIO, "simulated read error", str(Path(B) / "druhý.txt"))
            original(writer)

        with patch.object(FileCopy, "apply", unreadable):
            with self.assertRaisesRegex(RuntimeError, "Incomplete backup"):
                engine.backup(T, reviews[-1]["changeset"])
        self.assertEqual(reports[0][1]["counts"], {"io": 1})
        self.assertEqual(engine.history(), [first])
        self.assertEqual(len(list(current.iterdir())), 25)
        self.assertTrue(archives[-1].is_file())
        self.assertFalse(any((root / "Historie").iterdir()))

        # A failed publication must roll back both sources. A failure right after
        # publication must preserve both of them even if the caller saw an error.
        with patch("filelayout.commit", side_effect=RuntimeError("not published")):
            with self.assertRaisesRegex(RuntimeError, "not published"):
                engine.backup(T, reviews[-1]["changeset"])
        self.assertEqual(engine.history(), [first])
        self.assertEqual(len(list(current.iterdir())), 25)
        commit = filelayout.commit
        def committed(*args):
            commit(*args)
            raise RuntimeError("lost acknowledgement")

        with patch("filelayout.commit", committed):
            with self.assertRaisesRegex(RuntimeError, "lost acknowledgement"):
                engine.backup(T, reviews[-1]["changeset"])
        self.assertEqual(len(list(current.iterdir())), 6)
        self.assertEqual((current / "nový.txt").read_bytes(), b"new")
        self.assertEqual(len(list((root / "Historie").glob("*/Smazane/*.txt"))), 20)
        restarted = Engine(Path("/data"), lambda *_: None)
        self.assertEqual(len(restarted.history()), 2)
        restarted.check()
        out = restarted.restore(first["id"], "/share/replaced", source=A, target=T)
        self.assertEqual(len(list(out.iterdir())), 25)
        self.assertFalse((out / "nový.txt").exists())
        self.assertEqual((out / "0.txt").read_bytes(), b"aaa")
        self.assertTrue(all(archive.is_file() for archive in archives))
        # Verify shared payloads once per physical revision, including older ones.
        (current / "24.txt").write_bytes(b"xxx")
        with self.assertRaisesRegex(RuntimeError, "checksum mismatch"):
            restarted.check()
