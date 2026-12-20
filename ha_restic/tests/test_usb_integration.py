"""Use real isolated filesystems with an emulated Supervisor disk inventory."""
import os
import threading
from unittest.mock import patch

import test_direct_integration as external


class UsbArchiveTests(external.DirectArchiveIntegrationTests):
    # Each Docker integration suite starts with its own empty volumes.
    test_existing_pair_to_verified_direct_backup_and_restore = None

    def test_native_disk_migration_missing_device_parallel_backup_and_restore(self):
        import direct
        from engine import Engine
        from restic import Restic
        from test_engine import DATA, RESTORE, ROOT, SOURCE, TARGET

        target = str(TARGET)
        sample = SOURCE / "sample.bin"
        sample.write_bytes(b"usb data")
        config = dict(source=str(SOURCE), target=target, reserve_gb=1,
                      enabled=False, accepted=True, schedule="01:00")
        engine = Engine(DATA, lambda *_: None)
        engine.setup(config)
        engine.set_archive(dict(action="prepare", target=target))
        with self.assertRaisesRegex(RuntimeError, direct.USB):
            engine.set_archive(dict(action="usb", target=target))
        self.assertEqual(engine.archive_state()[target]["mode"], "pending")
        self.location = TARGET.name
        mount = self.registered[0]
        mount.update(uuid="ABCD-1234", usage="backup")
        dev = TARGET.stat().st_dev
        attrs = dict(ID_FS_UUID="abcd-1234", MAJOR=str(os.major(dev)), MINOR=str(os.minor(dev)))
        points = ["/mnt/data/supervisor/" + k + "/" + TARGET.name for k in ("mounts", "share")]
        part = dict(device="/dev/example1", mount_points=points)
        drive = dict(connection_bus="usb", filesystems=[part])
        self.hardware = dict(drives=[drive], devices=[dict(dev_path=part["device"], attributes=attrs)])
        other = TARGET / "other-backup.tar"
        other.write_bytes(b"untouched")
        engine.set_archive(dict(action="usb", target=target))
        engine = Engine(DATA, lambda *_: None)
        route = engine.archive_state()[target]
        self.assertEqual(route["transport"], "usb")
        self.assertEqual(route["location"], self.location)
        self.assertNotIn("uuid", route)
        engine.set_archive(dict(action="verify", target=target))
        for item, changes in (
            (mount, dict(type="cifs")), (mount, dict(state="inactive")), (mount, dict(read_only=True)),
            (mount, dict(usage="share")), (mount, dict(uuid="1234")),
            (attrs, dict(MINOR="99999")), (drive, dict(connection_bus="")),
            (part, dict(mount_points=points[1:])), (part, dict(mount_points=points[:1])),
        ):
            with self.subTest(changes=changes), patch.dict(item, changes), self.assertRaises(RuntimeError):
                engine.backup(target)
        with patch.dict(attrs, ID_FS_UUID="1234"), patch.dict(mount, uuid="1234"):
            with self.assertRaisesRegex(RuntimeError, direct.USB):
                engine.backup(target)
        interrupted = TARGET / ("export-" + "0" * 32 + ".tar")
        interrupted.write_bytes(b"previous")
        with self.assertRaisesRegex(RuntimeError, "previous archive"):
            engine.backup(target)
        self.assertEqual(interrupted.read_bytes(), b"previous")
        interrupted.unlink()
        self.assertFalse(self.exports)
        self.data_started, self.archive_polled = threading.Event(), threading.Event()
        original_backup = Restic.backup

        def watch_start(instance, *args, **kwargs):
            self.data_started.set()
            self.assertTrue(self.archive_polled.wait(8))
            return original_backup(instance, *args, **kwargs)

        with patch.object(Restic, "backup", watch_start):
            engine.backup(target)
        self.assertEqual(self.exports, [self.location])
        self.assertEqual(self.reloads, 1)
        self.assertEqual(self.probes, 0)
        self.assertEqual(other.read_bytes(), b"untouched")
        row, = engine.history()
        self.assertTrue(os.path.samestat((ROOT / row["archive"]).stat(), self.original))
        engine.check()
        restored = engine.restore(row["id"], destination=str(RESTORE))
        self.assertEqual((restored / sample.name).read_bytes(), b"usb data")
