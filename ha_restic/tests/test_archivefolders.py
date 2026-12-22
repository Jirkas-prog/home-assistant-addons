"""Verify optional Supervisor folder exports with real nested tars and a fake API."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

tests = Path(__file__).resolve().parent
project = tests.parent
addon = project if (project / "app" / "supervisor.py").is_file() else project / "ha_restic"
sys.path[:0] = [str(addon / "app"), str(tests)]
import supervisor
from test_supervisor import APP, ENDPOINT, KEY, SLUG, Response, archive


class ArchiveFolderTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.final = root / "Zalohy" / "Home_Assistant"
        self.final.mkdir(parents=True)
        self.workspace = root / "staging"
        self.workspace.mkdir()
        key = root / "recovery.key"
        key.write_bytes(KEY)
        self.enterContext(patch.object(supervisor, "_KEY", key))
        if os.name != "posix":
            self.enterContext(patch("storage.sync_dir"))
        self.api = self.enterContext(patch.object(supervisor, "_api", side_effect=self.respond))
        self.download = self.enterContext(patch.object(supervisor, "_request"))
        self.enterContext(patch.object(supervisor.direct, "verify", return_value=self.workspace))
        self.enterContext(patch.object(supervisor.direct, "check_capacity", return_value=1024))
        self.publish = self.enterContext(patch.object(supervisor.direct, "publish",
                                                      side_effect=lambda src, dst: src.replace(dst)))
        self.info = None
        self.embedded = None
        self.members = None
        self.final_info = None
        self.reads = 0
        self.deleted = False

    def respond(self, path, method="GET", payload=None):
        if path == "/addons/self/info":
            return {"slug": APP}
        if path == "/supervisor/info":
            return {"addons": [{"slug": APP}]}
        if path == "/backups/new/partial":
            self.assertEqual(method, "POST")
            self.payload = payload
            optional = payload["folders"][2:]
            self.meta = dict(type="partial", slug=SLUG, protected=False, compressed=True,
                             homeassistant={"version": "2026.12", "exclude_database": False},
                             addons=[{"slug": APP}], extra=payload["extra"],
                             folders=["ssl", "apps/local", *(optional if self.embedded is None else self.embedded)])
            names = [name + ".tar.gz" for name in optional] if self.members is None else self.members
            parts = {"./" + name: archive({"file": b"data"})
                     for name in ["ssl.tar.gz", "apps_local.tar.gz", "homeassistant.tar.gz", *names]}
            parts[APP + ".tar.gz"] = archive({"data/recovery.key": KEY, "data/settings.json": b"{}"})
            parts["./backup.json"] = json.dumps(self.meta).encode()
            self.raw = archive(parts, compressed=False)
            if payload["location"] == ".local":
                self.download.return_value = Response(self.raw)
            else:
                (self.workspace / payload["filename"]).write_bytes(self.raw)
            return {"slug": SLUG}
        if path == ENDPOINT + "/info":
            self.reads += 1
            folders = self.info if self.reads == 1 or self.final_info is None else self.final_info
            return dict(self.meta, folders=self.payload["folders"] if folders is None else folders,
                        homeassistant="2026.12", homeassistant_exclude_database=False,
                        location_attributes={self.payload["location"]: {"protected": False,
                                                                       "size_bytes": len(self.raw)}})
        if method == "DELETE" and path == ENDPOINT:
            self.assertEqual(payload, {"location": ".local"})
            self.deleted = True
            return {}
        if path == "/backups/reload" and method == "POST":
            return {}
        self.fail(f"Unexpected Supervisor request {method} {path}")

    def export(self, folders, *, transport=None):
        route = None
        if transport:
            route = dict(mode="direct", transport=transport, location="Backup", repository="a" * 64)
        return supervisor.create_archive(self.final, lambda message: None, 0, route=route,
                                         guard=lambda: None, archive_folders=folders)

    def test_default_does_not_request_either_folder(self):
        result = supervisor.create_archive(self.final, lambda message: None, 0)
        self.assertEqual(self.payload["folders"], ["ssl", "addons/local"])
        self.assertEqual(result.read_bytes(), self.raw)
        self.assertTrue(self.deleted)

    def test_both_folders_from_one_shot_iterator_use_exact_standard_names(self):
        result = self.export(iter(["share", "media"]))
        self.assertEqual(self.payload["folders"], ["ssl", "addons/local", "media", "share"])
        self.assertEqual(result.read_bytes(), self.raw)
        self.download.assert_called_once_with("GET", ENDPOINT + "/download?location=.local")
        self.assertTrue(self.deleted)

    def test_usb_accepts_media_only(self):
        result = self.export({"media"}, transport="usb")
        self.assertEqual(self.payload["folders"], ["ssl", "addons/local", "media"])
        self.assertEqual(self.payload["location"], "Backup")
        self.assertEqual(result.read_bytes(), self.raw)
        self.assertEqual(self.reads, 2)
        self.download.assert_not_called()
        self.assertFalse(self.deleted)

    def test_cifs_accepts_share_only(self):
        result = self.export(("share",), transport="cifs")
        self.assertEqual(self.payload["folders"], ["ssl", "addons/local", "share"])
        self.assertEqual(result.read_bytes(), self.raw)
        self.publish.assert_called_once()

    def test_reject_invalid_selection_before_any_supervisor_call(self):
        for value in (None, "", "media", {"media": False}, ["media", "media"], ["Media"],
                      ["/share"], ["share/nested"], ["ssl"], ["../media"], [[]], [False]):
            with self.subTest(value=value), self.assertRaisesRegex(RuntimeError, "folder selection"):
                self.export(value)
        self.api.assert_not_called()
        self.download.assert_not_called()

    def test_api_cannot_silently_drop_a_folder(self):
        self.info = ["ssl", "addons/local"]
        with self.assertRaises(RuntimeError):
            self.export(["media"])
        self.download.assert_not_called()
        self.assertFalse(self.deleted)

    def test_embedded_metadata_cannot_substitute_an_unrequested_folder(self):
        self.embedded = ["media"]
        with self.assertRaises(RuntimeError):
            self.export(["share"])
        self.assertFalse(self.deleted)
        self.assertEqual(list(self.final.iterdir()), [])

    def test_embedded_metadata_cannot_duplicate_a_folder(self):
        self.embedded = ["share", "share"]
        with self.assertRaises(RuntimeError):
            self.export(["share"])
        self.assertFalse(self.deleted)

    def test_missing_or_unexpected_tar_members_are_not_published(self):
        for names in ([], ["media.tar"], ["MEDIA.tar.gz"], ["share.tar.gz"],
                      ["media.tar.gz", "share.tar.gz"], ["media.tar.gz", "Media.tar.gz"]):
            with self.subTest(names=names), self.assertRaises(RuntimeError):
                self.members = names
                self.export(["media"], transport="usb")
        self.publish.assert_not_called()
        self.assertEqual(list(self.final.iterdir()), [])
        self.assertFalse(self.deleted)

    def test_last_external_metadata_check_prevents_publish_if_scope_changes(self):
        self.final_info = ["ssl", "addons/local", "share"]
        with self.assertRaises(RuntimeError):
            self.export(["media"], transport="usb")
        self.assertEqual(self.reads, 2)
        self.publish.assert_not_called()

    def test_last_local_metadata_check_never_deletes_a_different_scope(self):
        self.final_info = ["ssl", "addons/local"]
        result = self.export(["share"])
        self.assertEqual(result.read_bytes(), self.raw)
        self.assertFalse(self.deleted)
