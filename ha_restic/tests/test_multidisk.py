"""Multi-disk jobs, legacy upgrades and independent restores on disposable mounts."""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from engine import Engine, _retention
from retention import make_room
from storage import list_mounts, read_json, save


A, B = "/media/source", "/media/second"
T, U = "/share/dest", "/share/other"


def job(source, target="", enabled=True):
    return dict(source=source, target=target, enabled=enabled)


def proposal(*jobs):
    return dict(jobs=list(jobs), accepted=any(j["target"] for j in jobs),
                enabled=True, reserve_gb=1, schedule="02:15")


class MultiDiskRetentionTests(unittest.TestCase):
    @staticmethod
    def row(day, *sources):
        monday = datetime(2025, 1, 6, 12, tzinfo=timezone.utc)
        return dict(id=str(day), time=(monday + timedelta(days=day)).isoformat(),
                    source=sources[0], sources=list(sources))

    def test_returning_source_keeps_its_own_seven_days_and_four_weeks(self):
        history = [self.row(70, A, B)] + [self.row(i, A if i >= 35 else B) for i in reversed(range(70))]
        protected, normal, _ = _retention(history, [A, B])
        self.assertEqual(protected, {"70"})
        retained = set(range(71)) - {int(g.id) for g in normal}
        # The newest day and ISO week are shared by both drives.
        self.assertEqual(retained, {70, *range(64, 70), 62, 55, *range(29, 35), 27, 20})

    def test_pressure_protects_each_latest_copy_and_detached_drives(self):
        retired = "/media/retired"
        history = [self.row(7, A, retired), self.row(6, B), self.row(5, A),
                   self.row(4, B), self.row(3, A, B), self.row(2, retired), self.row(1, A)]
        # The newest copy of A in a mixed, detached generation is outside rotation.
        protected, normal, pressure = _retention(history, [A, B])
        self.assertEqual(protected, {"5", "6"})
        self.assertEqual(normal, [])
        removed = []
        with self.assertRaisesRegex(RuntimeError, "Insufficient space"):
            make_room(pressure, lambda: 0, 100, lambda g: removed.append(g.id))
        self.assertEqual(removed, ["1", "3", "4"])
        # If B is now paused, none of its backups may be retired under pressure.
        protected, _, pressure = _retention(history, [A])
        self.assertEqual(protected, {"5"})
        self.assertEqual([g.id for g in pressure], ["5", "1"])


class JobValidationTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.engine = Engine(self.data, print)
        self.enterContext(patch("storage.sync_dir"))
        self.enterContext(patch("engine.list_mounts", return_value={}))

    def test_bad_jobs_do_not_change_settings(self):
        for config in (proposal(job(A, T), job(A, T)), proposal(job(T, U), job(A, T)),
                       proposal(job(A, A)), proposal(job("/media/source/../bad", T)),
                       proposal(job(A, T, 1)), dict(proposal(job(A, T)), accepted=False)):
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.engine.manage(config, {})
        self.assertFalse(any(self.data.iterdir()))

    def test_cannot_invent_missing_drives(self):
        with self.assertRaises(RuntimeError):
            self.engine.manage(proposal(job(A)), {A: 1})
        with self.assertRaises(RuntimeError):
            self.engine.manage(proposal(job(A, T)), {A: 1, T: 2})
        self.assertFalse(any(self.data.iterdir()))

    def test_detach_target_and_keep_known_offline_source(self):
        save(self.engine.settings, dict(source=A, target=T, accepted=True, enabled=True,
                                        schedule="01:00", reserve_gb=1))
        recovered = Engine(self.data, print)
        self.assertFalse(recovered.file_backup_ready())
        with self.assertRaisesRegex(RuntimeError, "Confirm file backup mode"):
            recovered.manage(proposal(job(A)), {})
        recovered.enable_file_mode()
        recovered.manage(proposal(job(A)), {})
        self.assertEqual(recovered.setup_status(), "waiting")
        self.assertFalse(recovered.config["enabled"])
        self.assertFalse(recovered.key.exists())

    def test_empty_directory_tree_cannot_hide_behind_another_source(self):
        source = self.data / "source"
        nested = source / "still" / "empty"
        nested.mkdir(parents=True)
        with self.assertRaisesRegex(RuntimeError, "empty"):
            self.engine._nonempty(source, require_files=True)
        (nested / "data.bin").write_bytes(b"fixture")
        self.engine._nonempty(source, require_files=True)


