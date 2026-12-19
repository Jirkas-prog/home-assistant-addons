"""Real tar files with a fake Supervisor, no live mounts or credentials."""
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import test_supervisor as fixtures
import direct
import supervisor
from threading import Event
from types import SimpleNamespace
from engine import Engine

ADDRESS = "192.0.2.1"
NAME = "ResticHA_" + "1" * 16
FINGERPRINT = "a" * 64


class DirectTests(unittest.TestCase):
    def setUp(self):
        target = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = target / NAME
        self.folder.mkdir()
        self.final = target / "ResticBackup" / "HA"
        self.final.mkdir(parents=True)
        self.key = target / "key"
        self.key.write_bytes(fixtures.KEY)
        self.enterContext(patch.object(supervisor, "_KEY", self.key))
        self.enterContext(patch.object(supervisor, "_api", self.api))
        self.enterContext(patch.object(direct, "TARGET", re.compile(re.escape(str(target)))))
        if os.name != "posix":
            self.enterContext(patch("direct.sync_dir"))
        self.route = dict(mode="direct", location=NAME, server=ADDRESS, repository=FINGERPRINT)
        self.device = dict(name=target.name, type="disk", usage="share", state="active", read_only=False)
        self.share = dict(name=NAME, type="cifs", usage="backup", state="active", read_only=False,
                          server=ADDRESS, share=direct.public(str(target), self.route)["share"])
        self.share["share"] = "share/" + self.share["share"].partition("/")[2]
        self.posts = []
        self.probe = True
        self.changes = {}
        self.jobs = []
        self.logs = []
        self.needed = []
        self.error_reload = False
        self.location_override = None
        self.guard_calls = 0

    def guard(self):
        self.guard_calls += 1

    def api(self, path, method="GET", payload=None):
        if method != "GET":
            self.assertEqual(method, "POST")
            self.posts.append((path, payload))
        if path == "/mounts":
            return {"mounts": [self.device, self.share]}
        if path == "/network/info":
            return {"interfaces": [dict(primary=True, connected=True, ipv4={"address": [ADDRESS + "/24"]})]}
        if path == f"/host/disks/{NAME}/usage?max_depth=2":
            markers = [{"id": d.name, "used_bytes": (d / "probe").stat().st_size}
                       for d in self.folder.glob("Check_*")]
            self.assertEqual(len(markers), 1)
            return {"id": NAME, "children": markers if self.probe else []}
        if path == "/addons/self/info":
            return {"slug": fixtures.APP}
        if path == "/supervisor/info":
            return {"addons": [{"slug": fixtures.APP}]}
        if path == "/backups/new/partial":
            self.assertEqual(payload["location"], NAME)
            self.assertIsNone(payload["password"])
            fixtures.assert_system_scope(self, payload, [{"slug": fixtures.APP}])
            self.assertRegex(payload["filename"], r"^export-[a-f0-9]{32}\.tar$")
            self.meta = dict(type="partial", slug=fixtures.SLUG, protected=False, compressed=True,
                             addons=[{"slug": fixtures.APP}], folders=["ssl", "addons/local"],
                             homeassistant={"version": "2026.12", "exclude_database": False}, extra=payload["extra"])
            parts = {n+".tar.gz": fixtures.archive({"sample": b"data"})
                     for n in ("ssl", "addons_local", "homeassistant")}
            parts[fixtures.APP + ".tar.gz"] = fixtures.archive(
                {"data/recovery.key": fixtures.KEY, "data/settings.json": b"{}"})
            parts["backup.json"] = json.dumps(self.meta).encode()
            self.raw = fixtures.archive(parts, compressed=False)
            self.workfile = self.folder / payload["filename"]
            self.workfile.write_bytes(self.raw)
            return {"job_id": "job1"}
        if path == "/jobs/info":
            return {"jobs": [dict(uuid="job1", reference=fixtures.SLUG, done=True, child_jobs=self.jobs)]}
        if path == fixtures.ENDPOINT + "/info":
            info = dict(self.meta, homeassistant="2026.12", homeassistant_exclude_database=False,
                        location_attributes={self.location_override or NAME: dict(
                            size_bytes=len(self.raw), protected=False)})
            info.update(self.changes)
            return info
        if path == "/backups/reload":
            if self.error_reload:
                raise RuntimeError("offline")
            return {}
        self.fail(f"Unexpected request {path}")

    def backup(self, **kw):
        with patch.object(direct, "check_capacity", return_value=12345) as capacity:
            if kw.get("full"):
                capacity.side_effect = RuntimeError(direct.FULL)
            return supervisor.create_archive(self.final, self.logs.append, 0,
                                             self.needed.append, route=self.route, guard=self.guard)

    def test_external_only_no_download_or_delete(self):
        path = self.backup()
        self.assertEqual(path.parent, self.final)
        self.assertEqual(path.read_bytes(), self.raw)
        self.assertEqual(self.needed, [12345])
        self.assertGreaterEqual(self.guard_calls, 3)
        self.assertEqual([x[0] for x in self.posts], ["/backups/new/partial", "/backups/reload"])
        self.assertFalse(list(self.folder.iterdir()))
        self.assertFalse((self.key.parent / "pending-ha-export.json").exists())

    def test_challenge_missing_and_cleanup(self):
        self.probe = False
        with self.assertRaisesRegex(RuntimeError, "external archive location"):
            self.backup()
        self.assertFalse(self.posts)
        self.assertFalse(list(self.folder.iterdir()))

    def test_legacy_location_is_never_a_fallback(self):
        for key, wrong in (("read_only", True), ("usage", "share"), ("type", "disk"),
                           ("share", "share/other"), ("state", "failed"), ("port", 1445),
                           ("server", "192.0.2.9"), ("name", ".local")):
            with self.subTest(key=key), patch.dict(self.share, {key: wrong}), self.assertRaises(RuntimeError):
                self.backup()
        self.assertFalse(self.posts)

    def test_dormant_cifs_requires_live_proof(self):
        self.share["state"] = "inactive"
        self.probe = False
        with self.assertRaisesRegex(RuntimeError, "external archive location"):
            self.backup()
        self.assertFalse(self.posts)
        self.probe = True
        self.assertTrue(self.backup().is_file())

    def test_probe_write_failure_cleans_up_and_blocks_export(self):
        with patch("direct.os.fsync", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(RuntimeError, "external archive location"):
                self.backup()
        self.assertFalse(self.posts)
        self.assertFalse(list(self.folder.iterdir()))

    def test_inactive_original_disk(self):
        self.device["state"] = "inactive"
        with self.assertRaisesRegex(RuntimeError, "disk is unavailable"):
            self.backup()
        self.assertFalse(self.posts)

    def test_pending_never_exports(self):
        self.route["mode"] = "pending"
        with self.assertRaisesRegex(RuntimeError, "Finish direct"):
            self.backup()
        self.assertFalse(self.posts)

    def test_insufficient_before_creation(self):
        with self.assertRaisesRegex(RuntimeError, "Insufficient"):
            self.backup(full=True)
        self.assertFalse(self.posts)

    def test_foreign_archive_does_not_get_overwritten(self):
        old = self.folder / "older.tar"
        old.write_bytes(b"keep")
        with self.assertRaisesRegex(RuntimeError, "previous archive"):
            self.backup()
        self.assertEqual(old.read_bytes(), b"keep")
        self.assertFalse(self.posts)

    def test_interrupted_job_preserves_export_and_blocks_retry(self):
        self.jobs = [{"errors": ["mock"]}]
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            self.backup()
        with self.assertRaisesRegex(RuntimeError, "previous archive"):
            self.backup()
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(self.workfile.read_bytes(), self.raw)

    def test_wrong_reported_location(self):
        self.location_override = ".local"
        with self.assertRaisesRegex(RuntimeError, "external archive location"):
            self.backup()
        self.assertFalse(list(self.final.iterdir()))
        self.assertTrue(self.workfile.is_file())

    def test_never_publish_unexpected_storage_or_omitted_app(self):
        for changes in ({"folders": ["ssl", "addons/local", "media"]},
                        {"folders": ["ssl", "addons/local", "share"]}, {"addons": []}):
            self.changes = changes
            with self.subTest(changes=changes), self.assertRaises(RuntimeError):
                self.backup()
            self.assertFalse(list(self.final.iterdir()))
            self.assertEqual(self.workfile.read_bytes(), self.raw)
            self.workfile.unlink()  # Remove only this simulated export for the next case.

    def test_reject_wrong_key(self):
        self.key.write_bytes(b"wrong")
        with self.assertRaisesRegex(RuntimeError, "does not match"):
            self.backup()
        self.assertTrue(self.workfile.is_file())
        self.assertFalse(list(self.final.iterdir()))

    def test_metadata_ownership(self):
        self.changes["extra"] = {"ha_restic_run": "wrong"}
        with self.assertRaisesRegex(RuntimeError, "Unexpected"):
            self.backup()
        self.assertEqual(len(self.posts), 1)
        self.assertTrue(self.workfile.is_file())

    def test_same_filesystem_rename_never_overwrites(self):
        original = self.final / "old.tar"
        original.write_bytes(b"keep")
        src = self.folder / "new.tar"
        src.write_bytes(b"new")
        with self.assertRaises(FileExistsError):
            direct.publish(src, original)
        self.assertEqual(original.read_bytes(), b"keep")
        self.assertEqual(src.read_bytes(), b"new")

    def test_reload_failure_retains_the_verified_file(self):
        self.error_reload = True
        saved = self.backup()
        self.assertEqual(saved.read_bytes(), self.raw)
        self.assertIn("Refresh", self.logs[-1])

    def test_space_guard(self):
        with self.assertRaisesRegex(RuntimeError, "Insufficient"):
            direct.check_capacity(self.final, self.folder, 10**21)

    def run_pair(self, backup):
        state = SimpleNamespace(config={"target": str(self.final)}, _sources=("disk",),
                                log=lambda msg, *_: self.logs.append(msg), phase=None,
                                _guard=lambda mounts: self.guard())
        with patch.object(direct, "check_capacity", return_value=12345):
            return Engine._parallel(state, self.final, 0, self.needed.append, self.route, {},
                                    SimpleNamespace(backup=backup), [], "test-run", [])

    def test_partial_failure_waits_for_data_and_retains_it(self):
        done = Event()
        def finish(*args, **kwargs):
            self.assertEqual(self.needed, [12345])
            self.assertEqual(self.posts[0][0], "/backups/new/partial")
            done.set()
            return {"snapshot_id": "a" * 64}
        self.jobs = [{"errors": ["mock"]}]
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            self.run_pair(finish)
        self.assertTrue(done.is_set())
        self.assertIn("Separate data snapshot: " + "a" * 64, self.logs)
        self.assertTrue(self.workfile.exists())

    def test_data_failure_preserves_verified_archive(self):
        def fail(*args, **kwargs):
            raise RuntimeError("unreadable disk")
        with self.assertRaisesRegex(RuntimeError, "unreadable disk"):
            self.run_pair(fail)
        self.assertEqual(len(list(self.final.glob("*.tar"))), 1)
        self.assertIn("Check data snapshot tag: ha-restic:test-run", self.logs)

    def test_no_data_writer_if_direct_preflight_fails(self):
        self.probe = False
        called = Event()
        with self.assertRaisesRegex(RuntimeError, "external archive location"):
            self.run_pair(lambda *a, **k: called.set())
        self.assertFalse(called.is_set())
        self.assertFalse(self.posts)
        self.assertFalse(self.needed)

    def test_network_interfaces(self):
        self.assertEqual(direct.addresses(lambda _: {"interfaces": [
            {"primary": True, "state": {"connected": True, "ipv4": {"addresses": [ADDRESS + "/24"]}}},
            {"primary": False, "connected": False, "ipv4": {"address": ["192.0.2.2/24"]}}
        ]}), [ADDRESS])
