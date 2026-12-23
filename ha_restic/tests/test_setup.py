"""Setup validation and migration isolation on fresh Docker tmpfs mounts."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import filelayout
from engine import APP_FOLDER, DEFAULTS, Engine, GB
from storage import read_json, save


class SetupTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data, self.source, self.target = (root / name for name in ("app", "src", "dst"))
        for path in (self.data, self.source, self.target):
            path.mkdir()
        self.base = self.target / filelayout.ROOT
        self.config = dict(DEFAULTS, accepted=True, enabled=True, reserve_gb=1,
                           source=str(self.source), target=str(self.target))
        self.source_info = dict(dev=1, writable=False, total=2 * GB, free=GB)
        self.target_info = dict(dev=2, writable=True, total=3 * GB, free=2 * GB)
        self.mounts = {str(self.source): self.source_info, str(self.target): self.target_info}
        self.enterContext(patch("engine.list_mounts", side_effect=lambda **kw: {
            path: info.copy() for path, info in self.mounts.items()
        }))
        self.enterContext(patch("engine.sync_dir"))
        self.enterContext(patch("storage.sync_dir"))
        self.enterContext(patch("engine.create_archive", side_effect=AssertionError("not a backup")))
        self.engine = Engine(self.data, Mock())

    def test_setup_is_idempotent_and_status_never_invokes_restic(self):
        self.assertEqual(self.engine.setup_status(), "new")
        self.engine.setup(self.config)
        self.engine.setup(self.config)
        self.assertEqual(self.engine.setup_status(), "ready")
        self.assertEqual(Engine(self.data, Mock()).setup_status(), "ready")
        self.assertEqual(self.engine.config, self.config)
        self.assertEqual(self.engine.history(), [])
        self.assertEqual(self.engine.key.read_bytes(), (self.base / "Obnova" / "recovery.key").read_bytes())
        self.assertTrue((self.base / "Obnova" / "Postup.txt").stat().st_size)

    def test_missing_source_wrong_disk_or_unusable_reserve_never_initializes(self):
        for changes in (dict(writable=False), dict(dev=1), dict(total=GB), dict(free=GB)):
            with patch.dict(self.target_info, changes), self.assertRaises((ValueError, RuntimeError)):
                self.engine.setup(self.config)
        with patch("engine.os.scandir", side_effect=PermissionError()), self.assertRaises(PermissionError):
            self.engine.setup(self.config)
        del self.mounts[str(self.source)]
        with self.assertRaises(RuntimeError):
            self.engine.setup(self.config)
        self.assertFalse(any(self.target.iterdir()))
        self.assertFalse(any(self.data.iterdir()))

    def test_legacy_config_needs_setup_and_cannot_create_a_repository(self):
        save(self.engine.settings, self.config)
        old = Engine(self.data, Mock())
        self.assertEqual(old.setup_status(), "pending")
        with self.assertRaises(RuntimeError):
            old.backup()
        self.assertFalse(any(self.target.iterdir()))

    def test_unknown_folder_is_not_replaced(self):
        self.base.mkdir()
        unrelated = self.base / "important.txt"
        unrelated.write_bytes(b"existing data")
        with self.assertRaises((OSError, RuntimeError)):
            self.engine.setup(self.config)
        self.assertEqual(unrelated.read_bytes(), b"existing data")
        self.assertEqual(list(self.base.iterdir()), [unrelated])
        self.assertFalse(any(self.data.iterdir()))

    def test_failed_or_interrupted_initialization_cannot_start_the_schedule(self):
        with patch("filelayout.direct.publish", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.engine.setup(self.config)
        self.assertFalse(any(self.target.iterdir()))
        self.assertFalse(any(self.data.iterdir()))
        self.assertEqual(self.engine.config, DEFAULTS)

        original = filelayout.initialize
        def disconnect_on_publish(*args):
            self.target_info["dev"] = 42
            return original(*args)

        with patch("filelayout.initialize", side_effect=disconnect_on_publish):
            with self.assertRaisesRegex(RuntimeError, "disk changed"):
                self.engine.setup(self.config)
        self.assertFalse(any(self.data.iterdir()))
        self.assertEqual(self.engine.setup_status(), "new")
        self.assertTrue(filelayout.key_path(self.target).is_file())

    def test_failed_reconfiguration_preserves_previous_schedule_and_key(self):
        self.engine.setup(self.config)
        before = self.engine.settings.read_bytes(), self.engine.key.read_bytes()
        with patch("filelayout.identity", side_effect=RuntimeError("unreadable repository")):
            with self.assertRaisesRegex(RuntimeError, "unreadable repository"):
                self.engine.setup(dict(self.config, enabled=False))
        self.assertEqual(before, (self.engine.settings.read_bytes(), self.engine.key.read_bytes()))
        self.assertEqual(self.engine.config, self.config)

    def test_offline_pause_preserves_binding_and_replacement_drive_stays_empty(self):
        self.engine.setup(self.config)
        saved = read_json(self.engine.settings)["repository_sha256"]
        self.base.rename(self.target / "detached")
        self.assertEqual(self.engine.setup_status(), "offline")
        self.engine.set_schedule(False, "03:30", 2)
        self.assertEqual(read_json(self.engine.settings)["repository_sha256"], saved)
        restarted = Engine(self.data, Mock())
        self.assertFalse(restarted.config["enabled"])
        self.assertEqual(restarted.setup_status(), "offline")
        with self.assertRaises((RuntimeError, OSError)):
            restarted.backup()
        with self.assertRaises(RuntimeError):
            restarted.setup(self.config)
        self.assertFalse(self.base.exists())

    def test_replaced_repository_with_same_key_is_rejected(self):
        self.engine.setup(self.config)
        (self.base / "Obnova" / filelayout.IDENTITY).write_bytes(b"{}")
        self.assertEqual(self.engine.setup_status(), "offline")
        with self.assertRaises(RuntimeError):
            self.engine.backup()
        with self.assertRaises(RuntimeError):
            self.engine.setup(self.config)

    def test_import_of_unowned_archives_or_wrong_recovery_key_is_blocked(self):
        self.engine.setup(self.config)
        key = self.engine.key.read_bytes()
        foreign = self.base / "Home_Assistant" / "untracked.tar"
        foreign.write_bytes(b"do not touch")
        self.engine.setup(self.config)
        self.assertEqual(self.engine.history(), [])
        self.assertEqual(foreign.read_bytes(), b"do not touch")
        (self.base / "Obnova" / "recovery.key").write_bytes(b"0" * 64 + b"\n")
        self.assertEqual(self.engine.setup_status(), "offline")
        with self.assertRaisesRegex(RuntimeError, "Invalid file backup signature"):
            self.engine.setup(self.config)
        self.assertEqual(self.engine.key.read_bytes(), key)

    def test_untrusted_manifests_cannot_be_adopted_by_a_new_installation(self):
        self.engine.setup(self.config)
        invalid = self.base / "Obnova" / "Katalog" / ("a" * 32 + ".json")
        invalid.write_text('{"signature": "invalid"}')
        new_data = self.data / "fresh"
        new_data.mkdir()
        recovering = Engine(new_data, Mock())
        with self.assertRaisesRegex(RuntimeError, "Invalid file backup signature"):
            recovering.setup(self.config)
        self.assertFalse(any(new_data.iterdir()))
        self.assertTrue(invalid.exists())


@unittest.skipUnless(
    os.environ.get("HA_RESTIC_INTEGRATION") == "1" and Path("/.dockerenv").is_file(),
    "requires an explicitly enabled, isolated Docker test container",
)
class SetupIntegrationTests(unittest.TestCase):
    def test_setup_verify_reopen_and_preserve_untracked_snapshots(self):
        from test_engine import DATA, RESTORE, SOURCE, TARGET
        ROOT = TARGET / filelayout.ROOT

        mounts = {}
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            fields, filesystem = line.split(" - ", 1)
            mounts[fields.split()[4]] = filesystem.split()[0]
        for path in (SOURCE, TARGET, RESTORE, DATA):
            self.assertEqual(mounts.get(str(path)), "tmpfs", f"Unsafe test volume: {path}")
            self.assertFalse(any(path.iterdir()), f"Test volume is not empty: {path}")

        config = dict(DEFAULTS, source=str(SOURCE), target=str(TARGET), reserve_gb=1,
                      enabled=True, accepted=True)
        engine = Engine(DATA, print)
        with patch("engine.create_archive", side_effect=AssertionError("unexpected HA backup")):
            engine.setup(config)
            first = (ROOT / "Obnova" / filelayout.IDENTITY).read_bytes()
            engine.setup(config)
            self.assertEqual((ROOT / "Obnova" / filelayout.IDENTITY).read_bytes(), first)
            self.assertEqual(engine.setup_status(), "ready")
            self.assertFalse(any((ROOT / "Home_Assistant").iterdir()))
            self.assertFalse((TARGET / APP_FOLDER).exists())
            self.assertEqual(engine.history(), [])

            # Reopen the same disk from a fresh app without a local key.
            fresh = DATA / "fresh"
            fresh.mkdir()
            recovered = Engine(fresh, print)
            recovered.setup(config)
            self.assertEqual(recovered.key.read_bytes(), engine.key.read_bytes())
            self.assertEqual(recovered.setup_status(), "ready")

            # Old objects are never interpreted as file generations.
            legacy = TARGET / APP_FOLDER
            (legacy / "repository" / "snapshots").mkdir(parents=True)
            unpaired = legacy / "repository" / "snapshots" / ("a" * 64)
            unpaired.write_bytes(b"synthetic partial backup")
            engine.setup(dict(config, enabled=False))
            self.assertFalse(engine.config["enabled"])
            issues = []
            self.assertEqual(engine.history(issues=issues), [])
            self.assertEqual(issues, [])
            self.assertEqual(unpaired.read_bytes(), b"synthetic partial backup")
