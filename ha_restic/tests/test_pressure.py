"""Low-space rotation with real Restic. Run in a fresh container as in test_engine.py."""

import os
from datetime import datetime, timezone
from pathlib import Path
import shutil
import tarfile
import unittest
from unittest.mock import patch


@unittest.skipUnless(
    os.environ.get("HA_RESTIC_INTEGRATION") == "1" and Path("/.dockerenv").is_file(),
    "requires an explicitly enabled, isolated Docker test container",
)
class PressureIntegrationTests(unittest.TestCase):
    def test_low_space_and_damaged_older_archive(self):
        from test_engine import DATA, RESTORE, ROOT, SOURCE, TARGET
        from engine import Engine
        from restic import Restic

        mounts = {}
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            fields, filesystem = line.split(" - ", 1)
            mounts[fields.split()[4]] = filesystem.split()[0]
        for path in (SOURCE, TARGET, RESTORE, DATA):
            self.assertEqual(mounts.get(str(path)), "tmpfs", f"Unsafe test volume: {path}")
            self.assertFalse(any(path.iterdir()), f"Test volume is not empty: {path}")

        class Clock(datetime):
            day = 14

            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, cls.day, 1, tzinfo=timezone.utc).astimezone(tz)

        def fake_supervisor(directory, progress, reserve_bytes, ensure_space=None):
            ensure_space(tarfile.RECORDSIZE)
            dest = directory / f"ha-202612{Clock.day}T010000Z-{Clock.day:08x}.tar"
            with tarfile.open(dest, "x:") as output:
                for name in ("settings.json", "recovery.key"):
                    output.add(DATA / name, arcname=f"data/{name}")
            return dest

        self.enterContext(patch("engine.datetime", Clock))
        self.enterContext(patch("engine.create_archive", fake_supervisor))
        engine = Engine(DATA, print)
        engine.configure({
            "source": str(SOURCE), "target": str(TARGET), "schedule": "01:00",
            "reserve_gb": 1, "enabled": True, "accepted": True,
        })
        sample = SOURCE / "sample.bin"
        sample.write_bytes(b"first")
        engine.backup()
        first, = engine.history()
        first_tar = ROOT / first["archive"]
        self.assertTrue((ROOT / "RECOVERY.txt").read_bytes().strip())
        repo = Restic(ROOT / "repository", ROOT / "recovery.key", print)
        disk_usage = shutil.disk_usage

        def under_pressure(path):
            # Report no free space until we see the actual oldest archive
            # disappear. No space is artificially consumed on the host.
            actual = disk_usage(path)
            if Path(path).is_relative_to(TARGET) and first_tar.exists():
                return actual._replace(free=0, used=actual.total)
            return actual

        Clock.day = 15
        sample.write_bytes(b"second version")

        def too_small(path):
            actual = under_pressure(path)
            if Path(path).is_relative_to(TARGET):
                return actual._replace(total=1_000_000_000, used=1_000_000_000, free=0)
            return actual

        with patch("engine.shutil.disk_usage", too_small):
            with self.assertRaisesRegex(RuntimeError, "exceed the capacity"):
                engine.backup()
        self.assertEqual(engine.history(), [first])
        with patch("engine.shutil.disk_usage", under_pressure):
            with self.assertRaisesRegex(RuntimeError, "Insufficient space"):
                engine.backup()
        self.assertEqual(engine.history(), [first])
        self.assertTrue(first_tar.is_file())
        self.assertEqual(set(repo.snapshots()), {first["snapshot"]})

        # A retry with available space keeps both days. The third day would
        # normally keep all three, so the removal below is caused by pressure.
        engine.backup()
        second, previous = engine.history()
        self.assertEqual(previous, first)
        second_tar = ROOT / second["archive"]
        Clock.day = 16
        payload = os.urandom(128 * 1024)
        sample.write_bytes(payload)
        with patch("engine.shutil.disk_usage", under_pressure):
            engine.backup()
        latest, previous = engine.history()
        self.assertEqual(previous, second)
        self.assertFalse(first_tar.exists())
        self.assertFalse((ROOT / "history" / f"{first['id']}.json").exists())
        self.assertFalse(list((ROOT / "history").glob("*.retiring")))
        self.assertTrue(second_tar.is_file())
        self.assertTrue((ROOT / latest["archive"]).is_file())
        surviving = {second["snapshot"], latest["snapshot"]}
        self.assertEqual(set(repo.snapshots()), surviving)
        engine.check()

        # An incomplete older pair blocks further rotation, while the
        # healthy pair is still visible and usable for a verified restore.
        second_tar.write_bytes(b"truncated")
        issues = []
        self.assertEqual(engine.history(issues=issues), [latest])
        self.assertEqual(len(issues), 1)
        self.assertIn(second["id"], issues[0])
        Clock.day = 17
        with self.assertRaises(RuntimeError):
            engine.backup()
        self.assertEqual(set(repo.snapshots()), surviving)
        self.assertEqual(second_tar.read_bytes(), b"truncated")
        sample.write_bytes(b"no longer the backed-up version")
        restored = engine.restore(latest["id"], destination=str(RESTORE))
        self.assertEqual((restored / sample.name).read_bytes(), payload)
