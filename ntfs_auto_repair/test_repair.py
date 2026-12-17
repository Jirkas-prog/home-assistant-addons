import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import server
import disks


def row(n):
    return dict(device=f"/dev/disk/by-id/usb-example-part{n}", uuid=f"TEST{n}",
                label=f"Volume {n}", model="Example", size=1000, number=f"8:{n}", generation="9")


class InterfaceTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        server.DATA = Path(temp.name)
        (server.DATA / "options.json").write_text('{"partitions":[]}')
        server.setup()
        server.restarting = False
        server.app.config.update(TESTING=True, INGRESS_PEERS={"127.0.0.1"})
        self.client = server.app.test_client()
        self.headers = {"X-NTFS-UI": "1"}

    @patch("server.inventory", return_value=[row(1), row(2)])
    @patch("server.threading.Timer")
    @patch("server.supervisor")
    def test_select_multiple_and_keep_offline(self, supervisor, timer, inventory):
        keys = [[r["device"], r["uuid"]] for r in inventory.return_value]
        response = self.client.post("/api/selection", json=keys, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        saved = supervisor.call_args.args[1]["options"]["partitions"]
        self.assertEqual([x["device"] for x in saved], [r["device"] for r in inventory.return_value])
        timer.return_value.start.assert_called_once()
        (server.DATA / "options.json").write_text(json.dumps({"partitions": saved}))
        server.setup()
        inventory.return_value = [row(1)]
        rows = self.client.get("/api/state").json["disks"]
        self.assertEqual([(r["selected"], r["online"]) for r in rows], [(True, True), (True, False)])

    @patch("server.inventory", return_value=[row(1)])
    @patch("server.supervisor")
    def test_stale_settings_and_selection_cannot_overwrite_another_window(self, supervisor, inventory):
        state = self.client.get("/api/state").json
        headers = self.headers | {"X-NTFS-Revision":state["revision"]}
        pause = {"auto":False, "language":"en"}
        self.assertEqual(self.client.post("/api/settings", json=pause, headers=headers).status_code, 200)
        old = {"auto":True,"language":"cs"}
        self.assertEqual(self.client.post("/api/settings", json=old, headers=headers).status_code, 412)
        self.assertEqual(server.settings(),pause)
        self.assertEqual(self.client.post("/api/selection",json=[],headers=headers).status_code,412)
        supervisor.assert_not_called()

    @patch("server.inventory", return_value=[row(1)])
    @patch("server.inspect_volume", return_value="clean")
    def test_confirmed_repair_only_applies_to_the_same_connection(self, inspect, inventory):
        server.selection = [row(1)]
        body = {"device":row(1)["device"],"uuid":"TEST1","action":"repair"}
        for gen in (None,"7"):
            headers = self.headers | ({"X-NTFS-Generation":gen} if gen else {})
            self.assertEqual(self.client.post("/api/action",json=body,headers=headers).status_code,409)
        inspect.assert_not_called()
        headers = self.headers | {"X-NTFS-Generation":"9"}
        self.assertEqual(self.client.post("/api/action",json=body,headers=headers).status_code,200)
        inspect.assert_called_once_with(row(1),True)

    def test_preferences_persist_and_locales_match(self):
        for lang in ("cs", "en"):
            response = self.client.post("/api/settings", json={"auto": False, "language":lang}, headers=self.headers)
            self.assertEqual(response.status_code, 200)
            server.setup()
            self.assertEqual(server.settings(), {"auto":False, "language":lang})
        lang_files = [self.client.get(f"/asset/shared/locales/{lang}.json") for lang in ("en", "cs")]
        self.assertEqual(lang_files[0].json.keys(), lang_files[1].json.keys())
        self.assertNotEqual(lang_files[0].json["disks"], lang_files[1].json["disks"])
        for res in lang_files:
            res.close()

    @patch("server.inventory", return_value=[row(1)])
    def test_unselected_and_cross_origin_blocked(self, inventory):
        body = {"device":row(1)["device"], "uuid":"TEST1", "action":"repair"}
        self.assertEqual(self.client.post("/api/action", json=body, headers=self.headers).status_code, 409)
        self.assertEqual(self.client.post("/api/action", json=body).status_code, 403)
        self.assertEqual(self.client.get("/api/state", environ_base={"REMOTE_ADDR":"192.0.2.1"}).status_code, 403)

    @patch("server.inventory", return_value=[row(1)])
    @patch("server.inspect_volume", return_value="in_use")
    def test_skip_is_recorded(self, inspect, inventory):
        server.selection = inventory.return_value
        resp = self.client.post("/api/action", json=dict(row(1), action="check"), headers=self.headers)
        self.assertEqual(resp.json["result"], "in_use")
        self.assertEqual(self.client.get("/api/state").json["events"][0]["result"], "in_use")


class DiskTest(unittest.TestCase):
    @patch("disks.os.open")
    @patch("disks.os.stat")
    @patch("disks.command")
    def test_busy_never_writes(self, command, metadata, open_device):
        import errno, stat
        metadata.return_value = Mock(st_mode=stat.S_IFBLK, st_rdev=os.makedev(8,1))
        open_device.side_effect = OSError(errno.EBUSY, "in use")
        self.assertEqual(disks.inspect_volume(row(1), True), "in_use")
        command.assert_not_called()

    @patch("disks.inventory", return_value=[row(1)])
    @patch("disks.os.close")
    @patch("disks.os.open", return_value=4)
    @patch("disks.os.stat")
    def test_repair_only_on_confirmed_dirty_ntfs(self, metadata, opened, closed, inventory):
        import stat
        metadata.return_value = Mock(st_mode=stat.S_IFBLK, st_rdev=os.makedev(8,1))
        for probe, write, outcome, expected in [(14, True, "hibernated", False),
                 (15, False, "dirty", False), (15, True, "repaired", True), (13, True, "check_error", False)]:
            responses = [Mock(returncode=0, stdout="TYPE=ntfs\nUUID=TEST1"),
                         Mock(returncode=probe, stdout="", stderr="")]
            responses.extend([Mock(returncode=0), Mock(returncode=0), Mock(returncode=0, stdout="Volume Flags: 0x0000")])
            with patch("disks.command", side_effect=responses) as cmd:
                self.assertEqual(disks.inspect_volume(row(1), write), outcome)
                self.assertEqual(any(c.args[0] == "ntfsfix" for c in cmd.call_args_list), expected)

    @patch("disks.inventory", return_value=[row(1)])
    @patch("disks.device_access_error", return_value=None)
    def test_isolated_volume_mirror_recovery(self, access, inventory):
        probe = Mock(returncode=13, stdout="", stderr=disks.MIRROR_MESSAGE)
        preview = ("Mounting volume... FAILED\nAttempting to correct errors... \nProcessing $MFT and $MFTMirr...\n"
                   "Reading $MFT... OK\nReading $MFTMirr... OK\nComparing $MFTMirr to $MFT... FAILED\n"
                   "Correcting differences in $MFTMirr record 3...OK\n"
                   "Processing of $MFT and $MFTMirr completed successfully.\n"
                   "Setting required flags on partition... OK\nGoing to empty the journal ($LogFile)... OK\n")
        errors = "\n".join([disks.MIRROR_MESSAGE] * 2 + ["Remount failed: I/O error"])
        cases = [(False, "", None, 0, "mirror_difference", False),
                 (True, "", None, 0, "mirror_repaired", True),
                 (True, "", "in_use", 0, "in_use", False),
                 (True, "\nFailed to read block", None, 0, "check_error", False),
                 (True, "", None, 1, "repair_error", True)]
        for repair, extra, busy, flags, expected, writes in cases:
            with self.subTest(expected=expected):
                access.side_effect = [None, busy]
                responses = [Mock(returncode=0, stdout="TYPE=ntfs\nUUID=TEST1"), probe,
                             Mock(returncode=1, stdout=preview + extra, stderr=errors),
                             Mock(returncode=0), Mock(returncode=0),
                             Mock(returncode=0, stdout=f"Volume Flags: {flags:#x}")]
                with patch("disks.command", side_effect=responses) as cmd:
                    self.assertEqual(disks.inspect_volume(row(1), repair), expected)
                    self.assertEqual(any(c.args[:2] == ("ntfsfix", "-d") for c in cmd.call_args_list), writes)


if __name__ == "__main__":
    unittest.main()
