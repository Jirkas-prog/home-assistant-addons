"""Use real nested tar files and an in-memory Supervisor. No HA connection."""

import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import supervisor


APP = "local_ha_restic"
SLUG = "3da926aa"
ENDPOINT = f"/backups/{SLUG}"
KEY = b"example-test-key"


def assert_system_scope(test, payload, apps):
    """Request the system, database and installed apps without data volumes."""
    test.assertIs(payload["homeassistant"], True)
    test.assertIs(payload["homeassistant_exclude_database"], False)
    test.assertEqual(payload["addons"], sorted(app["slug"] for app in apps))
    test.assertEqual(payload["folders"], ["ssl", "addons/local"])


def archive(files, compressed=True):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz" if compressed else "w") as tar:
        for name, content in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(content)
            member.mtime = 1797552000.5  # SecureTar emits PAX headers even for small parts.
            tar.addfile(member, io.BytesIO(content))
    return buffer.getvalue()


class Response(io.BytesIO):
    status = 200

    def getheader(self, header, default=None):
        return str(self.getbuffer().nbytes) if header == "Content-Length" else default


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name) / "archives"
        self.directory.mkdir()
        data = Path(tmp.name) / "data"
        data.mkdir()
        key = data / "recovery.key"
        key.write_bytes(KEY)
        self.marker = data / "pending-ha-export.json"
        self.local_status = 404
        self.delete_status = 200
        self.previous = self.directory / "ha-20260101T000000Z-00000001.tar"
        self.previous.write_bytes(b"last known good")
        self.applist = [{"slug": APP}, {"slug": "core_mosquitto"}]
        self.meta = {
            "slug": SLUG, "protected": False, "compressed": True, "type": "partial",
            "homeassistant": {"version": "2026.12.0", "exclude_database": False},
            "folders": ["ssl", "apps/local"], "addons": self.applist,
        }
        self.parts = {f"{name}.tar.gz": archive({"file": b"data"}) for name in (
            "homeassistant", "ssl", "apps_local", "core_mosquitto", "supervisor"
        )}
        self.parts[f"{APP}.tar.gz"] = archive({"data/recovery.key": KEY, "data/settings.json": b"{}"})
        self.job = {"uuid": "job1", "reference": SLUG, "done": True, "errors": []}
        self.request_body = None
        self.responses = {}
        self.changes = {}
        self.requests = []
        self.messages = []
        self.patch(patch.dict(os.environ, {"SUPERVISOR_TOKEN": "fixture", "SUPERVISOR_SOCKET": ""}))
        self.patch(patch.object(supervisor, "_KEY", key))
        self.patch(patch.object(supervisor.time, "sleep"))
        if os.name != "posix":
            self.patch(patch("storage.sync_dir"))  # Linux directory fsync
        connection = self.patch(patch.object(supervisor.http.client, "HTTPConnection")).return_value
        connection.request.side_effect = self.receive
        connection.getresponse.side_effect = lambda: self.response

    def patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def receive(self, method, path, body=None, headers=None):
        self.assertEqual(headers["Authorization"], "Bearer fixture")
        payload = json.loads(body) if body else None
        self.requests.append((method, path, payload))
        if path in self.responses:
            data = self.responses[path]
        elif path == "/addons/self/info":
            data = {"slug": APP}
        elif path == "/supervisor/info":
            data = {"addons": self.applist}
        elif path == "/backups/new/partial":
            self.assertEqual(method, "POST")
            assert_system_scope(self, payload, self.applist)
            self.assertFalse(self.marker.exists())
            self.local_status = 200
            self.request_body = payload
            self.meta["extra"] = payload["extra"]
            self.parts["./backup.json"] = json.dumps(self.meta).encode()
            self.backup = archive(self.parts, compressed=False)
            data = {"job_id": "job1"}
        elif path == "/jobs/info":
            data = {"jobs": [self.job]}
        elif path == ENDPOINT + "/info":
            if self.local_status != 200:
                self.response = Response()
                self.response.status = self.local_status
                return
            data = dict(self.meta, homeassistant="2026.12.0", homeassistant_exclude_database=False,
                        location_attributes={".local": {"protected": False, "size_bytes": len(self.backup)}})
            data.update(self.changes)
        elif path == ENDPOINT + "/download?location=.local":
            self.response = Response(self.backup)
            return
        elif method == "DELETE" and path == ENDPOINT:
            if self.delete_status != 200:
                self.response = Response()
                self.response.status = self.delete_status
                return
            self.local_status = 404
            data = {}
        else:
            self.fail(f"Unexpected Supervisor request {method} {path}")
        self.response = Response(json.dumps({"result": "ok", "data": data}).encode())

    def run_backup(self, ensure=None, reserve=0):
        return supervisor.create_archive(self.directory, self.messages.append, reserve, ensure)

    def assert_preserved(self):
        self.assertEqual(self.previous.read_bytes(), b"last known good")
        self.assertEqual(list(self.directory.glob("*.tar")), [self.previous])
        self.assertFalse(list(self.directory.glob("*.part")))
        self.assertFalse(any(req[0] == "DELETE" for req in self.requests))

    def test_complete_recovery_copy_and_targeted_cleanup(self):
        requested = []
        dest = self.run_backup(requested.append)
        self.assertEqual(requested, [len(self.backup)])
        self.assertEqual(dest.read_bytes(), self.backup)
        self.assertRegex(dest.name, r"^ha-[0-9]{8}T[0-9]{6}Z-3da926aa\.tar$")
        self.assertIsNone(self.request_body["password"])
        self.assertIs(self.request_body["homeassistant_exclude_database"], False)
        self.assertIs(self.request_body["background"], True)
        self.assertEqual(self.request_body["location"], ".local")
        self.assertEqual(self.requests[-1], ("DELETE", ENDPOINT, {"location": ".local"}))
        self.assertEqual(self.previous.read_bytes(), b"last known good")
        self.assertFalse(self.marker.exists())

    def test_failed_export_blocks_repeated_creation_until_moved(self):
        with self.assertRaisesRegex(RuntimeError, "Insufficient space"):
            self.run_backup(reserve=10**20)
        pending = json.loads(self.marker.read_text())
        self.assertEqual(pending, {"slug": SLUG, "owner": self.request_body["extra"]["ha_restic_run"]})
        with self.assertRaisesRegex(RuntimeError, f"{SLUG}.*system disk"):
            self.run_backup()
        self.assertEqual(sum(r[0] == "POST" for r in self.requests), 1)
        self.assert_preserved()
        self.local_status = 404  # removed from HA by the user
        self.assertTrue(self.run_backup().is_file())
        self.assertFalse(self.marker.exists())

    def test_unknown_staging_status_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "Insufficient space"):
            self.run_backup(reserve=10**20)
        self.local_status = 500
        with self.assertRaisesRegex(RuntimeError, "HTTP 500"):
            self.run_backup()
        self.assertTrue(self.marker.exists())
        self.assertEqual(sum(r[0] == "POST" for r in self.requests), 1)
        self.assert_preserved()

    def test_restored_or_unrelated_record_does_not_trigger_cleanup(self):
        for locations, owner in (({"nas": {}}, "1" * 32), ({".local": {}}, "2" * 32)):
            self.marker.write_text(json.dumps({"slug": SLUG, "owner": "1" * 32}))
            self.responses[ENDPOINT + "/info"] = {
                "slug": SLUG, "extra": {"ha_restic_run": owner}, "location_attributes": locations,
            }
            supervisor._check_staging(self.marker)
            self.assertFalse(self.marker.exists())
            self.assert_preserved()

    def test_failed_delete_preserves_export_and_blocks_more(self):
        self.delete_status = 500
        saved = self.run_backup()
        self.assertEqual(saved.read_bytes(), self.backup)
        self.assertTrue(self.marker.exists())
        with self.assertRaisesRegex(RuntimeError, "remove its local copy"):
            self.run_backup()
        self.assertEqual(sum(r[0] == "POST" for r in self.requests), 1)
        self.assertEqual(sum(r[0] == "DELETE" for r in self.requests), 1)

    def test_failure_after_job_reference_is_known(self):
        self.job["done"] = False
        supervisor.time.sleep.side_effect = TimeoutError()
        with self.assertRaises(RuntimeError):
            self.run_backup()
        self.assertTrue(self.marker.exists())
        with self.assertRaisesRegex(RuntimeError, "system disk"):
            self.run_backup()
        self.assert_preserved()

    def test_legacy_folder_names_and_prefixed_app_files(self):
        self.meta["folders"][-1] = "addons/local"
        self.parts["./addons_local.tar.gz"] = self.parts.pop("apps_local.tar.gz")
        self.parts[f"{APP}.tar.gz"] = archive({
            "./addon.json": b"{}", "./data/recovery.key": KEY, "./data/settings.json": b"{}",
        })
        self.assertEqual(self.run_backup().read_bytes(), self.backup)

    def test_socket_authentication(self):
        with patch.dict(os.environ, {"SUPERVISOR_SOCKET": "/run/supervisor/api/supervisor.sock"}), \
                patch.object(supervisor.socket, "AF_UNIX", 1, create=True), \
                patch.object(supervisor.socket, "socket") as sock:
            connection = supervisor.http.client.HTTPConnection.return_value
            connection.request.side_effect = None
            self.response = Response(b'{"result":"ok","data":{"slug":"local_ha_restic"}}')
            self.assertEqual(supervisor._api("/addons/self/info")["slug"], APP)
            sock.return_value.connect.assert_called_once_with("/run/supervisor/api/supervisor.sock")
            self.assertNotIn("Authorization", connection.request.call_args.kwargs["headers"])

    def test_socket_timeout_preserves_backup(self):
        supervisor.http.client.HTTPConnection.return_value.request.side_effect = TimeoutError()
        with self.assertRaises(RuntimeError):
            self.run_backup()
        self.assert_preserved()

    def test_failed_component_job(self):
        self.job["child_jobs"] = [{"errors": [{"message": "data unreadable"}]}]
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            self.run_backup()
        self.assertTrue(self.marker.exists())
        self.assert_preserved()

    def test_existing_destination_created_during_space_check(self):
        def claim_destination(_):
            stamp = self.request_body["name"].split()[-1]
            self.existing = self.directory / f"ha-{stamp}-{SLUG}.tar"
            self.existing.write_bytes(b"existing")

        with self.assertRaisesRegex(RuntimeError, "overwrite"):
            self.run_backup(claim_destination)
        self.assertEqual(self.existing.read_bytes(), b"existing")
        self.assertFalse(any(req[0] == "DELETE" for req in self.requests))

    def test_job_progress_before_completion(self):
        self.job.update(done=False, stage="home_assistant")
        supervisor.time.sleep.side_effect = lambda _: self.job.update(done=True)
        self.assertTrue(self.run_backup().is_file())
        self.assertTrue(any("home_assistant" in message for message in self.messages))

    def test_job_timeout(self):
        self.job["done"] = False
        with patch.object(supervisor, "_JOB_TIMEOUT", 0), self.assertRaisesRegex(RuntimeError, "Timed out"):
            self.run_backup()
        self.assert_preserved()

    def test_unsafe_slug(self):
        self.job["reference"] = "../bad"
        with self.assertRaisesRegex(RuntimeError, "slug"):
            self.run_backup()
        self.assert_preserved()

    def test_bad_metadata(self):
        for field, value in (("protected", True), ("homeassistant_exclude_database", True),
                             ("type", "full"), ("extra", {}), ("addons", [{"slug": APP}]),
                             ("folders", ["ssl", "apps/local", "share"]),
                             ("folders", ["ssl", "apps/local", "media"]),
                             ("folders", ["ssl"]), ("location_attributes", {".local": {
                                 "protected": True, "size_bytes": 100}})):
            self.local_status = 404
            self.changes = {field: value}
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                self.run_backup()
            self.assert_preserved()

    def test_reject_unexpected_data_volumes_inside_tar(self):
        for folder in ("share", "media"):
            self.local_status = 404
            with self.subTest(folder=folder), patch.dict(
                self.parts, {f"./{folder}.tar.gz": archive({"unexpected": b"data"})}
            ), self.assertRaises(RuntimeError):
                self.run_backup()
            self.assert_preserved()

    def test_missing_installed_app_tar_despite_complete_metadata(self):
        del self.parts["core_mosquitto.tar.gz"]
        with self.assertRaises(RuntimeError):
            self.run_backup()
        self.assert_preserved()

    def test_inner_history_omission(self):
        self.meta["homeassistant"]["exclude_database"] = True
        with self.assertRaisesRegex(RuntimeError, "history"):
            self.run_backup()
        self.assert_preserved()

    def test_missing_or_wrong_key_and_settings(self):
        for contents in ({"data/recovery.key": KEY}, {"data/settings.json": b"{}"},
                         {"data/settings.json": b"{}", "data/recovery.key": b"wrong"}):
            self.local_status = 404
            self.parts[f"{APP}.tar.gz"] = archive(contents)
            with self.assertRaises(RuntimeError):
                self.run_backup()
            self.assert_preserved()

    def test_non_gzip_or_corrupt_component(self):
        original = self.parts["ssl.tar.gz"]
        for contents in (b"encrypted", original[:-8] + bytes(8)):
            self.local_status = 404
            self.parts["ssl.tar.gz"] = contents
            with self.assertRaises(RuntimeError):
                self.run_backup()
            self.assert_preserved()

    def test_missing_inner_archive(self):
        del self.parts["homeassistant.tar.gz"]
        with self.assertRaisesRegex(RuntimeError, "Missing data"):
            self.run_backup()
        self.assert_preserved()

    def test_reserved_space_and_short_download(self):
        with self.assertRaisesRegex(RuntimeError, "Insufficient space"):
            self.run_backup(reserve=10**20)
        self.assert_preserved()
        self.local_status = 404
        self.changes = {"location_attributes": {".local": {
            "protected": False, "size_bytes": len(self.backup) + 10}}}
        with self.assertRaisesRegex(RuntimeError, "size"):
            self.run_backup()
        self.assert_preserved()

    def test_staging_ownership_changes_after_copy(self):
        def change_owner(_):
            self.changes["extra"] = {"ha_restic_run": "changed"}

        self.assertTrue(self.run_backup(change_owner).is_file())
        self.assertFalse(any(req[0] == "DELETE" for req in self.requests))
        self.assertIn("remaining local copy", self.messages[-1])

    def test_missing_token(self):
        with patch.dict(os.environ, {"SUPERVISOR_TOKEN": ""}), self.assertRaisesRegex(RuntimeError, "credentials"):
            self.run_backup()
        self.assert_preserved()
