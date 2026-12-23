"""Exercise the volume-specific recovery grant and interrupted-write barrier."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mirror
import server
from test_repair import row


class MirrorApproval(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.drive = row(1)
        self.rows = [self.drive]
        for name, value in (("DATA", Path(tmp.name)), ("inventory", lambda: self.rows),
                            ("restarting", False)):
            stub = patch.object(server, name, value)
            stub.start()
            self.addCleanup(stub.stop)
        (server.DATA / "options.json").write_text(json.dumps({"partitions": self.rows}))
        server.setup()
        server.app.config.update(TESTING=True, INGRESS_PEERS={"127.0.0.1"})
        self.client = server.app.test_client()
        self.body = dict(device=self.drive["device"], uuid=self.drive["uuid"], confirmation=self.drive["uuid"],
                         risk=True, enabled=True)
        self.headers = {"X-NTFS-UI": "1", "X-NTFS-Revision": self.state()["revision"],
                        "X-NTFS-Generation": self.drive["generation"]}

    def state(self):
        return self.client.get("/api/state").json

    def post(self, data=None, headers=None):
        return self.client.post("/api/mirror", json=data or self.body, headers=headers or self.headers).status_code

    def test_require_exact_approval_and_unique_device(self):
        self.assertFalse(self.state()["disks"][0]["mirror_auto"])
        for bad in (dict(risk=False), dict(risk=1), dict(confirmation=""), dict(extra=True)):
            self.assertEqual(self.post(self.body | bad), 400)
        for header, code in (("X-NTFS-Generation", 409), ("X-NTFS-Revision", 412), ("X-NTFS-UI", 403)):
            self.assertEqual(self.post(headers={k:v for k,v in self.headers.items() if k != header}), code)
        for self.rows in ([], [self.drive, self.drive], [row(2)], [dict(self.drive, generation="10")]):
            self.assertEqual(self.post(), 409)
        self.assertFalse(server.grants())

    def test_stale_client_offline_revocation_and_size(self):
        self.assertEqual(self.post(), 200)
        server.setup()
        self.assertEqual(self.post(), 412)
        self.assertTrue(server.mirror_allowed(self.drive))
        self.assertFalse(server.mirror_allowed(dict(self.drive, size=1)))
        self.assertFalse(server.mirror_allowed(row(2)))
        self.rows = []
        state = self.state()
        self.assertTrue(state["disks"][0]["mirror_auto"])
        self.assertEqual(self.post(dict(self.body, confirmation="", enabled=False, risk=False),
                                   {"X-NTFS-Revision":state["revision"], "X-NTFS-UI":"1"}), 200)
        self.assertFalse(server.grants())

    @patch("server.inspect_volume", return_value="mirror_extended")
    @patch("server.mirror.recover")
    def test_one_auto_scan_rechecks_consent_and_persists_barrier(self, recover, inspect):
        server.scan()
        recover.assert_not_called()
        self.assertEqual(self.post(), 200)
        for action in ("check", "repair"):
            self.assertEqual(server.perform(self.drive, action), "mirror_extended")
        recover.assert_not_called()
        server.setup()

        def run(disk, data, mark):
            mark("private.json")
            self.assertEqual(server.blocked_result(disk), "mirror_interrupted")
            return "mirror_interrupted"

        recover.side_effect = run
        server.scan()
        server.scan()
        recover.assert_called_once()
        server.setup()
        self.rows = [dict(self.drive, generation="12")]
        inspect.reset_mock()
        server.scan()
        inspect.assert_not_called()
        self.assertEqual(server.blocked_result(self.rows[0]), "mirror_interrupted")
        self.assertEqual(self.client.post("/api/action", json=dict(device=self.drive["device"], uuid="TEST1",
                                         action="repair"), headers=self.headers | {"X-NTFS-Generation":"12"}).status_code, 409)
        self.assertNotIn("private.json", str(self.state()))

    @patch("server.inspect_volume", return_value="mirror_extended")
    @patch("server.mirror.recover")
    def test_success_and_deselection(self, recover, inspect):
        def run(disk, data, mark):
            mark("saved")
            return "mirror_restored"
        recover.side_effect = run
        self.assertEqual(self.post(), 200)
        server.scan()
        server.scan()
        recover.assert_called_once()
        self.assertIsNone(server.blocked_result(self.drive))
        self.assertEqual(self.state()["events"][0]["result"], "mirror_restored")
        with patch("server.threading.Timer"), patch("server.supervisor"):
            self.assertEqual(self.client.post("/api/selection",json=[],headers={"X-NTFS-UI":"1"}).status_code,200)
        self.assertFalse(server.grants())

    def test_global_auto_off_and_lock(self):
        with server.operation:
            self.assertEqual(self.post(), 409)
        self.assertEqual(self.post(), 200)
        self.assertEqual(self.client.post("/api/settings", json=dict(auto=False,language="en"),
                                         headers={"X-NTFS-UI":"1"}).status_code, 200)
        with self.assertRaises(ValueError):
            server.mark_mirror(self.drive, "a")
        self.assertIsNone(server.blocked_result(self.drive))

    def test_short_file_header_only_in_new_area_and_reject_torn_sector(self):
        raw = bytearray(1024)
        raw[:4] = b"FILE"
        for off, value in ((4, 42), (6, 3), (20, 48), (22, 1), (24, 56), (28, 1024),
                           (42, 42), (510, 42), (1022, 42)):
            raw[off:off+2] = value.to_bytes(2, "little")
        with self.assertRaises(ValueError):
            mirror.record(raw, 0)
        self.assertEqual(len(mirror.record(raw, 120, extension=True)), 56)
        raw[510] = 0
        with self.assertRaises(ValueError):
            mirror.record(raw, 120, extension=True)
