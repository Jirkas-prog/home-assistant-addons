"""Synthetic salvage tests. No Supervisor access or physical devices."""
from contextlib import contextmanager
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from engine import Engine
import filelayout
import rescue

KEY = b"cd" * 32 + b"\n"


@unittest.skipUnless(sys.platform == "linux", "HA OS file operations require Linux")
class RescueTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home / "source"
        self.dest = self.home / "target"
        self.source.mkdir()
        self.dest.mkdir()
        # Unit tests put sources under /tmp. The USB integration below uses
        # the production /media/... allowlist without this test substitution.
        self.enterContext(patch("rescuecheck.SOURCE", re.compile(re.escape(str(self.source)))))
        self.messages = []
        self.engine = Engine(self.home, lambda msg, *args: self.messages.append(msg))
        self.engine.key.write_bytes(KEY)
        self.target = str(self.dest)
        self.engine._bindings[self.target] = filelayout.initialize(self.dest, KEY)
        self.engine.config.update(accepted=True, source=str(self.source), target=self.target, reserve_gb=0)
        self.mounts = {str(path): dict(path=str(path), dev=path.stat().st_dev, writable=True,
                                       volume=path.name, mount_id=path.name, filesystem="tmpfs")
                       for path in (self.source, self.dest)}
        self.enterContext(patch("engine.list_mounts", side_effect=lambda **kw: {k: v.copy() for k,v in self.mounts.items()}))
        self.enterContext(patch("storage.same_drive", return_value=False))
        self.exports = []
        self.enterContext(patch("engine.create_archive", self.export))
        self.root = self.dest / "Zalohy"

    def export(self, directory, progress, reserve, ensure_space, **options):
        self.assertEqual(directory, self.root / "Home_Assistant")
        if "route" in options:
            self.assertEqual(options["route"]["transport"], "usb")
            options["guard"]()
        self.assertFalse(ensure_space(tarfile.RECORDSIZE))
        archive = directory / f"ha-20260101T040000Z-{len(self.exports):08x}.tar"
        with tarfile.open(archive, "x:") as output:
            output.add(self.engine.key, arcname="data/recovery.key")
        self.exports.append(archive)
        return archive

    def redirect_stats(self, filenames, code):
        real = os.stat

        def lookup(name, *args, **kwargs):
            if name in filenames and kwargs.get("dir_fd") is not None:
                raise OSError(code, "Synthetic error", name)
            return real(name, *args, **kwargs)

        return patch("rescue.os.stat", lookup)

    def test_six_ntfs_errors_and_no_regular_generation_or_overwrite(self):
        photos = self.source / "České fotky"
        photos.mkdir()
        broken = {f"private-{i}.jpg" for i in range(4)} | {f"private-{i}.mp4" for i in range(2)}
        for name in broken:
            (photos / name).write_bytes(b"unreadable")
        (photos / "ok.jpg").write_bytes(b"readable")
        (self.source / "empty").mkdir()
        (self.source / "bad:stream").write_bytes(b"unsupported")
        (self.source / "link").symlink_to(self.engine.key)
        previous = self.root / "untouched"
        previous.write_bytes(b"ordinary data")
        self.engine._routes[self.target] = dict(mode="direct", transport="usb",
                                                repository=self.engine._bindings[self.target])
        with self.redirect_stats(broken, errno.EINVAL), patch("engine.make_room", side_effect=AssertionError):
            first = self.engine.rescue(self.target)
            second = self.engine.rescue(self.target)
        self.assertNotEqual(first["folder"], second["folder"])
        self.assertEqual(set(first), {"files", "bytes", "skipped", "folder", "archive"})
        self.assertEqual((first["files"], first["bytes"], first["skipped"]), (1, 8, 8))
        for result in (first, second):
            directory = Path(result["folder"])
            self.assertTrue(directory.is_relative_to(self.root / "Obnova"))
            files = directory / "Data" / str(self.source).lstrip("/")
            self.assertEqual((files / "České fotky/ok.jpg").read_bytes(), b"readable")
            self.assertTrue((files / "empty").is_dir())
            self.assertFalse((files / "link").exists())
            issues = [json.loads(line) for line in (directory / "Chyby.jsonl").read_bytes().splitlines()]
            self.assertEqual({Path(item["path"]).name for item in issues if item["errno"] == errno.EINVAL},
                             broken)
            success = json.loads((directory / "Soubory.jsonl").read_bytes())
            self.assertEqual(success["sha256"], hashlib.sha256(b"readable").hexdigest())
            summary = json.loads((directory / "Vysledek.json").read_bytes())
            archive = Path(result["archive"])
            self.assertEqual(archive.parent, directory / "Home_Assistant")
            self.assertEqual(summary["archive_sha256"], hashlib.sha256(archive.read_bytes()).hexdigest())
            with tarfile.open(archive) as tar:
                self.assertEqual(tar.extractfile("data/recovery.key").read(), KEY)
        self.assertFalse(any("private-" in line for line in self.messages))
        self.assertFalse(any((self.root / "Home_Assistant").iterdir()))
        self.assertEqual(filelayout.records(self.root, KEY), [])
        self.assertEqual(previous.read_bytes(), b"ordinary data")
        self.assertEqual((photos / "ok.jpg").read_bytes(), b"readable")

    def test_wide_date_kept_in_report_and_copy_verified(self):
        source = self.source / "future.bin"
        source.write_bytes(b"readable")
        original = source.stat()
        future = 15_021_158_400_000_000_017
        meta = rescue._meta

        def wide(st):
            values = meta(st)
            if os.path.samestat(st, original):
                return (*values[:2], future, *values[3:])
            return values

        with patch("rescue._meta", wide):
            result = self.engine.rescue(self.target)
        directory = Path(result["folder"])
        self.assertEqual(result["skipped"], 0)
        self.assertEqual(json.loads((directory / "Soubory.jsonl").read_bytes())["mtime_ns"], future)
        self.assertEqual(source.stat().st_mtime_ns, original.st_mtime_ns)
        self.engine.check()
        self.assertEqual(self.engine.test_restore(), dict(targets=1, files=1, bytes=8))

    def test_rescue_only_checks_survive_source_loss_and_never_create_history(self):
        (self.source / "good.txt").write_bytes(b"readable")
        (self.source / "bad:name").write_bytes(b"bad")
        summary = self.engine.rescue(self.target)
        self.engine.rescues[self.target] = [summary["folder"]]
        self.mounts.pop(str(self.source))
        self.engine.check()
        self.assertEqual(self.engine.test_restore(), dict(targets=1, files=1, bytes=8))
        self.assertEqual(self.engine.history(), [])
        archive = Path(summary["archive"])
        archive.write_bytes(b"X" * archive.stat().st_size)
        with self.assertRaises(RuntimeError):
            self.engine.check()
        self.assertEqual(self.engine.history(), [])

    def test_missing_older_rescue_is_reported_even_with_newer_copy_present(self):
        (self.source / "good.txt").write_bytes(b"readable")
        known = [self.engine.rescue(self.target)["folder"] for _ in range(2)]
        self.engine.rescues[self.target] = known
        self.engine.check()
        Path(known[0]).rename(self.home / "missing")
        with self.assertRaisesRegex(RuntimeError, "missing"):
            self.engine.check()
        with self.assertRaisesRegex(RuntimeError, "missing"):
            self.engine.test_restore()

    def test_stop_on_widespread_or_nonlocal_errors(self):
        files = {f"private-{i}" for i in range(105)}
        for name in files:
            (self.source / name).touch()
        for code, message in [(errno.EINVAL, "Too many"), (errno.ENODEV, "unavailable")]:
            with self.redirect_stats(files, code), self.assertRaisesRegex(RuntimeError, message):
                self.engine.rescue(self.target)
        self.assertFalse(self.exports)
        self.assertFalse(list(self.root.rglob("Vysledek.json")))

    def test_destination_read_failure_never_marks_a_file_verified(self):
        (self.source / "private-file").write_bytes(b"must verify")
        original = rescue._Tree.file

        @contextmanager
        def fail(tree, name, *args, **kwargs):
            if name.endswith(".part") and not kwargs.get("write"):
                raise OSError(errno.EIO, "Destination failed", "private-file")
            with original(tree, name, *args, **kwargs) as stream:
                yield stream

        with patch.object(rescue._Tree, "file", fail), self.assertRaisesRegex(RuntimeError, "Rescue copy failed") as err:
            self.engine.rescue(self.target)
        self.assertNotIn("private-file", str(err.exception))
        self.assertFalse(list(self.root.rglob("Vysledek.json")))
        report, = self.root.rglob("Soubory.jsonl")
        self.assertEqual(report.read_bytes(), b"")
        self.assertFalse(list(self.root.rglob("private-file")))
        self.assertEqual(len(list(self.root.rglob("*.tar"))), 1)

    def test_one_unreadable_payload_and_one_changed_during_export(self):
        (self.source / "private-file").write_bytes(b"broken")
        changed = self.source / "changed"
        changed.write_bytes(b"first")
        (self.source / "other").write_bytes(b"good")
        original = rescue._Tree.file

        @contextmanager
        def fail(tree, name, *args, **kwargs):
            if tree.path == self.source and name == "private-file":
                raise OSError(errno.EIO, "Read error", name)
            with original(tree, name, *args, **kwargs) as stream:
                yield stream

        def change(*args, **kwargs):
            changed.write_bytes(b"new")
            return self.export(*args, **kwargs)

        with patch.object(rescue._Tree, "file", fail), patch("engine.create_archive", change):
            summary = self.engine.rescue(self.target)
        self.assertEqual((summary["files"], summary["bytes"], summary["skipped"]), (1, 4, 2))
        self.assertEqual(json.loads((Path(summary["folder"]) / "Soubory.jsonl").read_bytes())["path"], "other")
        self.assertFalse(any("private-file" in line for line in self.messages))

    def test_refuse_wrong_target_route_no_space_and_replacement(self):
        (self.source / "doc").write_bytes(b"data")
        free = shutil.disk_usage(self.dest)
        with patch("rescue.shutil.disk_usage", return_value=free._replace(free=1000)), \
                self.assertRaisesRegex(RuntimeError, "Insufficient space"):
            self.engine.rescue(self.target)
        with patch.dict(self.engine._bindings, {self.target: "a" * 64}), self.assertRaises(RuntimeError):
            self.engine.rescue(self.target)
        with patch.dict(self.engine._routes, {self.target: {"mode": "pending"}}), self.assertRaises(RuntimeError):
            self.engine.rescue(self.target)
        with self.assertRaises(ValueError):
            self.engine.rescue(str(self.source))
        self.engine.replacement = {"status": "verified"}
        with self.assertRaisesRegex(RuntimeError, "replacement"):
            self.engine.rescue(self.target)
        self.assertFalse(self.exports)

    def test_existing_archive_is_never_claimed_and_mount_swap_stops_publication(self):
        (self.source / "doc").write_bytes(b"fixture")
        previous = self.root / "Home_Assistant/ha-20260101T040000Z-12345678.tar"
        previous.write_bytes(b"pre-existing system backup")
        with patch("engine.create_archive", return_value=previous), self.assertRaises(RuntimeError):
            self.engine.rescue(self.target)
        self.assertEqual(previous.read_bytes(), b"pre-existing system backup")

        def detach(*args, **kwargs):
            archive = self.export(*args, **kwargs)
            self.mounts[self.target]["mount_id"] = "replacement"
            return archive

        with patch("engine.create_archive", detach), self.assertRaises(RuntimeError):
            self.engine.rescue(self.target)
        self.assertTrue(self.exports[0].is_file())
        self.assertFalse(list(self.root.rglob("Vysledek.json")))
        self.assertEqual(previous.read_bytes(), b"pre-existing system backup")

    def test_checksum_mismatch_leaves_only_unverified_working_copy(self):
        (self.source / "private-name").write_bytes(b"abcde")
        digest = rescue._digest

        def corrupt(stream, tick):
            if os.fstat(stream.fileno()).st_size == 5:
                return "0" * 64
            return digest(stream, tick)

        with patch("rescue._digest", corrupt), self.assertRaisesRegex(RuntimeError, "verification failed"):
            self.engine.rescue(self.target)
        report, = self.root.rglob("Soubory.jsonl")
        self.assertEqual(report.read_bytes(), b"")
        self.assertEqual(len(list(self.root.rglob("*.part"))), 1)
        self.assertFalse(list(self.root.rglob("Vysledek.json")))
        self.assertFalse(list(self.root.rglob("private-name")))
        self.assertEqual((self.source / "private-name").read_bytes(), b"abcde")


