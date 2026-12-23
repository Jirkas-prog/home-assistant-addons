"""Drive replacement, including a physically smaller disposable destination."""
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from engine import Engine
from storage import list_mounts, matches_volume, read_json, restore_capacity, save, volume_marker
from server import Controller


class ReplacementGuards(unittest.TestCase):
    def test_capacity_includes_blocks_and_checks_free_inodes(self):
        sizes = dict(bytes=1024, allocated=4096 * 1024, items=1024, largest=1)
        with patch("storage.os.statvfs", create=True) as stat, patch("storage.shutil.disk_usage") as usage:
            stat.return_value.f_files = 10000
            stat.return_value.f_favail = 1024
            usage.return_value.free = 4096 * 1024
            result = restore_capacity(Path("/share/small"), sizes)
            self.assertEqual(result["reason"], "space")
            self.assertGreater(result["required"], sizes["allocated"])
            usage.return_value.free = result["required"]
            self.assertTrue(restore_capacity(Path("/share/small"), sizes)["fits"])
            stat.return_value.f_favail = 1023
            self.assertEqual(restore_capacity(Path("/share/small"), sizes)["reason"], "inodes")
            stat.return_value.f_files = 0  # No fixed inode budget.
            self.assertTrue(restore_capacity(Path("/share/small"), sizes)["fits"])

    def test_power_loss_during_write_locks_rotation_until_explicit_cancellation(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("storage.sync_dir"))
        config = dict(source="/media/source", target="/share/dest", accepted=True, format="files",
                      enabled=False, schedule="02:15", reserve_gb=1)
        pending = dict(id="a"*32, source=config["source"], target=config["target"],
                       status="restoring", destination="/share/small", volume="ext4:123")
        save(path / "settings.json", dict(config, replacement=pending))
        engine = Engine(path, Mock())
        self.assertEqual(engine.replacement_status({})["status"], "interrupted")
        with self.assertRaises(RuntimeError):
            engine.set_schedule(True, "01:00", 1)
        with self.assertRaises(RuntimeError):
            engine.backup()
        with patch("engine.list_mounts", return_value={}), self.assertRaises(RuntimeError):
            engine.close_replacement(pending["id"])
        with self.assertRaises(ValueError):
            engine.close_replacement("b"*32, cancel=True)
        engine.close_replacement(pending["id"], cancel=True)
        self.assertEqual(read_json(engine.settings), config)


@unittest.skipUnless(os.environ.get("HA_RESTIC_INTEGRATION") == "1" and Path("/.dockerenv").is_file(),
                     "requires the isolated replacement test container")
