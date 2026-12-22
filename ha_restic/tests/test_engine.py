"""Real file-copy round trip. Run only in a disposable, offline Docker container.

Mount the project read-only at /project and use it as the working directory.
Set PYTHONPATH=/project/ha_restic/app and HA_RESTIC_INTEGRATION=1. Each of the
four paths below must be its own empty tmpfs. Allow 2 GiB for each /share disk.
"""

import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from itertools import count
from pathlib import Path
import tarfile
import unittest
from unittest.mock import patch


SOURCE = Path("/media/source")
TARGET = Path("/share/dest")
RESTORE = Path("/share/replaced")
DATA = Path("/data")
ROOT = TARGET / "Zalohy"
LEGACY_ROOT = TARGET / "ResticBackup"


def legacy_installation():
    """Write a synthetic 0.9 installation on the checked integration mounts."""
    from storage import list_mounts

    key = b"ab" * 32 + b"\n"
    repo = LEGACY_ROOT / "repository"
    for folder in ("HA", "history", "repository/data/ab", "repository/index", "repository/keys",
                   "repository/locks", "repository/snapshots"):
        (LEGACY_ROOT / folder).mkdir(parents=True)
    (LEGACY_ROOT / "recovery.key").write_bytes(key)
    (LEGACY_ROOT / "RECOVERY.txt").write_text("Original recovery instructions.")
    (DATA / "recovery.key").write_bytes(key)
    # Opaque repository bytes are sufficient. Only config determines identity.
    config = b"opaque 0.9 repository configuration"
    (repo / "config").write_bytes(config)
    fingerprint = hashlib.sha256(config).hexdigest()
    for folder in ("data/ab", "keys", "index", "snapshots"):
        (repo / folder / ("ab" * 32)).write_bytes(b"opaque payload")
    (repo / "snapshots" / ("cd" * 32)).write_bytes(b"partial snapshot")
    settings = dict(source=str(SOURCE), target=str(TARGET), schedule="02:15",
                    accepted=True, enabled=True, reserve_gb=1, repository_sha256=fingerprint,
                    repositories={str(TARGET): fingerprint})
    volume = list_mounts()[str(SOURCE)]["volume"]
    if volume:
        settings["source_volumes"] = {str(SOURCE): volume}
    (DATA / "settings.json").write_text(json.dumps(settings))
    archive = LEGACY_ROOT / "HA/ha-20260102T031500Z-1234abcd.tar"
    with tarfile.open(archive, "x:") as output:
        for name in ("settings.json", "recovery.key"):
            output.add(DATA / name, arcname=f"data/{name}")
    (archive.parent / "ha-20260103T031500Z-5678abcd.tar").write_bytes(b"unpaired archive")
    previous = dict(id="abcdef0123454678a123456789abcdef", time="2026-01-02T03:15:00+00:00",
                    source=str(SOURCE), snapshot="ab" * 32, archive="HA/" + archive.name,
                    size=archive.stat().st_size, sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                    added=1234)
    signature = hmac.new(key, json.dumps(previous, sort_keys=True).encode(), hashlib.sha256).hexdigest()
    record = LEGACY_ROOT / "history" / f"{previous['id']}.json"
    record.write_text(json.dumps(dict(previous, signature=signature)))
    (record.parent / ("e" * 32 + ".json")).write_bytes(b"unfinished record")
    return previous, fingerprint


