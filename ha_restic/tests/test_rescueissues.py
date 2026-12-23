"""Ingress report tests. Only synthetic data in a disposable directory."""
from email.message import Message
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str((ROOT / "ha_restic" if (ROOT / "ha_restic/app").is_dir() else ROOT) / "app"))
import filelayout
import localfolders
import rescueissues
import server

SOURCE = "/media/Photos"
KEY = b"12" * 32 + b"\n"


def post(control, body=b"{}", token="1", host=server.INGRESS, path="/api/rescue-issues"):
    handler = object.__new__(server.Handler)
    handler.client_address = (host, 0)
    handler.server = SimpleNamespace(control=control)
    handler.path = path
    handler.headers = Message()
    handler.headers["Content-Type"] = "application/json"
    handler.headers["Content-Length"] = str(len(body))
    if token:
        handler.headers["X-Restic-UI"] = token
    handler.rfile = BytesIO(body)
    handler.reply = lambda status, data: (status, data)
    return handler.do_POST()


class RescueEndpointTests(unittest.TestCase):
    def test_requires_ingress_ui_and_an_empty_json_object(self):
        control = Mock()
        with patch("server.last_issues", return_value={"ok": True}) as read:
            self.assertEqual(post(control, host="127.0.0.1")[0], 403)
            self.assertEqual(post(control, token=None)[0], 403)
            for payload in (b'{"folder":"/share/test"}', b'{"path":"../other"}', b"[]", b"null",
                            b'{"offset":100}', b'{"target":"/share/Photos"}', b" " * 8193):
                self.assertEqual(post(control, payload)[0], 400)
            self.assertEqual(post(control, path="/api/rescue-issues?name=other")[0], 400)
            read.assert_not_called()
            self.assertEqual(post(control), (200, {"ok": True}))
            read.assert_called_once_with(control)
        control.start.assert_not_called()