class OfflineReactivationTests(unittest.TestCase):
    """Only private app settings exist after restart. No destination is mounted."""

    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("storage.sync_dir"))
        self.disks = {A: dict(dev=11, volume="ext4:abc"), B: dict(dev=12, volume="ext4:def")}
        self.local = {s: dict(dev=20, mount_id=str(i), local_folder=True)
                      for i, s in enumerate(("/media", "/share"), 30)}
        self.enterContext(patch("engine.list_mounts", return_value=self.disks))
        self.enterContext(patch("engine.localfolders.local_mounts", return_value=self.local))
        self.readable = self.enterContext(patch.object(Engine, "_readable"))
        self.enterContext(patch.object(Engine, "_prepare", side_effect=AssertionError("offline target")))
        self.key = self.data / "recovery.key"
        self.key.write_bytes(b"cd" * 32 + b"\n")
        self.settings = self.data / "settings.json"
        self.before = dict(proposal(job(A, T, False), job("/media", T)), enabled=False,
                           format="files", source=A, target=T, source_volumes={A: "ext4:abc"},
                           repository_sha256="a" * 64, repositories={T: "a" * 64})
        self.resume = dict(proposal(job(A, T), job("/media", T)), enabled=False)
        self.devices = {A: 11, "/media": 20}

    def restart(self, **changes):
        save(self.settings, {**self.before, **changes})
        return Engine(self.data, print)

    def rejected(self, config=None, devices=None, **changes):
        engine = self.restart(**changes)
        original = self.settings.read_bytes()
        with self.assertRaises((RuntimeError, ValueError, OSError)):
            engine.manage(config or self.resume, self.devices if devices is None else devices)
        self.assertEqual(self.settings.read_bytes(), original)

    def test_resume_verified_drive_or_local_folder_without_starting_timer(self):
        for source in (A, "/media", "/share"):
            with self.subTest(source=source):
                local = "/share" if source == "/share" else "/media"
                jobs = [job(A, T), job(local, T)]
                engine = self.restart(jobs=[dict(j, enabled=j["source"] != source) for j in jobs])
                engine.manage(dict(self.resume, jobs=jobs), {A: 11, local: 20})
                self.readable.assert_any_call(source)
                recovered = Engine(self.data, print)
                self.assertEqual(recovered.config["jobs"], jobs)
                self.assertFalse(recovered.config["enabled"])
                self.assertEqual(recovered._bindings, self.before["repositories"])
                self.assertEqual(recovered._volumes, self.before["source_volumes"])

    def test_resume_refuses_changed_assignments_identity_or_timer(self):
        self.rejected(dict(self.resume, jobs=[job(B, T), job("/media", T)]), {B: 12, "/media": 20})
        self.rejected(dict(self.resume, jobs=[job(A, U), job("/media", T)]))
        self.rejected(dict(self.resume, jobs=[job(A, T)]))  # Other route silently removed.
        self.rejected(dict(self.resume, enabled=True))
        self.rejected(enabled=True)
        self.rejected(devices={A: 99, "/media": 20})
        self.rejected(devices={**self.devices, T: 99})  # Destination vanished after selection.
        self.rejected(devices={"/media": 20})
        self.rejected(source_volumes={A: "ext4:other"})
        self.rejected(source_volumes={})
        self.local["/media"].pop("mount_id")
        self.rejected(jobs=[job(A, T), job("/media", T, False)])
        self.local["/media"]["mount_id"] = "30"
        self.readable.side_effect = PermissionError("unreadable source")
        self.rejected()
        self.readable.side_effect = None
        self.disks.pop(A)
        self.rejected()

    def test_resume_requires_verified_binding_and_valid_local_key(self):
        self.rejected(repositories={}, repository_sha256=None)
        self.rejected(pending_file_targets=[T])
        self.key.write_bytes(b"z" * 64 + b"\n")
        self.rejected()
        self.key.unlink()
        self.rejected()


