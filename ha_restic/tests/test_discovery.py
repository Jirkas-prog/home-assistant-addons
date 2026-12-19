"""Local drive discovery, identity checks and explicit Share registration."""
import http.client
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import discovery
import server


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.scan = discovery.DriveDiscovery()
        self.part = dict(device="/dev/sdb1", id="private-block-id", size=5_999_947_571_200,
                         name="Archive", system=False, mount_points=[])
        self.drive = dict(model="USB Example", connection_bus="usb", size=6_000_000_000_000,
                          serial="private-serial", id="private-drive-id", filesystems=[self.part])
        self.attrs = dict(ID_FS_TYPE="ntfs", ID_FS_UUID="ABCD123456789012",
                          MAJOR="8", MINOR="17")
        self.hw = dict(drives=[self.drive], devices=[
            dict(subsystem="block", dev_path=self.part["device"], attributes=self.attrs)])
        self.volume = dict(device=self.part["device"], uuid=self.attrs["ID_FS_UUID"],
                           filesystem="ntfs", label="Archive", size=self.part["size"],
                           read_only=False, mountable=True)
        self.registered = []
        self.api = self.enterContext(patch("discovery.supervisor._api", side_effect=self.respond))
        self.share = self.enterContext(patch("discovery.Path")).return_value
        self.share.iterdir.return_value = []

    def respond(self, path, method="GET", body=None):
        if method == "POST":
            self.assertEqual(path, "/mounts")
            return {}
        return {"/hardware/info": self.hw,
                "/host/disks": {"disks": [{"partitions": [self.volume]}]},
                "/mounts": {"mounts": self.registered}}[path]

    def snapshot(self, mounts=None):
        return self.scan._inventory(*self.scan._read(), mounts or {})[0]

    def first(self, mounts=None):
        return self.snapshot(mounts)["drives"][0]["partitions"][0]

    def payload(self):
        return dict(token=self.first()["mount_token"], name="Backup_01")

    def writes(self):
        return [c for c in self.api.call_args_list if c.args[1:2] == ("POST",)]

    def test_passive_inventory_masks_system_drive_and_private_identifiers(self):
        boot = dict(device="/dev/nvme0n1p1", name="hassos-boot", mount_points=[])
        self.hw["drives"].append(dict(model="System", filesystems=[boot, dict(self.part)]))
        result = self.snapshot()
        self.assertEqual([d["model"] for d in result["drives"]], ["USB Example"])
        self.assertEqual(result["drives"][0]["size"], self.drive["size"])
        self.assertEqual(result["drives"][0]["bus"], "usb")
        part = result["drives"][0]["partitions"][0]
        self.assertEqual(part["status"], "unmounted")
        self.assertEqual(part["filesystem"], "ntfs")
        self.assertRegex(part["mount_token"], r"^[0-9a-f]{64}$")
        for value in (self.drive["serial"], self.drive["id"], self.part["id"],
                      self.volume["uuid"], self.part["device"]):
            self.assertNotIn(value, json.dumps(result))
        boot.update(name="", mount_points=["/mnt/data"])
        self.assertEqual(len(self.snapshot()["drives"]), 1)
        self.assertEqual(self.writes(), [])

    def test_loop_is_not_a_physical_destination(self):
        self.part["device"] = self.volume["device"] = "/dev/loop0"
        self.assertEqual(self.snapshot()["drives"], [])

    def test_mount_paths_and_device_numbers_determine_usage(self):
        for path, writable, expected in (("/media/photos", False, "media"),
                                         ("/share/backup", False, "readonly"),
                                         ("/share/backup", True, "writable")):
            with self.subTest(path=path, writable=writable):
                self.part["mount_points"] = ["/mnt/data/supervisor" + path]
                p = self.first({path: dict(dev=123, writable=writable)})
                self.assertEqual((p["path"], p["status"]), (path, expected))
                self.assertNotIn("mount_token", p)
        self.part["mount_points"] = []
        with patch("discovery.os.makedev", create=True, return_value=123) as make:
            p = self.first({"/share/archive": dict(dev=123, writable=True)})
            make.assert_called_with(8, 17)
            self.assertEqual(p["status"], "writable")
            self.assertNotIn("mount_token", p)

    def test_unsafe_volumes_never_receive_an_action(self):
        for change in (dict(read_only=True), dict(mountable=False), dict(uuid=""),
                       dict(size=1), dict(filesystem="unknown"), dict(uuid="changed")):
            with self.subTest(change=change), patch.dict(self.volume, change):
                self.assertNotIn("mount_token", self.first())
        self.part["mount_points"] = ["/mnt/other"]
        self.assertEqual(self.first()["status"], "in_use")
        self.assertNotIn("mount_token", self.first())

    def test_missing_manager_access_still_shows_drive(self):
        self.api.side_effect = [self.hw, RuntimeError("access denied")]
        result = self.snapshot()
        self.assertFalse(result["can_mount"])
        p = result["drives"][0]["partitions"][0]
        self.assertEqual(p["filesystem"], "ntfs")
        self.assertNotIn("mount_token", p)
        self.assertEqual(self.writes(), [])

    def test_confirmation_mounts_only_a_freshly_revalidated_share(self):
        payload = self.payload()
        self.assertFalse(self.writes())
        self.api.reset_mock()
        self.scan.mount(payload, {})
        self.assertEqual(self.api.call_args_list, [
            call("/hardware/info"), call("/host/disks"), call("/mounts"),
            call("/mounts", "POST", dict(type="disk", name="Backup_01", usage="share",
                                          read_only=False, uuid=self.volume["uuid"],
                                          device=self.part["device"]))])

    def test_changed_drive_or_registered_volume_rejects_stale_confirmation(self):
        payload = self.payload()
        for record, change in ((self.drive, dict(serial="replacement")),
                               (self.drive, dict(id="replacement")),
                               (self.volume, dict(read_only=True)),
                               (self.volume, dict(mountable=False)),
                               (self.part, dict(mount_points=["/mnt/other"]))):
            with self.subTest(change=change), patch.dict(record, change):
                with self.assertRaises(ValueError):
                    self.scan.mount(payload, {})
        self.registered.append(dict(name="AlreadyRegistered", uuid=self.volume["uuid"]))
        with self.assertRaises(ValueError):
            self.scan.mount(payload, {})
        self.assertEqual(self.writes(), [])

    def test_rejects_unsafe_names_untrusted_fields_and_collisions(self):
        payload = self.payload()
        self.api.reset_mock()
        for change in (dict(name=""), dict(name="../other"), dict(name="bad/path"),
                       dict(name="a" * 49), dict(name=1), dict(device="/dev/sda"),
                       dict(usage="media"), dict(token="bad"), dict(uuid="override")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.scan.mount({**payload, **change}, {})
        self.api.assert_not_called()
        self.registered.append(dict(name="BACKUP_01"))
        with self.assertRaisesRegex(ValueError, "already in use"):
            self.scan.mount(payload, {})
        self.registered.clear()
        self.share.iterdir.return_value = [Path("backup_01")]
        with self.assertRaisesRegex(ValueError, "already in use"):
            self.scan.mount(payload, {})
        self.assertEqual(self.writes(), [])

    def test_background_refresh_coalesces_calls_and_rejects_invalidated_results(self):
        started, release, finished = threading.Event(), threading.Event(), threading.Event()
        update = self.scan._update

        def delayed(revision):
            started.set()
            release.wait(5)
            update(revision)
            finished.set()

        with patch.object(self.scan, "_update", delayed):
            try:
                self.assertEqual(self.scan.info({})["status"], "pending")
                self.assertTrue(started.wait(5))
                self.assertEqual(self.scan.info({})["status"], "pending")
                self.assertFalse(finished.is_set())
                self.scan.invalidate()
            finally:
                release.set()
                self.assertTrue(finished.wait(5))
        self.assertIsNone(self.scan._cache)
        self.assertEqual(self.api.call_count, 2)
        self.scan._update(self.scan._revision)
        self.assertEqual(self.scan.info({})["status"], "ok")
        self.assertEqual(self.api.call_count, 4)
        self.api.side_effect = OSError("private diagnostic")
        self.scan._update(self.scan._revision)
        self.assertEqual(self.scan.info({}), dict(status="unavailable", drives=[], can_mount=False))

    def test_mount_requires_ingress_ui_and_an_idle_controller(self):
        control = server.Controller.__new__(server.Controller)
        control.lock = threading.RLock()
        control.engine = SimpleNamespace(replacement=None)
        control.job = {"running": False}
        control.mounting = False
        control.discovery = self.scan
        self.enterContext(patch("server.list_mounts", return_value={}))
        httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        httpd.control = control
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        body = json.dumps(self.payload())

        def post(ui=True):
            con = http.client.HTTPConnection(*httpd.server_address, timeout=5)
            try:
                headers = {"Content-Type": "application/json"}
                if ui:
                    headers["X-Restic-UI"] = "1"
                con.request("POST", "/api/mount-drive", body, headers)
                response = con.getresponse()
                response.read()
                return response.status
            finally:
                con.close()

        self.assertEqual(post(), 403)
        with patch("server.INGRESS", "127.0.0.1"):
            self.assertEqual(post(ui=False), 403)
            control.job["running"] = True
            self.assertEqual(post(), 400)
            control.job["running"] = False
            control.engine.replacement = {"status": "in_progress"}
            self.assertEqual(post(), 400)
            control.engine.replacement = None
            self.assertFalse(self.writes())
            self.assertEqual(post(), 200)
            self.assertEqual(len(self.writes()), 1)
            self.assertFalse(control.mounting)