if os.environ.get("HA_RESTIC_INTEGRATION") == "1" and Path("/.dockerenv").is_file():
    import test_direct_integration as external

    class RescueUsbIntegration(external.DirectArchiveIntegrationTests):
        """Use the true direct-export client and verifier on independent tmpfs mounts."""

        test_existing_pair_to_verified_direct_backup_and_restore = None

        def api(self, path, method="GET", payload=None):
            if path == "/jobs/info" and getattr(self, "sequential", False):
                return {"jobs": [dict(uuid="test-job", done=True, reference=self.slug, errors=[])]}
            return super().api(path, method, payload)

        def test_direct_usb_archive_and_existing_pair_survive_six_bad_ntfs_entries(self):
            from test_engine import DATA, SOURCE, TARGET

            log = []
            app = Engine(DATA, lambda message, *args: log.append(message))
            app.setup(dict(source=str(SOURCE), target=str(TARGET), schedule="01:00",
                           reserve_gb=1, enabled=False, accepted=True))
            self.location = TARGET.name
            self.registered[0].update(uuid="ABCD-1234", usage="backup")
            dev = TARGET.stat().st_dev
            attrs = dict(ID_FS_UUID="abcd-1234", MAJOR=str(os.major(dev)), MINOR=str(os.minor(dev)))
            points = ["/mnt/data/supervisor/" + k + "/" + TARGET.name for k in ("mounts", "share")]
            part = dict(device="/dev/example1", mount_points=points)
            self.hardware = dict(drives=[dict(connection_bus="usb", filesystems=[part])],
                                 devices=[dict(dev_path=part["device"], attributes=attrs)])
            app.set_archive(dict(action="usb", target=str(TARGET)))
            good = SOURCE / "photos" / "good.jpg"
            good.parent.mkdir()
            good.write_bytes(b"last healthy version")
            self.run_parallel_backup(app, str(TARGET))
            before = app.history()
            original = TARGET / "Zalohy" / before[0]["archive"]
            before_hash = hashlib.sha256(original.read_bytes()).digest()
            good.write_bytes(b"readable replacement")
            damaged = {f"private-{i}.jpg" for i in range(4)} | {f"private-{i}.mp4" for i in range(2)}
            for name in damaged:
                (good.parent / name).write_bytes(b"invalid NTFS record")
            self.sequential = True
            with RescueTests.redirect_stats(self, damaged, errno.EINVAL):
                result = app.rescue(str(TARGET))
            self.assertEqual(self.exports, [self.location, self.location])
            self.assertEqual(result["skipped"], 6)
            self.assertEqual(result["files"], 1)
            self.assertEqual((Path(result["folder"]) / "Data/media/source/photos/good.jpg").read_bytes(),
                             good.read_bytes())
            self.assertEqual(Path(result["archive"]).read_bytes(), self.content)
            self.assertTrue(os.path.samestat(Path(result["archive"]).stat(), self.original))
            self.assertEqual(hashlib.sha256(original.read_bytes()).digest(), before_hash)
            self.assertEqual(app.history(), before)
            self.assertEqual(len(list((TARGET / "Zalohy/Home_Assistant").iterdir())), 1)
            self.assertFalse(any("private-" in line for line in log))
            app.check()
