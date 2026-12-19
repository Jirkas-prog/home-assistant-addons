"""Restic must never select default temporary storage for an app operation."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from restic import Restic


class ExternalScratchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.disk = self.root / "disk"
        self.base = self.disk / "ResticBackup"
        self.path = self.base / "repository"
        self.path.mkdir(parents=True)
        self.repo = Restic(self.path, self.base / "recovery.key", Mock())
        self.locations = []
        self.process = MagicMock()
        self.process.__enter__.return_value = self.process
        self.process.wait.return_value = 0
        self.process.stdout = [b"[]\n"]
        self.errors = self.enterContext(patch("restic.tempfile.TemporaryFile", wraps=tempfile.TemporaryFile))
        self.launch = self.enterContext(patch("restic.subprocess.Popen", side_effect=self.inspect))

    def inspect(self, cmd, *, env, stderr, **kwargs):
        work = Path(env["TMPDIR"])
        self.assertTrue(work.is_absolute() and work.is_dir())
        self.assertTrue(work.is_relative_to(self.disk))
        self.assertFalse(work.is_relative_to(self.base))
        self.assertFalse(work.is_relative_to(self.path))
        self.assertNotIn("SUPERVISOR_TOKEN", env)
        for key in ("TMP", "TEMP", "HOME", "XDG_CACHE_HOME"):
            self.assertEqual(Path(env[key]), work)
        self.assertEqual(Path(self.errors.call_args.kwargs["dir"]), work)
        self.assertFalse(stderr.closed)
        cache = Path(env["RESTIC_CACHE_DIR"])
        self.assertEqual(cache.parent, work)
        cache.mkdir()
        (cache / "item").write_bytes(b"mock cache")
        (work / "pack.tmp").write_bytes(b"mock pack")
        self.locations.append(work)
        if "--dry-run" in cmd and "restore" in cmd:
            dest = Path(cmd[cmd.index("--target") + 1])
            self.assertEqual(dest.parent, self.disk)
            self.assertFalse(any(dest.iterdir()))
            self.locations.append(dest)
        return self.process

    def assert_clean(self):
        self.assertTrue(self.locations)
        self.assertTrue(all(not p.exists() for p in self.locations))
        self.assertTrue(self.launch.call_args.kwargs["stderr"].closed)

    def test_backup_check_prune_and_restore_ignore_default_temp_and_home(self):
        with patch.dict(os.environ, {"HOME": str(self.root), "TMPDIR": str(self.root),
                                     "SUPERVISOR_TOKEN": "fixture"}):
            for command in ("snapshots", "backup", "check", "prune", "restore"):
                self.repo.run(command, cwd=self.root)
                self.assert_clean()
        self.assertEqual(len(set(self.locations)), 5)
        self.assertEqual(list(self.disk.iterdir()), [self.base])

    def test_initialization_in_external_staging_keeps_repository_empty(self):
        staged = self.disk / ".ha-restic-staging" / "repository"
        staged.mkdir(parents=True)
        repo = Restic(staged, staged.parent / "recovery.key", Mock())
        self.process.stdout = [json.dumps({"message_type": "initialized", "id": "a" * 64}).encode()]
        repo.initialize()
        self.assert_clean()
        self.assertEqual(list(staged.parent.iterdir()), [staged])

    def test_restore_dry_run_uses_separate_empty_workspace(self):
        self.process.stdout = [b'{"message_type":"verbose_status","action":"restored","size":1}',
                               b'{"message_type":"summary","total_files":1,"files_restored":1,'
                               b'"total_bytes":1,"bytes_restored":1}']
        self.assertEqual(self.repo.estimate_restore("a" * 64, 4096)["bytes"], 1)
        self.assertEqual(len(set(self.locations)), 2)
        self.assert_clean()

    def test_cli_failure_still_removes_cache_and_stderr(self):
        self.process.wait.return_value = 3
        with self.assertRaisesRegex(RuntimeError, "Incomplete backup"):
            self.repo.run("backup")
        self.assert_clean()

    def test_unwritable_volume_has_no_fallback(self):
        with patch("restic.tempfile.TemporaryDirectory", side_effect=PermissionError) as create:
            with self.assertRaises(PermissionError):
                self.repo.run("check")
        self.assertEqual(create.call_count, 1)
        self.assertEqual(create.call_args.kwargs["dir"], self.disk)
        self.launch.assert_not_called()

    def test_removed_volume_must_not_recreate_repository_or_write_elsewhere(self):
        self.disk.rename(self.root / "detached")
        self.disk.mkdir()
        with self.assertRaises(OSError):
            self.repo.run("backup")
        self.assertFalse(any(self.disk.iterdir()))
        self.launch.assert_not_called()

    def test_changed_device_rejected_before_tempfile_creation(self):
        self.repo._device += 1
        with patch("restic.tempfile.TemporaryDirectory") as create:
            with self.assertRaisesRegex(RuntimeError, "disk changed"):
                self.repo.run("backup")
        create.assert_not_called()
        self.launch.assert_not_called()