@unittest.skipUnless(sys.platform == "linux", "HA OS file descriptors require Linux")
class RescueIssueTests(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = home / "target"
        self.target.mkdir()
        target = str(self.target)
        fd = os.open(self.target, os.O_DIRECTORY)
        try:
            mid = localfolders.mount_id(fd)
        finally:
            os.close(fd)
        self.mounts = {target: dict(dev=self.target.stat().st_dev, mount_id=mid, writable=True)}
        self.enterContext(patch("engine.list_mounts", side_effect=lambda **kw: self.mounts))
        self.enterContext(patch("server.list_mounts", return_value={}))
        self.control = server.Controller(home / "app")
        engine = self.control.engine
        engine.key.write_bytes(KEY)
        engine._bindings[target] = filelayout.initialize(self.target, KEY)
        engine.config.update(accepted=True, source=SOURCE, target=target)
        self.folder = self.target / "Zalohy/Obnova/Zachrana-2026-01-02_010203-0123abcd"
        self.folder.mkdir()
        self.log = self.folder / "Chyby.jsonl"
        self.summary = self.folder / "Vysledek.json"
        archive = self.folder / "Home_Assistant/ha-20260102T010203Z-1234abcd.tar"
        self.saved = dict(files=19, bytes=42, skipped=3, folder=str(self.folder), archive=str(archive))
        self.report = dict(self.saved, time="2026-01-02T03:04:05+00:00", target=target,
                           sources=[SOURCE, "/share"])
        self.control.maintenance.rescue = self.report
        self.control.maintenance._remember_rescue()
        self.rows = [dict(source=SOURCE, path='a/<img src=x>.jpg', reason="read", errno=5),
                     dict(source=SOURCE, path="b/Žluťoučký.jpg", reason="read", errno=5),
                     dict(source="/share", path="export", reason="name-collision", errno=None)]
        self.write()

    def write(self):
        self.summary.write_text(json.dumps(dict(self.saved, type="rescue", archive_sha256="ab" * 32)))
        self.log.write_bytes(b"".join(json.dumps(row).encode() + b"\n" for row in self.rows))

    def refused(self):
        self.assertEqual(post(self.control), (400, {"error": "Rescue report unavailable."}))

    def test_real_counts_only_safe_fields_and_legacy_record(self):
        expected = dict(ok=True, time=self.report["time"], skipped=3, truncated=False,
                        groups=[dict(source=SOURCE, reason="read", errno=5, count=2,
                                     paths=[self.rows[0]["path"], self.rows[1]["path"]]),
                                dict(source="/share", reason="name-collision", errno=None,
                                     count=1, paths=["export"])])
        self.assertEqual(post(self.control), (200, expected))
        del self.report["sources"]
        self.assertEqual(post(self.control), (200, expected))
        self.assertNotIn(str(self.folder), json.dumps(expected))

    def test_zero_skipped_and_root_directory_errors(self):
        self.rows = []
        self.saved["skipped"] = self.report["skipped"] = 0
        self.write()
        self.assertEqual(post(self.control)[1]["groups"], [])
        self.rows = [dict(source=SOURCE, path="", reason="open-directory", errno=13)]
        self.saved["skipped"] = self.report["skipped"] = 1
        self.write()
        self.assertEqual(post(self.control)[1]["groups"][0]["paths"], [""])

    def test_explicit_output_limits_preserve_full_counts(self):
        for limit in (dict(_MAX_PATHS=1), dict(_MAX_PATH_BYTES=3)):
            with self.subTest(limit=limit), patch.multiple(rescueissues, **limit):
                status, result = post(self.control)
                self.assertEqual(status, 200)
                self.assertTrue(result["truncated"])
                self.assertEqual(sum(g["count"] for g in result["groups"]), 3)
                self.assertLessEqual(sum(len(g["paths"]) for g in result["groups"]), 1)
        for limit in (dict(_MAX_LOG=7), dict(_MAX_LINES=2), dict(_MAX_GROUPS=1)):
            with self.subTest(limit=limit), patch.multiple(rescueissues, **limit):
                self.refused()

    def test_only_the_expected_folder_on_the_current_verified_mount(self):
        for field, value in (("folder", str(self.folder.parent / ".." / "Obnova" / self.folder.name)),
                             ("folder", str(self.folder.parent / "wrong")),
                             ("target", "/share/Unknown"), ("archive", "/data/private"),
                             ("skipped", True), ("bytes", 0), ("sources", ["/media"])):
            with self.subTest(field=field), patch.dict(self.report, {field: value}):
                self.refused()
        engine = self.control.engine
        with patch.dict(engine.rescues, {}, clear=True):
            self.refused()
        with patch.dict(engine._bindings, {str(self.target): "ab" * 32}):
            self.refused()
        with patch.dict(self.mounts[str(self.target)], {"mount_id": "-99"}):
            self.refused()
        with patch.dict(self.mounts, {}, clear=True):
            self.refused()
        self.control.maintenance.rescue = None
        self.refused()

    def test_no_traversal_links_or_twice_linked_files(self):
        private = self.folder.parent / "private"
        self.log.rename(private)
        self.log.symlink_to(private)
        self.refused()
        self.log.unlink()
        os.link(private, self.log)
        self.refused()
        self.log.unlink()
        private.rename(self.log)
        self.folder.rename(private)
        self.folder.symlink_to(private, target_is_directory=True)
        self.refused()

    def test_invalid_or_inconsistent_logs_never_echo_private_data(self):
        for changed in (dict(path="../private"), dict(path="/data/private"), dict(path="a\x00b"),
                        dict(path=""), dict(reason="other"), dict(errno=True), dict(errno=None),
                        dict(source="/share/../private"), dict(path=self.rows[1]["path"]), dict(extra=1)):
            with self.subTest(changed=changed), patch.dict(self.rows[0], changed):
                self.write()
                self.refused()
        self.write()
        raw = self.log.read_bytes()
        for bad in (raw[:-1], raw + raw, raw.replace(b'"errno": 5', b'"errno": 0, "errno": 5'),
                    raw.replace(b"export", b"\xff"), raw + b'{"private":'):
            self.log.write_bytes(bad)
            self.refused()
        self.write()
        self.summary.write_text('{"private":"not a rescue"}')
        self.refused()

    def test_rejects_a_report_replaced_during_read(self):
        load = rescueissues._load
        def swapped(view, report):
            result = load(view, report)
            self.control.maintenance.rescue = dict(report, time="another")
            return result
        with patch("rescueissues._load", side_effect=swapped):
            self.refused()
