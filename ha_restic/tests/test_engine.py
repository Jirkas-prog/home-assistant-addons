"""Real Restic round trip. Run only in a disposable, offline Docker container.

Mount the project read-only at /project and use it as the working directory.
Set PYTHONPATH=/project/app and HA_RESTIC_INTEGRATION=1. Each of the
four paths below must be its own empty tmpfs. Allow 2 GiB for each /share disk.
"""

import json
import os
from datetime import datetime, timedelta, timezone
from itertools import count
from pathlib import Path
import subprocess
import tarfile
import unittest
from unittest.mock import patch


SOURCE = Path("/media/source")
TARGET = Path("/share/dest")
RESTORE = Path("/share/replaced")
DATA = Path("/data")
ROOT = TARGET / "ResticBackup"


@unittest.skipUnless(
    os.environ.get("HA_RESTIC_INTEGRATION") == "1" and Path("/.dockerenv").is_file(),
    "requires an explicitly enabled, isolated Docker test container",
)
class EngineIntegrationTests(unittest.TestCase):
    def setUp(self):
        mounts = {}
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            fields, filesystem = line.split(" - ", 1)
            mounts[fields.split()[4]] = filesystem.split()[0]
        for path in (SOURCE, TARGET, RESTORE, DATA):
            self.assertEqual(mounts.get(str(path)), "tmpfs", f"Unsafe test volume: {path}")
            self.assertFalse(any(path.iterdir()), f"Test volume is not empty: {path}")

        from engine import Engine

        ticks = count()

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                # Never cross local midnight between the two scheduled runs.
                base = datetime(2026, 12, 17, 1, tzinfo=timezone.utc)
                return (base + timedelta(minutes=next(ticks))).astimezone(tz)

        self.enterContext(patch("engine.datetime", Clock))
        self.engine = Engine(DATA, lambda message, percent=None: None)
        self.archives = []

    def fake_supervisor(self, directory, progress, reserve_bytes, ensure_space=None):
        # Only the Supervisor API is simulated. Standalone archives contain the
        # app's actual persisted files so they can be inspected without Restic.
        index = len(self.archives) + 1
        archive = directory / f"ha-20261217T010000Z-{index:08x}.tar"
        if ensure_space is not None:
            ensure_space(tarfile.RECORDSIZE)
        with tarfile.open(archive, "x:") as output:
            for name in ("settings.json", "recovery.key"):
                output.add(DATA / name, arcname=f"data/{name}")
        self.archives.append(archive)
        return archive

    def snapshots(self):
        # Use the exported key independently of the app's settings and cache.
        completed = subprocess.run(
            [
                "restic", "--no-cache", "--repo", str(ROOT / "repository"),
                "--password-file", str(ROOT / "recovery.key"), "snapshots", "--json",
            ],
            capture_output=True, text=True, timeout=60, check=True,
        )
        return [snapshot["id"] for snapshot in json.loads(completed.stdout)]

    def assert_single_pair(self):
        history = self.engine.history()
        self.assertEqual(len(history), 1)
        pair = history[0]
        archive = self.archives[-1]
        self.assertEqual(archive.parent, ROOT / "HA")
        self.assertTrue(archive.is_file())
        self.assertEqual(Path(pair["archive"]).name, archive.name)
        self.assertTrue((ROOT / "history" / f"{pair['id']}.json").is_file())
        self.assertEqual(self.snapshots(), [pair["snapshot"]])
        return pair

    def test_backup_retention_failure_and_restore(self):
        from restic import Restic
        from storage import list_mounts

        sample = SOURCE / "soubor s mezerami č.1.bin"
        sample.write_bytes(b"first version")
        self.engine.configure({
            "source": str(SOURCE), "target": str(TARGET), "schedule": "01:00",
            "reserve_gb": 1, "enabled": False, "accepted": True,
        })

        with patch("engine.create_archive", self.fake_supervisor):
            self.engine.backup()
            first = self.assert_single_pair()
            self.assertTrue((DATA / "recovery.key").read_bytes().strip())
            self.assertEqual((ROOT / "recovery.key").read_bytes(), (DATA / "recovery.key").read_bytes())
            with tarfile.open(self.archives[0], "r:") as archive:
                for name in ("settings.json", "recovery.key"):
                    self.assertEqual(archive.extractfile(f"data/{name}").read(), (DATA / name).read_bytes())

            # Two successful runs on one day should retain only the newer pair.
            unrelated = ROOT / "HA" / "ha-20260101T000000Z-deadbeef.tar"
            unrelated.write_bytes(b"not tracked by this app")
            payload = bytes(range(256)) * 1024
            sample.write_bytes(payload)
            self.engine.backup()
            latest = self.assert_single_pair()
            self.assertNotEqual(first["id"], latest["id"])
            self.assertNotEqual(first["snapshot"], latest["snapshot"])
            self.assertFalse(self.archives[0].exists())
            self.assertEqual(unrelated.read_bytes(), b"not tracked by this app")
            self.engine.check()

            # Empty input must never replace a good snapshot with an empty one.
            sample.unlink()
            with self.assertRaises((ValueError, RuntimeError)):
                self.engine.backup()
            self.assertEqual(self.assert_single_pair()["id"], latest["id"])

        sample.write_bytes(b"uncommitted source change")
        with patch("engine.create_archive", side_effect=RuntimeError("Supervisor offline")):
            with self.assertRaises(RuntimeError):
                self.engine.backup()
        self.assertEqual(self.assert_single_pair()["id"], latest["id"])

        for missing in (TARGET, SOURCE):
            mounts = list_mounts()
            del mounts[str(missing)]
            with patch("engine.list_mounts", return_value=mounts), patch("engine.create_archive") as create:
                with self.assertRaises(RuntimeError):
                    self.engine.backup()
                create.assert_not_called()
        with self.assertRaises(RuntimeError):
            self.engine.restore(latest["id"], destination=str(TARGET))

        # A restore also works if the source disk is gone. It must leave other files alone.
        mounts = list_mounts()
        del mounts[str(SOURCE)]
        with patch("engine.list_mounts", return_value=mounts):
            restored = self.engine.restore(latest["id"], destination=str(RESTORE))
        self.assertEqual(restored.parent, RESTORE / "restored")
        self.assertEqual((restored / sample.name).read_bytes(), payload)
        self.assertEqual(sample.read_bytes(), b"uncommitted source change")

        # Fail the check just before rotation. Neither of the completed pairs
        # may be removed, even though they fall on the same calendar day.
        run = Restic.run

        def fail_check(repo, command, *args, **kwargs):
            if command == "check":
                raise RuntimeError("Simulated repository check failure")
            return run(repo, command, *args, **kwargs)

        with patch("engine.create_archive", self.fake_supervisor), patch.object(Restic, "run", fail_check):
            with self.assertRaisesRegex(RuntimeError, "Simulated repository check failure"):
                self.engine.backup()
        history = self.engine.history()
        self.assertEqual(len(history), 2)
        self.assertEqual(history[1]["id"], latest["id"])
        self.assertCountEqual(self.snapshots(), [row["snapshot"] for row in history])
        for row in history:
            self.assertTrue((ROOT / row["archive"]).is_file())
