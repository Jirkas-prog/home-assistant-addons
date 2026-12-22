"""Synthetic Supervisor inventory and temporary files only. No mounts are created."""
from contextlib import nullcontext
import os
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import filecopy
import localfolders


TABLE = r"""11 1 8:1 /data/media /media ro - ext4 /dev/example ro
12 1 8:1 /data/share /share rw - ext4 /dev/example rw
20 11 8:1 /sub /media/sub/alias rw - ext4 /dev/example rw
21 11 0:80 / /media/NAS\040one rw - cifs //example/NAS rw
22 12 8:2 / /share/USB rw - ext4 /dev/example2 rw
23 12 0:42 / /share/Auto rw - autofs systemd-1 rw
24 1 8:1 / /media_other/visible rw - ext4 /dev/example rw
"""


class LocalFolderTests(unittest.TestCase):
    def setUp(self):
        self.table = self.enterContext(patch.object(localfolders, "_MOUNTINFO"))
        self.table.read_text.return_value = TABLE
        self.api = self.enterContext(patch("localfolders.supervisor._api"))
        self.api.return_value = {"mounts": [
            {"name": "offline", "usage": "media", "type": "disk", "state": "inactive"},
            {"name": "Network", "usage": "share", "type": "cifs"},
            {"name": "USB", "usage": "backup", "type": "disk"},
            {"name": "Disconnected", "usage": "backup", "type": "disk", "state": "inactive"},
        ]}
        self.restored = self.enterContext(patch("localfolders._restored", return_value=False))

    def test_only_local_data_filesystem_and_live_root_mount_ids_are_offered(self):
        fake_os = SimpleNamespace(
            O_DIRECTORY=1, O_NOFOLLOW=2, O_RDONLY=0, open=Mock(side_effect=lambda path, _: path),
            stat=Mock(return_value=SimpleNamespace(st_mode=stat.S_IFDIR, st_dev=10)),
            fstat=Mock(side_effect=lambda fd: SimpleNamespace(st_dev=10 if fd == "/share" else 20)),
            close=Mock(),
        )
        with patch.object(localfolders, "os", fake_os), \
                patch("localfolders.mount_id", side_effect={"/media": "11", "/share": "12"}.get), \
                patch("localfolders.shutil.disk_usage", return_value=SimpleNamespace(total=100, free=60)):
            self.assertEqual(localfolders.local_mounts(), {
                "/share": dict(path="/share", filesystem="ext4", dev=10, mount_id="12",
                               writable=False, local_folder=True, volume=None, total=100, free=60)})
            self.assertEqual(fake_os.close.call_count, 2)
            self.table.read_text.return_value = TABLE.replace("12 1 ", "98 1 ")
            self.assertEqual(localfolders.local_mounts(), {})
            self.table.read_text.return_value = TABLE.replace("12 1 8:1 /data/share /share ",
                                                              "12 1 8:1 /data/share /other ")
            self.assertEqual(localfolders.local_mounts(), {})
            self.table.read_text.return_value = TABLE.replace("ext4", "cifs")
            self.assertEqual(localfolders.local_mounts(), {})
        self.api.assert_not_called()

    def test_mounts_and_configured_paths_are_relative_and_scoped(self):
        known = {"/media", "/share", "/media/Data", "/share/Target", "/media/sub/configured"}
        media = localfolders.exclusions("/media", known)
        share = localfolders.exclusions("/share", known)
        self.assertTrue({"Data", "offline", "NAS one", "sub/alias", "sub/configured"} <= media)
        self.assertFalse({"USB", "Target", "visible", "Network", "sub", "Disconnected"} & media)
        self.assertTrue({"Target", "USB", "Network", "Auto", "Disconnected"} <= share)
        self.assertNotIn("offline", share)
        for paths in (media, share):
            self.assertTrue({"ResticBackup", "Zalohy", "$RECYCLE.BIN", ".Trash"} <= paths)
            self.assertFalse(any(path.startswith("/") or ".." in path.split("/") for path in paths))
        self.api.assert_called_with("/mounts")
        self.api.reset_mock()
        self.assertEqual(localfolders.exclusions("/share/USB", known), set())
        self.api.assert_not_called()

    def test_unavailable_or_invalid_inventory_fails_closed(self):
        for response in ({}, {"mounts": None}, {"mounts": [{}]}, {"mounts": ["USB"]},
                         {"mounts": [{"name": "../wrong", "usage": "media"}]},
                         {"mounts": [{"name": "USB", "usage": "unsupported"}]}):
            with self.subTest(response=response), self.assertRaises(RuntimeError):
                self.api.return_value = response
                localfolders.exclusions("/media", set())
        self.api.side_effect = TimeoutError
        with self.assertRaises(RuntimeError):
            localfolders.exclusions("/share", set())
        self.api.side_effect = None
        self.api.return_value = {"mounts": []}
        with self.assertRaises(RuntimeError):
            localfolders.exclusions("/media", {"/media/../other"})
        for value in ("", "broken", "1 2 3 4 5 6 - bad"):
            self.table.read_text.return_value = value
            with self.assertRaises(RuntimeError):
                localfolders.exclusions("/media", set())
            self.assertEqual(localfolders.local_mounts(), {})

    def test_excluded_restore_path_is_never_probed(self):
        self.assertIn("restored", localfolders.exclusions("/share", {"/share/restored"}))
        self.restored.assert_not_called()

    def test_no_mount_id_is_an_error(self):
        with patch("localfolders.Path") as path:
            path.return_value.read_text.return_value = "pos:\t0\nmnt_id:\t123\n"
            self.assertEqual(localfolders.mount_id(5), "123")
            path.return_value.read_text.return_value = "pos:\t0\n"
            with self.assertRaises(RuntimeError):
                localfolders.mount_id(5)

    def test_only_an_excluded_distinct_disk_allows_share_target_overlap(self):
        # These paths are purely lexical. Every device operation is a mock.
        source = SimpleNamespace(dev=1, local_id="11", mounts={"disk"})
        tree = SimpleNamespace(dev=2, directory=lambda: nullcontext(1000))
        writer = SimpleNamespace(source=Path("/share"), root=Path("/share/disk/Zalohy/share"), tree=tree)
        def table(ids):
            ids[Path("/share/disk")] = "22"
            return {Path("/share/disk"): {"ext4", "autofs"}}
        def allowed(ignore):
            return filecopy.FileCopy._separate_share_target(writer, source, ignore)
        disk = SimpleNamespace(st_dev=2)
        with patch("filecopy.storage._mount_types", side_effect=table), \
                patch("localfolders.mount_id", return_value="22") as mid, \
                patch("filecopy.os.fstat", return_value=disk), patch.object(Path, "lstat", return_value=disk):
            self.assertTrue(allowed({"disk"}))
            self.assertFalse(allowed({"disk/Zalohy"}))
            mid.return_value = "23"
            self.assertFalse(allowed({"disk"}))
            mid.return_value = "22"
            tree.dev = 1
            self.assertFalse(allowed({"disk"}))
            tree.dev = 2
            writer.root = Path("/share/disk/other/share")
            self.assertFalse(allowed({"disk"}))
            writer.root = Path("/share/disk/Zalohy/share")
            source.mounts.clear()
            self.assertFalse(allowed({"disk"}))