def legacy_tree():
    """Catch edits, temporary writes, moves and recreation of the old tree."""
    def describe(path):
        st = path.stat()
        return (st.st_ino, st.st_mode, st.st_mtime_ns, st.st_ctime_ns,
                hashlib.sha256(path.read_bytes()).digest() if path.is_file() else None)

    return {p.relative_to(LEGACY_ROOT): describe(p)
            for p in (LEGACY_ROOT, *LEGACY_ROOT.rglob("*"))}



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
        # app's actual persisted files for independent inspection.
        index = len(self.archives) + 1
        archive = directory / f"ha-20261217T010000Z-{index:08x}.tar"
        if ensure_space is not None:
            ensure_space(tarfile.RECORDSIZE)
        with tarfile.open(archive, "x:") as output:
            for name in ("settings.json", "recovery.key"):
                output.add(DATA / name, arcname=f"data/{name}")
        self.archives.append(archive)
        return archive

    def generations(self):
        # Inspect the on-disk catalogs using only the exported key.
        from filecopy import FileCopy
        import filelayout

        key = (ROOT / "Obnova/recovery.key").read_bytes()
        rows = filelayout.records(ROOT, key)
        for row in rows:
            path = ROOT / row["folders"][str(SOURCE)]
            reader = FileCopy(path, SOURCE, lambda: None, print, key)
            reader.verify(row["id"])
        return [row["id"] for row in rows]

    def assert_single_pair(self):
        history = self.engine.history()
        self.assertEqual(len(history), 1)
        pair = history[0]
        archive = self.archives[-1]
        self.assertEqual(archive.parent, ROOT / "Home_Assistant")
        self.assertTrue(archive.is_file())
        self.assertEqual(Path(pair["archive"]).name, archive.name)
        self.assertEqual(pair["format"], "files")
        self.assertEqual(pair["id"], pair["snapshot"])
        self.assertTrue((ROOT / "Obnova/Katalog" / f"{pair['id']}.json").is_file())
        self.assertEqual(self.generations(), [pair["snapshot"]])
        self.assertFalse(LEGACY_ROOT.exists())
        return pair

    def test_backup_retention_failure_and_restore(self):
        from filecopy import FileCopy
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
            self.assertEqual((ROOT / "Obnova/recovery.key").read_bytes(), (DATA / "recovery.key").read_bytes())
            current = ROOT / first["folders"][str(SOURCE)] / "Aktualni" / sample.name
            self.assertEqual(current.read_bytes(), b"first version")
            with tarfile.open(self.archives[0], "r:") as archive:
                for name in ("settings.json", "recovery.key"):
                    self.assertEqual(archive.extractfile(f"data/{name}").read(), (DATA / name).read_bytes())

            # Two successful runs on one day should retain only the newer pair.
            unrelated = ROOT / "Home_Assistant" / "ha-20260101T000000Z-deadbeef.tar"
            unrelated.write_bytes(b"not tracked by this app")
            payload = bytes(range(256)) * 1024
            sample.write_bytes(payload)
            self.engine.backup()
            latest = self.assert_single_pair()
            self.assertNotEqual(first["id"], latest["id"])
            self.assertNotEqual(first["snapshot"], latest["snapshot"])
            self.assertFalse(self.archives[0].exists())
            self.assertEqual(current.read_bytes(), payload)
            self.assertEqual(unrelated.read_bytes(), b"not tracked by this app")
            samples = []
            self.engine.operation = lambda context, sample: samples.append((context, sample))
            self.engine.check()
            checked = len(payload) + self.archives[-1].stat().st_size
            self.assertEqual(samples[-1], (dict(target=str(TARGET), errors=0),
                                           ("operation", checked, checked, None, 2, 2)))

            # Empty input must never replace a good generation.
            sample.unlink()
            with self.assertRaisesRegex(RuntimeError, "Source disk is empty"):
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
        route, final = samples[-1]
        self.assertEqual((route["source"], route["target"], route["destination"]),
                         (str(SOURCE), str(TARGET), str(RESTORE)))
        self.assertGreaterEqual(route["required"], len(payload))
        self.assertEqual(final, ("operation", len(payload), len(payload), None, 1, 1))
        self.assertFalse(any(event[1][0] == "rescue_verify" for event in samples))
        self.assertEqual(restored.parent, RESTORE / "restored")
        self.assertEqual((restored / sample.name).read_bytes(), payload)
        self.assertEqual(sample.read_bytes(), b"uncommitted source change")

        # Fail the check just before rotation. Neither of the completed pairs
        # may be removed, even though they fall on the same calendar day.
        with patch("engine.create_archive", self.fake_supervisor), patch.object(
                FileCopy, "validate_kept", side_effect=RuntimeError("Simulated catalog check failure")):
            with self.assertRaisesRegex(RuntimeError, "Simulated catalog check failure"):
                self.engine.backup()
        history = self.engine.history()
        self.assertEqual(len(history), 2)
        self.assertEqual(history[1]["id"], latest["id"])
        self.assertCountEqual(self.generations(), [row["snapshot"] for row in history])
        restored = self.engine.restore(latest["id"], destination=str(RESTORE))
        self.assertEqual((restored / sample.name).read_bytes(), payload)
        self.assertEqual(current.read_bytes(), b"uncommitted source change")
        for row in history:
            self.assertTrue((ROOT / row["archive"]).is_file())
