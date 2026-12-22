"""Optional HA folders, selected per destination. No live Supervisor or drives."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from engine import Engine, _managed_config
import filelayout
import localfolders
from storage import list_mounts

MEDIA, SHARE = "/media", "/share"
A, B = "/media/source", "/media/second"
T, U, OUT = "/share/dest", "/share/other", "/share/replaced"


def job(source, target, enabled=True):
    return dict(source=source, target=target, enabled=enabled)


def config(*jobs):
    return dict(jobs=list(jobs), accepted=True, enabled=False, reserve_gb=1, schedule="01:00")


class FolderJobTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.engine = Engine(self.data, Mock())

    def test_only_exact_optional_sources_and_only_managed_jobs(self):
        self.assertEqual(self.engine._groups(), {})
        self.assertEqual(_managed_config(config(job(MEDIA, T), job(SHARE, U)))["source"], MEDIA)
        for value in ("/", "/media/", "/share/.", "/share/../media", "/media/sub/folder", "/config"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                _managed_config(config(job(value, T)))
        for root in (MEDIA, SHARE):
            with self.assertRaises(ValueError):
                _managed_config(config(job(A, root)))
            with self.assertRaises(ValueError):
                self.engine.setup(dict(source=root, target=T, accepted=True, enabled=False,
                                       reserve_gb=1, schedule="01:00"))
            with self.assertRaises(ValueError):
                _managed_config(dict(config(job(root, T)), accepted=False))
            self.assertTrue(filelayout.SOURCE.fullmatch(root))
        self.assertFalse(any(self.data.iterdir()))

    def test_consent_never_substitutes_for_the_expected_devices(self):
        src = dict(dev=1, mount_id="17", local_folder=True, writable=False)
        dest = dict(dev=2, mount_id="18", writable=True)
        with patch("engine.list_mounts", return_value={T: dest}), \
                patch("localfolders.local_mounts", return_value={SHARE: src}):
            for devices in ({T: 2}, {SHARE: 1, T: -1}, {SHARE: -1, T: 2}):
                with self.assertRaises(RuntimeError):
                    self.engine.manage(config(job(SHARE, T)), devices)
            with patch.dict(dest, dev=1), self.assertRaisesRegex(ValueError, "separate"):
                self.engine.manage(config(job(SHARE, T)), {SHARE: 1, T: 1})
        self.assertFalse(any(self.data.iterdir()))

    def test_all_jobs_even_offline_and_paused_are_excluded_from_all_views(self):
        jobs = [job(SHARE, T), job(A, U, False), job("/share/offline", "", False)]
        self.engine.config.update(_managed_config(config(*jobs)))
        view = self.engine._view(T, [SHARE])
        with patch("localfolders.exclusions", return_value={"offline", "other", "dest"}) as check:
            self.assertEqual(view._exclusions(SHARE), {"offline", "other", "dest"})
        self.assertEqual(check.call_args.args, (SHARE, {SHARE, T, A, U, "/share/offline"}))

    def test_changed_mount_id_aborts_even_if_device_number_is_reused(self):
        self.engine.config.update(_managed_config(config(job(MEDIA, T))))
        view = self.engine._view(T, [MEDIA])
        before = {MEDIA: dict(dev=1, mount_id="17", local_folder=True, writable=False),
                  T: dict(dev=2, mount_id="18", writable=True)}
        with patch("engine.list_mounts", return_value={T: before[T]}), \
                patch("localfolders.local_mounts", return_value={MEDIA: dict(before[MEDIA], mount_id="99")}), \
                self.assertRaisesRegex(RuntimeError, "disk changed"):
            view._guard(before)


@unittest.skipUnless(os.environ.get("HA_RESTIC_INTEGRATION") == "1" and Path("/.dockerenv").is_file(),
                     "requires the isolated folderjobs Docker test mounts")
class FolderJobIntegration(unittest.TestCase):
    def wizard(self, data, devices):
        """Drive the controller and its actual setup worker without starting an HTTP service."""
        from server import Controller

        control = Controller(data)
        settings = dict(source=A, target=T, enabled=False, schedule="01:00", reserve_gb=1, accepted=True)
        selection = dict(config=settings, devices=[devices[A], devices[T]])
        local = {SHARE: devices[SHARE], MEDIA: devices[MEDIA]}
        with patch("server.threading.Thread") as thread:
            for bad in (None, [], [MEDIA], {"/media/child": 1}, {T: devices[T]},
                        {SHARE: False}, {MEDIA: "1"}, {MEDIA: -1}, {**local, SHARE: -1}):
                with self.subTest(local_sources=bad), self.assertRaises((ValueError, RuntimeError)):
                    control.start("setup", dict(selection, local_sources=bad))
            with self.assertRaises(ValueError):
                control.start("setup", dict(selection, config=dict(settings, accepted=False), local_sources=local))
            with patch("localfolders.local_mounts", return_value={}), self.assertRaises(RuntimeError):
                control.start("setup", dict(selection, local_sources=local))
            thread.assert_not_called()
            self.assertFalse(control.engine.settings.exists())
            self.assertFalse(any(Path(T).iterdir()))
            control.start("setup", dict(selection, local_sources=local))
            thread.return_value.start.assert_called_once_with()
            worker = thread.call_args.kwargs
        worker["target"](*worker["args"])
        self.assertEqual(control.job["status"], "success", control.job)
        self.assertEqual(control.job["action"], "setup")
        restored = Engine(data, Mock())
        self.assertEqual(restored.config["jobs"], [job(A, T), job(MEDIA, T), job(SHARE, T)])
        self.assertFalse(restored.config["enabled"])
        self.assertEqual(restored.archive_state()[T].get("folders", []), [])
        self.assertEqual(restored.history(), [])

    def archive_settings(self, data, devices):
        """The tar selection belongs to a target, independent of file jobs and transport."""
        engine = Engine(data, Mock())
        jobs = config(job(A, T), job(MEDIA, T), job(SHARE, T), job(MEDIA, U, False))
        engine.manage(jobs, devices)
        select = dict(action="folders", target=T, folders=["share", "media"])
        stored = engine.settings.read_bytes()
        for bad in (None, "share", ["share", "share"], ["/media"], ["ssl"], ["media", False]):
            with self.subTest(folders=bad), self.assertRaises(ValueError):
                engine.set_archive(dict(select, folders=bad))
        mounts = list_mounts()
        changed = {**mounts, T: dict(mounts[T], mount_id="different")}
        with patch("engine.list_mounts", side_effect=[mounts, changed]), self.assertRaises(RuntimeError):
            engine.set_archive(select)
        self.assertEqual(engine.settings.read_bytes(), stored)
        engine.set_archive(select)
        engine = Engine(data, Mock())
        self.assertEqual(engine.archive_state()[T]["folders"], ["media", "share"])
        self.assertEqual(engine.archive_state()[U].get("folders", []), [])
        self.assertEqual(engine.config["jobs"], jobs["jobs"])
        route = dict(mode="direct", transport="usb", uuid="abcd-1234", location=Path(U).name,
                     repository=engine._bindings[U])
        with patch("engine.configure_archive", return_value=route) as configure:
            with self.assertRaisesRegex(RuntimeError, "USB"):
                engine.set_archive(dict(action="usb", target=U))
            configure.assert_not_called()
            engine.set_archive(dict(select, folders=["media"]))
            engine.set_archive(dict(action="usb", target=U))
        engine = Engine(data, Mock())
        self.assertEqual(engine.archive_state()[U]["transport"], "usb")
        self.assertEqual(engine.archive_state()[T]["folders"], ["media"])
        with self.assertRaisesRegex(RuntimeError, "USB"):
            engine.set_archive(select)
        engine.set_archive(dict(action="local", target=U))
        engine.set_archive(dict(select, folders=[]))
        self.assertNotIn("archive_folders", json.loads(engine.settings.read_text()))
        self.assertEqual(Engine(data, Mock()).config["jobs"], jobs["jobs"])

    def test_mixed_jobs_rotation_salvage_and_independent_restore(self):
        from test_engine import DATA

        # Docker cannot give multiple tmpfs mounts the same st_dev as /data.
        # Simulate the HA root selection only, using actual identities for every
        # fd, mount, directory, source file, catalog, archive and restored byte.
        mounts = {p: (mid, fs) for p, mid, fs in localfolders._mounts()}
        for path in (MEDIA, SHARE, A, B, T, U, OUT, str(DATA)):
            self.assertEqual(mounts.get(path, (None, None))[1], "tmpfs", path)
        for path in (A, B, T, U, OUT, DATA):
            self.assertFalse(any(Path(path).iterdir()), f"Test mount not empty: {path}")
        self.enterContext(patch("localfolders._on_data_device", return_value=True))
        roots = localfolders.local_mounts()
        self.assertEqual(set(roots), {MEDIA, SHARE})
        registered = {p: dict(name=Path(p).name, usage=p.split("/")[1], type="disk", state="active")
                      for p in (A, B, T, U, OUT)}
        self.enterContext(patch("supervisor._api", return_value={"mounts": [
            *registered.values(),
            dict(name="offline", usage="share", type="disk", state="failed"),
            dict(name="sleeping", usage="media", type="disk", state="inactive"),
        ]}))
        devices = {p: m["dev"] for p, m in {**list_mounts(), **roots}.items()}
        archives = []
        selections = []
        change_before_export = False

        def export(directory, progress, reserve, ensure_space, **options):
            ensure_space(4096)
            if "archive_folders" in options:
                # The final guard runs after potentially slow space checks.
                if change_before_export:
                    with patch.dict(registered[B], usage="backup"):
                        options["before_export"]()
                    self.fail("An unregistered mount was added before the Supervisor request")
                options["before_export"]()
            selections.append(options.get("archive_folders", ()))
            output = directory / f"ha-20260101T040000Z-{len(archives):08x}.tar"
            with output.open("xb") as stream:
                stream.write(b"synthetic system archive")
            archives.append(output)
            return output

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                when = datetime(2026, 1, 1, 12, tzinfo=timezone.utc) + timedelta(days=len(archives))
                return when.astimezone(tz)

        self.enterContext(patch("engine.create_archive", export))
        self.enterContext(patch("engine.datetime", Clock))
        self.wizard(DATA, devices)
        self.archive_settings(DATA, devices)
        self.assertFalse(archives)
        log = []
        engine = Engine(DATA, lambda msg, *args: log.append(msg))
        for path in ("/share/Zalohy", "/share/ResticBackup", "/share/offline", "/media/sleeping"):
            Path(path).mkdir()
            (Path(path) / "excluded").write_bytes(b"never back this up")
        for path in (B, OUT):
            (Path(path) / "excluded").write_bytes(b"another mount")
        (Path(A) / "physical").write_bytes(b"disk")
        Path("/share/alias").symlink_to(T, target_is_directory=True)
        Path("/media/empty").mkdir()
        engine.manage(config(job(MEDIA, U)), devices)
        engine.backup()
        self.assertEqual(selections, [()])
        empty, = engine.history()
        self.assertEqual((empty["files"], empty["bytes"], empty["sources"]), (0, 0, [MEDIA]))
        self.assertEqual(engine.test_restore(), dict(files=0, bytes=0, targets=1))
        self.assertNotIn("Test restore complete", log)
        engine.check()
        self.assertTrue((engine.restore(empty["id"], OUT) / "empty").is_dir())

        # A physical child comes first here to exercise overlapping rescue
        # directory parents. The job for U is paused and must stay untouched.
        jobs = config(job(A, T), job(MEDIA, T), job(SHARE, T), job(MEDIA, U, False))
        engine.manage(jobs, devices)
        engine = Engine(DATA, lambda msg, *args: log.append(msg))
        self.assertEqual(engine.config["jobs"], jobs["jobs"])
        self.assertTrue(localfolders.ROOTS.isdisjoint(engine._volumes))
        self.assertEqual(engine._groups(active=True), {T: [A, MEDIA, SHARE]})
        Path("/media/local").write_bytes(b"ordinary")
        Path("/share/settings").write_bytes(b"first")
        engine.backup()
        initial, = engine.history(target=T)
        self.assertEqual(initial["sources"], [A, MEDIA, SHARE])
        self.assertEqual(initial["files"], 3)
        self.assertEqual(initial["folders"], {A: "source", MEDIA: "HA_Media", SHARE: "HA_Share"})
        base = Path(T) / "Zalohy"
        for source, expected in ((MEDIA, {"empty", "local"}), (SHARE, {"settings"}), (A, {"physical"})):
            current = base / initial["folders"][source] / "Aktualni"
            self.assertEqual({p.name for p in current.iterdir()}, expected)
        Path("/share/settings").write_bytes(b"updated")
        self.assertEqual(selections, [(), ()])
        engine.set_archive(dict(action="folders", target=T, folders=["media"]))
        with patch.dict(registered[B], usage="backup"), self.assertRaisesRegex(RuntimeError, "Unsafe archive"):
            engine.backup(T)
        change_before_export = True
        with self.assertRaisesRegex(RuntimeError, "Unsafe archive"):
            engine.backup(T)
        self.assertEqual(len(archives), 2)
        self.assertEqual(engine.history(target=T), [initial])
        self.assertEqual((base / "HA_Share/Aktualni/settings").read_bytes(), b"first")
        change_before_export = False
        engine.backup(T)
        self.assertEqual(selections[-1], ("media",))
        newest, older = engine.history(target=T)
        self.assertEqual(older["id"], initial["id"])
        self.assertEqual(engine.history(target=U), [empty])
        self.assertEqual(engine.test_restore(), dict(files=3, bytes=19, targets=1))
        with patch("localfolders.local_mounts", side_effect=AssertionError("restore read the source")):
            engine.check()
            for row, expected in ((older, b"first"), (newest, b"updated")):
                out = engine.restore(row["id"], OUT, source=SHARE, target=T)
                self.assertEqual((out / "settings").read_bytes(), expected)
                self.assertEqual(out.parent, Path(OUT) / "restored")
            with self.assertRaisesRegex(ValueError, "new folder"):
                engine.plan_restore(newest["id"], OUT, empty_root=True, source=MEDIA, target=T)
        self.assertIsNone(engine.replacement)

        result = engine.rescue(T)
        self.assertEqual(selections[-1], ("media",))
        self.assertEqual((result["files"], result["skipped"]), (3, 1))
        folder = Path(result["folder"])
        self.assertEqual((folder / "Data/media/source/physical").read_bytes(), b"disk")
        self.assertEqual((folder / "Data/media/local").read_bytes(), b"ordinary")
        self.assertEqual((folder / "Data/share/settings").read_bytes(), b"updated")
        self.assertEqual(json.loads((folder / "Chyby.jsonl").read_text())["reason"], "link-or-special-file")
        engine.check(T)
        self.assertEqual(engine.history(target=T), [newest, older])

        # Losing even one last local file requires explicit approval before
        # moving the previous version to history or rotating any generation.
        Path("/share/settings").unlink()
        reviews = []
        engine.on_review = reviews.append
        with self.assertRaisesRegex(RuntimeError, "confirmation"):
            engine.backup(T)
        self.assertEqual(engine.history(target=T), [newest, older])
        self.assertEqual((base / "HA_Share/Aktualni/settings").read_bytes(), b"updated")
        engine.backup(T, changeset=reviews[0]["changeset"])
        current = engine.history(target=T)[0]
        self.assertEqual(current["files"], 2)
        self.assertFalse(any((base / "HA_Share/Aktualni").iterdir()))
        self.assertEqual((engine.restore(newest["id"], OUT, source=SHARE) / "settings").read_bytes(), b"updated")
        (Path(A) / "physical").unlink()
        with self.assertRaisesRegex(RuntimeError, "Source disk is empty"):
            engine.backup(T)
        self.assertEqual(engine.history(target=T)[0]["id"], current["id"])