class ArchiveFolderTests(unittest.TestCase):
    """The native tar writer only filters mounts registered for the exact root."""

    def setUp(self):
        self.table = self.enterContext(patch.object(localfolders, "_MOUNTINFO"))
        self.rows = "\n".join(TABLE.splitlines()[:2]) + r"""
30 11 0:80 / /media/Photos rw - autofs systemd-1 rw
31 30 8:3 / /media/Photos rw - ext4 /dev/example3 rw
32 11 0:82 / /media/Network rw - nfs4 example:/media rw
33 12 8:2 / /share/Output rw - ntfs3 /dev/example2 rw
"""
        self.table.read_text.return_value = self.rows
        self.inventory = [
            dict(name="Photos", type="disk", usage="media"),
            dict(name="Network", type="nfs", usage="media"),
            dict(name="Output", type="disk", usage="share"),
            dict(name="ResticHA_123", type="cifs", usage="backup"),
            dict(name="Sleeping", type="disk", usage="media", state="inactive"),
        ]
        self.api = self.enterContext(patch("localfolders.supervisor._api",
                                           return_value={"mounts": self.inventory}))
        self.roots = {"/media": dict(dev=1, mount_id="11"), "/share": dict(dev=1, mount_id="12")}
        self.enterContext(patch("localfolders.local_mounts", return_value=self.roots))
        self.entries = []
        self.fake = SimpleNamespace(
            O_DIRECTORY=1, O_NOFOLLOW=2, O_RDONLY=0, open=Mock(side_effect=lambda path, _: path),
            fstat=Mock(return_value=SimpleNamespace(st_dev=1)), close=Mock(),
            scandir=Mock(side_effect=lambda fd: nullcontext(self.entries)))
        self.enterContext(patch.object(localfolders, "os", self.fake))
        self.mid = self.enterContext(patch("localfolders.mount_id", side_effect={"/media": "11", "/share": "12"}.get))
        self.configured = {"/media", "/share", "/media/Photos", "/media/Sleeping", "/share/Output"}

    def test_exact_official_exclusions_and_independent_preferences(self):
        self.assertTrue(localfolders.archive_allowed("media", self.configured))
        self.assertTrue(localfolders.archive_allowed("share", self.configured))
        self.assertEqual(self.fake.close.call_count, 2)
        self.api.assert_called_with("/mounts")
        # A registered Backup target bound below Share is not a Share mount.
        self.inventory[2]["usage"] = "backup"
        self.assertFalse(localfolders.archive_allowed("share", self.configured))
        self.assertFalse(localfolders.archive_allowed("share", set()))
        self.assertTrue(localfolders.archive_allowed("media", self.configured))
        self.table.read_text.return_value = self.rows.split("33 12")[0]
        self.assertFalse(localfolders.archive_allowed("share", self.configured))
        self.entries.append(SimpleNamespace(name="Output"))
        self.assertFalse(localfolders.archive_allowed("share", set()))

    def test_unknown_nested_stacked_same_device_and_disguised_mounts(self):
        for extra in ("34 11 8:1 /outside /media/sub/alias rw - ext4 /dev/example rw",
                      "34 31 8:2 / /media/Photos/alias rw - ext4 /dev/example2 rw",
                      "34 31 8:3 / /media/Photos rw - ext4 /dev/example3 rw",
                      "34 11 0:9 / /media/Auto rw - autofs systemd-1 rw",
                      "34 11 8:2 / /media rw - ext4 /dev/example2 rw"):
            with self.subTest(extra=extra):
                self.table.read_text.return_value = self.rows + extra
                self.assertFalse(localfolders.archive_allowed("media", self.configured))
        for altered in ("8:1 /", "8:3 /subvolume"):
            self.table.read_text.return_value = self.rows.replace("8:3 /", altered)
            self.assertFalse(localfolders.archive_allowed("media", self.configured))
        self.table.read_text.return_value = self.rows.replace("nfs4", "ext4")
        self.assertFalse(localfolders.archive_allowed("media", self.configured))

    def test_reserved_names_and_offline_jobs_cannot_be_ignored(self):
        for name in ("Zalohy", "resticbackup"):
            self.entries[:] = [SimpleNamespace(name=name)]
            self.assertFalse(localfolders.archive_allowed("share", self.configured))
        self.entries.clear()
        for path in ("/share/Old", "/share/output", "/share/Output/child", "../bad", ""):
            with self.subTest(path=path):
                self.assertFalse(localfolders.archive_allowed("share", {path}))
        self.inventory[2]["type"] = "cifs"
        self.assertFalse(localfolders.archive_allowed("share", self.configured))
        self.inventory.pop()
        self.assertFalse(localfolders.archive_allowed("media", self.configured))

    def test_unavailable_inventory_or_unstable_local_mount_never_approves(self):
        for folder in ("", "/media", "config", "media/Photos", None):
            self.assertFalse(localfolders.archive_allowed(folder, self.configured))
        self.api.assert_not_called()
        for invalid in ({}, {"mounts": None}, {"mounts": [None]}, {"mounts": self.inventory * 2},
                        {"mounts": [*self.inventory, dict(name="other", usage="media", type="bind")]}):
            self.api.return_value = invalid
            self.assertFalse(localfolders.archive_allowed("media", self.configured))
        self.api.side_effect = TimeoutError
        self.assertFalse(localfolders.archive_allowed("media", self.configured))
        self.api.side_effect = None
        self.api.return_value = {"mounts": self.inventory}
        self.table.read_text.return_value = ""
        self.assertFalse(localfolders.archive_allowed("media", self.configured))
        self.table.read_text.return_value = self.rows
        self.fake.scandir.side_effect = PermissionError
        self.assertFalse(localfolders.archive_allowed("media", self.configured))
        self.fake.scandir.side_effect = lambda _: nullcontext([])
        self.mid.side_effect = lambda _: "changed"
        self.assertFalse(localfolders.archive_allowed("media", self.configured))
        self.roots.clear()
        self.assertFalse(localfolders.archive_allowed("media", self.configured))