class ReplacementIntegration(unittest.TestCase):
    def test_restore_one_missing_disk_and_rebind_only_after_verification(self):
        from test_engine import DATA, SOURCE, TARGET, RESTORE, EngineIntegrationTests
        from test_multidisk import A, B, T, job, proposal
        from filecopy import FileCopy
        small = Path("/share/small")
        exposed = {line.split()[4]: line.split(" - ")[1].split()[0]
                   for line in Path("/proc/self/mountinfo").read_text().splitlines()}
        for path in (DATA, SOURCE, TARGET, RESTORE, Path(B), small):
            self.assertEqual(exposed.get(str(path)), "tmpfs")
            self.assertFalse(any(path.iterdir()))
        mounts = list_mounts()
        self.assertLess(mounts[str(small)]["total"], mounts[A]["total"])
        controller = Controller(DATA)
        devices = {k: m["dev"] for k, m in mounts.items()}
        controller.engine.manage(proposal(job(A, T), job(B, T)), devices)
        fixture = EngineIntegrationTests()
        fixture.archives = []
        folder = SOURCE / "nested"
        folder.mkdir()
        content = os.urandom(256 * 1024)
        (folder / "data.bin").write_bytes(content)
        os.link(folder / "data.bin", SOURCE / "also.bin")
        os.symlink("nested/data.bin", SOURCE / "link")
        for i in range(333):
            (folder / str(i)).write_bytes(b"x")
        (Path(B) / "other.bin").write_bytes(b"b" * (9 * 1024**2))
        with patch("engine.create_archive", fixture.fake_supervisor):
            # A portable backup refuses symlinks before publishing any source.
            with self.assertRaisesRegex(RuntimeError, "Unsafe"):
                controller.engine.backup()
            self.assertEqual(controller.engine.history(), [])
            self.assertFalse(fixture.archives)
            (SOURCE / "link").unlink()
            controller.engine.backup()
        row, = controller.engine.history()
        request = dict(id=row["id"], source=A, target=T, destination=str(small),
                       expected_device=devices[str(small)], empty_root=True)

        def finish(expected="success"):
            deadline = time.monotonic() + 180
            while controller.job["running"] and time.monotonic() < deadline:
                time.sleep(.05)
            state = controller.state()
            self.assertEqual(state["job"]["status"], expected, state["job"])
            return state

        with self.assertRaises(ValueError):
            controller.start("restore", request)  # No direct write without a plan.
        with self.assertRaises(RuntimeError):
            controller.engine.plan_restore(**dict(request, destination=T, expected_device=devices[T]))
        (small / ".hidden").touch()
        with self.assertRaisesRegex(RuntimeError, "empty disk"):
            controller.engine.plan_restore(**request)
        (small / ".hidden").unlink()
        controller.start("plan-restore", dict(request, source=B))
        too_big = finish()["job"]["plan"]
        self.assertEqual(too_big["reason"], "space")
        with self.assertRaises(ValueError):
            controller.start("restore", {"token": too_big["token"]})

        # A missing source must not hide the signed history or block recovery.
        visible = dict(mounts)
        del visible[A]
        self.enterContext(patch("engine.list_mounts", side_effect=lambda **kw: visible.copy()))
        self.enterContext(patch("server.list_mounts", side_effect=lambda: visible.copy()))
        controller.start("plan-restore", request)
        plan = finish()["job"]["plan"]
        self.assertTrue(plan["fits"])
        # Hard links become two independent, readable files on the new disk.
        self.assertEqual(plan["bytes"], 2 * len(content) + 333)
        self.assertGreater(plan["required"], 2 * len(content) + 333 * 4096)
        self.assertFalse(any(small.iterdir()))
        self.assertTrue(controller.engine.config["enabled"])
        with self.assertRaises(ValueError):
            controller.start("restore", {"token": "expired"})
        with patch.dict(visible[str(small)], volume="tmpfs:changed"):
            controller.start("restore", {"token": plan["token"]})
            finish("error")
        self.assertFalse(any(small.iterdir()))
        with self.assertRaises(ValueError):
            controller.start("restore", {"token": plan["token"]})

        # A verification error must survive a restart and leave the last copy safe.
        controller.start("plan-restore", request)
        plan = finish()["job"]["plan"]

        def fail_restore(reader, run_id, out):
            self.assertEqual(run_id, row["id"])
            self.assertEqual(out, small)
            locked = Engine(DATA, Mock())
            self.assertFalse(locked.config["enabled"])
            self.assertEqual(locked.replacement["status"], "interrupted")
            raise RuntimeError("Simulated verification failure")

        with patch.object(FileCopy, "restore", fail_restore):
            controller.start("restore", {"token": plan["token"]})
            self.assertEqual(finish("error")["replacement"]["status"], "interrupted")
        controller = Controller(DATA)
        self.assertFalse(controller.state()["config"]["enabled"])
        for action in ("backup", "manage", "config", "restore"):
            with self.assertRaises(RuntimeError):
                controller.start(action, {})
        controller.tick(datetime(2030, 5, 1, 21))
        self.assertFalse(controller.job["running"])
        controller.start("cancel-replacement", {"id": row["id"]})
        self.assertFalse(controller.engine.config["enabled"])
        controller.start("plan-restore", request)
        plan = finish()["job"]["plan"]
        controller.start("restore", {"token": plan["token"]})
        state = finish()
        self.assertEqual(state["replacement"]["status"], "verified")
        self.assertFalse(state["replacement"]["can_finish"])
        self.assertFalse(state["config"]["enabled"])
        self.assertFalse((small / "link").exists())
        self.assertEqual((small / "nested/data.bin").read_bytes(), content)
        self.assertEqual((small / "also.bin").read_bytes(), content)
        self.assertFalse((small / "also.bin").samefile(small / "nested/data.bin"))
        self.assertEqual((small / "nested/332").read_bytes(), b"x")
        self.assertFalse((small / "other.bin").exists())
        self.assertEqual(controller.engine.history(), [row])

        controller = Controller(DATA)
        visible[A] = mounts[A]
        with self.assertRaises(RuntimeError):
            controller.start("finish-replacement", {"id": row["id"]})
        # Simulate HA changing the mount registration. No host mount privileges.
        visible[A] = dict(visible.pop(str(small)), path=A, writable=False)
        self.assertTrue(controller.state()["replacement"]["can_finish"])
        controller.start("finish-replacement", {"id": row["id"]})
        recovered = Engine(DATA, Mock())
        self.assertIsNone(recovered.replacement)
        self.assertFalse(recovered.config["enabled"])
        self.assertEqual(recovered.history(), [row])
        self.assertEqual(recovered._volumes[A], mounts[str(small)]["volume"])
        visible[A] = mounts[A]
        with self.assertRaisesRegex(RuntimeError, "Source drive changed"):
            recovered.backup()

        # A driver such as exFAT can return the device number as f_fsid.
        # Exercise its fallback path without mounting a real device.
        other = visible[str(RESTORE)] = dict(mounts[str(RESTORE)], volume=None)
        params = dict(request, source=B, destination=str(RESTORE), expected_device=other["dev"])
        plan = recovered.plan_restore(**params)
        self.assertTrue(plan["needs_marker"])
        with patch.dict(other, mount_id="different"):
            with self.assertRaisesRegex(RuntimeError, "destination changed"):
                recovered.execute_restore(plan)
        self.assertFalse(any(RESTORE.iterdir()))
        recovered.execute_restore(plan)
        volume = recovered.replacement["volume"]
        marker = RESTORE / volume_marker(volume)
        self.assertTrue(matches_volume(other, volume))
        self.assertFalse(matches_volume(dict(other, path=B), volume))
        self.assertEqual(marker.stat().st_size, 0)
        staging = TARGET / "marker-test"
        staging.mkdir()
        writer = FileCopy(staging, RESTORE, lambda: None, print, recovered.key.read_bytes())
        estimate = writer.prepare("f"*32, "2026-12-01_120000-ffffffff", excludes=(marker,))
        self.assertEqual(estimate["files"], 1)
        self.assertEqual(estimate["bytes"], (RESTORE / "other.bin").stat().st_size)
        writer.recover(set())
        (RESTORE / "other.bin").unlink()
        with self.assertRaisesRegex(RuntimeError, "empty"):
            recovered._nonempty(RESTORE, volume=volume)
