import errno
import json
import os
import stat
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
    def setUp(self):
        # Exercise the real _exclusive, _verified and tool wrappers. No real
        # device, inventory or subprocess is involved in these tests.
        self.item = row(1)
        self.fd = 41
        self.commands = []
        self.answers = []
        self.inventory = self.enterContext(patch("deep.inventory", return_value=[self.item]))
        self.proc = self.enterContext(patch("subprocess.run", side_effect=self.invoke))
        self.open = self.enterContext(patch("os.open", return_value=self.fd))
        self.close = self.enterContext(patch("os.close"))
        self.sync = self.enterContext(patch("os.fsync"))
        metadata = Mock(st_mode=stat.S_IFBLK, st_rdev=1234)
        self.enterContext(patch("os.stat", return_value=metadata))
        self.fstat = self.enterContext(patch("os.fstat", return_value=metadata))
        self.enterContext(patch("os.major", return_value=8, create=True))
        self.enterContext(patch("os.minor", return_value=1, create=True))
        self.enterContext(patch("os.O_NONBLOCK", 2048, create=True))

    def invoke(self, args, **kwargs):
        self.open.assert_called_once()
        self.close.assert_not_called()
        self.assertEqual(kwargs["pass_fds"], (self.fd,))
        self.assertEqual(args[-1], f"/proc/self/fd/{self.fd}")
        if args[0] == "blkid":
            return Mock(returncode=0, stdout="TYPE=ntfs\nUUID=TEST1")
        self.commands.append(args[:-1])
        return self.answers.pop(0)

    def inspect(self, write, answers, outcome, *, writes=False):
        self.open.reset_mock()
        self.close.reset_mock()
        self.sync.reset_mock()
        self.answers = list(answers)
        self.commands.clear()
        self.assertEqual(disks.inspect_volume(self.item, write), outcome)
        flags = (os.O_RDWR if write else os.O_RDONLY) | os.O_EXCL | os.O_NONBLOCK
        self.open.assert_called_once_with(self.item["device"], flags)
        self.close.assert_called_once_with(self.fd)
        self.assertFalse(self.answers)
        self.assertEqual(self.commands.count(["ntfsfix", "-d"]), int(writes))
        if writes:
            self.sync.assert_called_once_with(self.fd)
        else:
            self.sync.assert_not_called()

    def test_busy_never_writes(self):
        self.open.side_effect = OSError(errno.EBUSY, "in use")
        self.assertEqual(disks.inspect_volume(self.item, True), "in_use")
        self.proc.assert_not_called()
        self.close.assert_not_called()

    def test_repair_only_on_confirmed_dirty_ntfs(self):
        clean = [Mock(returncode=0), Mock(returncode=0, stdout="Volume Flags: 0x0000")]
        dirty = [Mock(returncode=0), Mock(returncode=0, stdout="Volume Flags: 0x0001")]
        for code, result in [(14, "hibernated"), (13, "check_error"), (16, "in_use"), (19, "access")]:
            with self.subTest(probe=code):
                self.inspect(True, [Mock(returncode=code, stdout="", stderr="")], result)
        self.inspect(True, clean, "clean")
        for diagnosis in (dirty, [Mock(returncode=15)]):
            self.inspect(False, diagnosis, "dirty")
            self.inspect(True, [*diagnosis, Mock(returncode=0), *clean], "repaired", writes=True)
            self.inspect(True, [*diagnosis, Mock(returncode=1)], "repair_error", writes=True)
            self.inspect(True, [*diagnosis, Mock(returncode=0), *dirty], "repair_error", writes=True)

    def test_device_changes_before_and_after_the_write(self):
        current = [self.item]
        replacement = [dict(self.item, generation="10")]
        self.inventory.side_effect = [replacement]
        self.inspect(True, [], "identity")
        self.inventory.side_effect = [current, replacement]
        self.inspect(True, [Mock(returncode=15)], "identity")
        self.inventory.side_effect = [current, current, replacement]
        self.inspect(True, [Mock(returncode=15), Mock(returncode=0), Mock(returncode=0),
                            Mock(returncode=0, stdout="Volume Flags: 0x0000")], "repair_error", writes=True)

    def test_isolated_volume_mirror_recovery(self):
        preview = ("Mounting volume... FAILED\nAttempting to correct errors... \nProcessing $MFT and $MFTMirr...\n"
                   "Reading $MFT... OK\nReading $MFTMirr... OK\nComparing $MFTMirr to $MFT... FAILED\n"
                   "Correcting differences in $MFTMirr record 3...OK\n"
                   "Processing of $MFT and $MFTMirr completed successfully.\n"
                   "Setting required flags on partition... OK\nGoing to empty the journal ($LogFile)... OK\n")
        extended = preview.replace("record 3...OK", "record 0...OK\nCorrecting differences in $MFTMirr record 3...OK")

        def transcript(message, output):
            errors = "\n".join([message] * 2 + ["Remount failed: I/O error"])
            return [Mock(returncode=13, stdout="", stderr=message),
                    Mock(returncode=1, stdout=output, stderr=errors)]

        basic = transcript(disks.MIRROR_MESSAGE, preview)
        self.inspect(False, basic, "mirror_difference")
        self.inspect(True, transcript(disks.MIRROR_MESSAGE, preview + "\nFailed to read block"), "check_error")
        self.inspect(True, transcript(disks.MIRROR_MESSAGE, extended), "check_error")
        for flags, result in ((0, "mirror_repaired"), (1, "repair_error")):
            self.inspect(True, [*basic, Mock(returncode=0), Mock(returncode=0),
                                Mock(returncode=0, stdout=f"Volume Flags: {flags:#x}")], result, writes=True)
        for write in (False, True):
            self.inspect(write, transcript(disks.EXTENDED_MESSAGE, extended), "mirror_extended")
            self.assertEqual(self.commands, [["ntfs-3g.probe", "--readwrite"], ["ntfsfix", "-n"]])
            self.inspect(write, transcript(disks.EXTENDED_MESSAGE, preview), "mirror_unsafe")
            self.inspect(write, transcript(disks.EXTENDED_MESSAGE, extended + "\nUnexpected"), "mirror_unsafe")


if __name__ == "__main__":
    unittest.main()