@unittest.skipUnless(sys.platform == "linux", "HA OS file descriptors require Linux")
class LocalCopyTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = base / "media"
        self.root = base / "backup"
        self.source.mkdir()
        self.root.mkdir()
        fd = os.open(self.source, os.O_DIRECTORY | os.O_RDONLY)
        try:
            self.mid = localfolders.mount_id(fd)
        finally:
            os.close(fd)
        self.enterContext(patch.object(localfolders, "ROOTS", frozenset({str(self.source)})))
        self.local = self.enterContext(patch("localfolders.local_mounts", return_value={
            str(self.source): dict(dev=self.source.stat().st_dev, mount_id=self.mid)}))
        self.enterContext(patch("localfolders.supervisor._api", return_value={"mounts": []}))
        self.writer = filecopy.FileCopy(self.root, self.source, lambda: None, lambda *args: None, b"k" * 32)

    def prepare(self, n):
        ignores = localfolders.exclusions(str(self.source), set())
        return self.writer.prepare(f"{n:032x}", f"2026-01-01_120000-{n:08x}",
                                   {self.source / item for item in ignores})

    def save(self, n):
        result = self.prepare(n)
        self.writer.apply()
        self.writer.recover({f"{i:032x}" for i in range(1, n + 1)})
        self.writer.verify(f"{n:032x}")
        return result

    def test_empty_generation_and_disappearance_keep_previous_contents_recoverable(self):
        self.assertEqual(self.save(1)["files"], 0)
        self.assertEqual(self.writer.sample(f"{1:032x}"), {"files": 0, "bytes": 0})
        file = self.source / "document"
        file.write_bytes(b"old")
        self.assertEqual(self.save(2)["files"], 1)
        file.unlink()
        self.assertEqual(self.save(3)["deleted"], 1)
        self.writer.verify(f"{2:032x}")
        out = self.source.parent / "restored"
        out.mkdir()
        self.writer.restore(f"{2:032x}", out)
        self.assertEqual((out / "document").read_bytes(), b"old")
        file.touch()
        self.save(4)
        with self.assertRaisesRegex(RuntimeError, "No nonempty file"):
            self.writer.sample(f"{4:032x}")

    def test_symlinks_are_skipped_only_in_local_roots_and_at_any_depth(self):
        (self.source / "nested").mkdir()
        (self.source / "nested/document").write_text("ok")
        (self.source / "link:to-backups").symlink_to(self.root)
        (self.source / "nested/broken").symlink_to("missing")
        self.assertEqual(self.save(1)["files"], 1)
        self.assertEqual([p.name for p in (self.root / "Aktualni/nested").iterdir()], ["document"])
        with patch.object(localfolders, "ROOTS", frozenset()), self.assertRaises(RuntimeError):
            list(filecopy._Tree(self.source).walk(set()))

    def test_skip_only_a_marked_restore_folder(self):
        folder = self.source / "restored"
        folder.mkdir()
        marker = folder / ".ha-restic-restore"
        marker.symlink_to(self.root)
        self.assertNotIn("restored", localfolders.exclusions(str(self.source), set()))
        marker.unlink()
        marker.touch()
        self.assertIn("restored", localfolders.exclusions(str(self.source), set()))

    def test_late_same_device_bind_is_rejected_before_access(self):
        folder = self.source / "nested"
        folder.mkdir()
        file = self.source / "file"
        file.write_text("test")
        tree = filecopy._Tree(self.source)
        def changed(fd):
            return self.mid if os.fstat(fd).st_ino == self.source.stat().st_ino else "other"
        with patch("localfolders.mount_id", side_effect=changed):
            with self.assertRaisesRegex(RuntimeError, "mount changed"), tree.directory("nested"):
                self.fail("Entered a nested mount")
            with self.assertRaisesRegex(RuntimeError, "mount changed"), tree.file("file", source=True):
                self.fail("Read a mounted file")
            with self.assertRaisesRegex(RuntimeError, "mount changed"):
                list(tree.walk(set()))

    def test_root_replaced_after_prepare_aborts_without_changing_previous_generation(self):
        file = self.source / "file"
        file.write_bytes(b"good")
        self.save(1)
        file.write_bytes(b"new")
        self.prepare(2)
        self.local.return_value[str(self.source)]["mount_id"] = "changed"
        with self.assertRaisesRegex(RuntimeError, "mount changed"):
            self.writer.preflight_read()
        with self.assertRaisesRegex(RuntimeError, "mount changed"):
            self.writer.apply()
        self.writer.verify(f"{1:032x}")
        self.assertEqual((self.root / "Aktualni/file").read_bytes(), b"good")