@unittest.skipUnless(
    os.environ.get("HA_RESTIC_INTEGRATION") == "1" and Path("/.dockerenv").is_file(),
    "requires an explicitly enabled, isolated Docker test container",
)
class MultiDiskIntegrationTests(unittest.TestCase):
    def test_waiting_migration_shared_generation_and_independent_targets(self):
        from test_engine import DATA, RESTORE, ROOT, legacy_installation, legacy_tree
        from filelayout import identity, key_path

        mounts = {}
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            fields, filesystem = line.split(" - ", 1)
            mounts[fields.split()[4]] = filesystem.split()[0]
        for path in (Path(A), Path(B), Path(T), Path(U), RESTORE, DATA):
            self.assertEqual(mounts.get(str(path)), "tmpfs", f"Unsafe test volume: {path}")
            self.assertFalse(any(path.iterdir()), f"Test volume is not empty: {path}")
        devices = {path: m["dev"] for path, m in list_mounts().items()}
        engine = Engine(DATA, print)
        engine.manage(proposal(job(A), job(B)), devices)
        engine = Engine(DATA, print)
        self.assertEqual(engine.setup_status(), "waiting")
        self.assertFalse(engine.config["enabled"])
        self.assertTrue(all(not j["enabled"] for j in engine.config["jobs"]))
        self.assertFalse(engine.key.exists())
        self.assertFalse(any(Path(T).iterdir()))
        self.assertFalse(any(Path(U).iterdir()))

        exported = []

        def fake_supervisor(directory, progress, reserve_bytes, ensure_space=None):
            if ensure_space is not None:
                ensure_space(tarfile.RECORDSIZE)
            dest = directory / f"ha-20261218T021500Z-{len(exported):08x}.tar"
            with tarfile.open(dest, "x:") as output:
                for name in ("settings.json", "recovery.key"):
                    output.add(DATA / name, arcname=f"data/{name}")
            exported.append(dest)
            return dest

        self.enterContext(patch("engine.create_archive", fake_supervisor))
        data = {A: os.urandom(16384), B: os.urandom(32768)}
        for path, content in data.items():
            (Path(path) / "same.bin").write_bytes(content)
        prior, fingerprint = legacy_installation()
        unchanged = legacy_tree()
        original = read_json(engine.settings)
        wrong = "1" * 64
        save(engine.settings, dict(original, repository_sha256=wrong, repositories={T: wrong}))
        mismatch = Engine(DATA, print)
        mismatch.enable_file_mode()
        with self.assertRaises(RuntimeError):
            mismatch.backup()
        self.assertFalse(ROOT.exists())
        self.assertEqual(legacy_tree(), unchanged)
        self.assertFalse(exported)
        save(engine.settings, original)
        engine = Engine(DATA, print)
        config = proposal(job(A, T), job(B, T), job(A, U))
        self.assertFalse(engine.config["enabled"])
        self.assertFalse(engine.file_backup_ready())
        with self.assertRaisesRegex(RuntimeError, "Confirm file backup mode"):
            engine.backup()
        self.assertFalse(ROOT.exists())
        engine.enable_file_mode()
        self.assertFalse(engine.config["enabled"])
        self.assertFalse(ROOT.exists())
        with self.assertRaises(RuntimeError):
            engine.manage(config, {**devices, U: -1})
        self.assertFalse(any(Path(U).iterdir()))
        engine.manage(config, devices)
        engine = Engine(DATA, print)
        self.assertEqual(engine.config["jobs"], config["jobs"])
        self.assertEqual(engine.target_status(), {T: "ready", U: "ready"})
        self.assertEqual(engine.history(), [])
        with self.assertRaises(ValueError):
            engine.restore(prior["id"], str(RESTORE))
        self.assertFalse(any(RESTORE.iterdir()))

        engine.backup()
        self.assertEqual([str(p.parents[2]) for p in exported], [T, U])
        self.assertEqual(identity(Path(T)), fingerprint)
        self.assertNotEqual(identity(Path(U)), fingerprint)
        for disk in (T, U):
            self.assertEqual(key_path(Path(disk)).read_bytes(), engine.key.read_bytes())
        shared, = engine.history(target=T)
        separate, = engine.history(target=U)
        self.assertEqual(shared["format"], "files")
        self.assertEqual(separate["format"], "files")
        self.assertEqual(shared["sources"], [A, B])
        self.assertEqual(separate["sources"], [A])
        self.assertEqual(len(engine.history()), 2)
        self.assertTrue(all(path.is_file() for path in exported))
        self.assertEqual(legacy_tree(), unchanged)
        for source in (A, B):
            current = ROOT / shared["folders"][source] / "Aktualni/same.bin"
            self.assertEqual(current.read_bytes(), data[source])
        engine.check()
        with self.assertRaises(ValueError):
            engine.restore(shared["id"], str(RESTORE))
        with self.assertRaises(RuntimeError):
            engine.restore(shared["id"], U, source=A)
        for path, content in data.items():
            restored = engine.restore(shared["id"], str(RESTORE), source=path, target=T)
            self.assertEqual([f.name for f in restored.iterdir()], ["same.bin"])
            self.assertEqual((restored / "same.bin").read_bytes(), content)

        # A smaller replacement fits A alone but would not hold A and B combined.
        import shutil
        usage = shutil.disk_usage

        def selective_free(path):
            result = usage(path)
            return result._replace(free=20000) if Path(path) == RESTORE else result

        with patch("engine.shutil.disk_usage", selective_free):
            restored = engine.restore(shared["id"], str(RESTORE), source=A, target=T)
            self.assertEqual((restored / "same.bin").read_bytes(), data[A])
            with self.assertRaisesRegex(RuntimeError, "Not enough space"):
                engine.restore(shared["id"], str(RESTORE), source=B, target=T)

        # An absent destination remains configured. It must not block other jobs.
        present = list_mounts()
        del present[U]
        with patch("engine.list_mounts", return_value=present):
            engine.manage(config, {})
            self.assertEqual(engine.target_status(), {T: "ready", U: "offline"})
            with self.assertRaisesRegex(RuntimeError, U):
                engine.backup()
            issues = []
            healthy, = engine.history(issues=issues)
            self.assertEqual(healthy["target"], T)
            self.assertNotEqual(healthy["id"], shared["id"])
            self.assertTrue(issues)
        self.assertEqual(engine.history(target=U), [separate])

        # A subsequently removed source must retain its last shared generation.
        engine.manage(proposal(job(A, T), job(A, U, False)), {})
        engine.backup()
        self.assertIn(healthy, engine.history(target=T))
        self.assertEqual(engine.history(target=U), [separate])
        previous = engine.history()
        with patch("engine.list_mounts", return_value={}):
            engine.manage(proposal(), {})
        engine = Engine(DATA, print)
        self.assertEqual(engine.config["jobs"], [])
        self.assertEqual(engine.setup_status(), "new")
        self.assertFalse(engine.config["enabled"])
        for record in previous:
            self.assertEqual(record["format"], "files")
            base = Path(record["target"]) / "Zalohy"
            catalog = base / "Obnova/Katalog"
            self.assertTrue((base / record["archive"]).is_file())
            self.assertTrue((catalog / f"{record['id']}.json").is_file())
        self.assertEqual(legacy_tree(), unchanged)
