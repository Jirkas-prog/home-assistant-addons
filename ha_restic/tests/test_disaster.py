"""SSD loss and recovery. Use the same Docker options as test_engine.py in a fresh container."""

import json
import os
from pathlib import Path
import tarfile
import unittest
from unittest.mock import patch


@unittest.skipUnless(
    os.environ.get("HA_RESTIC_INTEGRATION") == "1" and Path("/.dockerenv").is_file(),
    "requires an explicitly enabled, isolated Docker test container",
)
class DisasterRecoveryTests(unittest.TestCase):
    def test_recover_app_from_ha_tar_then_restore_replacement_disk(self):
        from test_engine import DATA, RESTORE, SOURCE, TARGET
        from test_supervisor import APP, ENDPOINT, SLUG, Response, archive, assert_system_scope
        from engine import Engine

        mounts = {}
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            fields, filesystem = line.split(" - ", 1)
            mounts[fields.split()[4]] = filesystem.split()[0]
        for path in (SOURCE, TARGET, RESTORE, DATA):
            self.assertEqual(mounts.get(str(path)), "tmpfs", f"Unsafe test volume: {path}")
            self.assertFalse(any(path.iterdir()), f"Test volume is not empty: {path}")

        # Exercise the actual Supervisor client, archive streaming, verification
        # and staging cleanup. Only the HTTP responses are simulated.
        apps = [{"slug": APP}]
        files = ("settings.json", "recovery.key")
        metadata = {
            "slug": SLUG, "protected": False, "compressed": True, "type": "partial",
            "homeassistant": {"version": "2026.12.0", "exclude_database": False},
            "folders": ["ssl", "apps/local"], "addons": apps,
        }
        staging = {}

        def request(method, endpoint, payload=None):
            if (method, endpoint) == ("GET", "/addons/self/info"):
                data = {"slug": APP}
            elif (method, endpoint) == ("GET", "/supervisor/info"):
                data = {"addons": apps}
            elif (method, endpoint) == ("POST", "/backups/new/partial"):
                self.assertIsNone(payload["password"])
                assert_system_scope(self, payload, apps)
                metadata["extra"] = payload["extra"]
                components = {
                    f"{name}.tar.gz": archive({"file": b"HA fixture"})
                    for name in ("homeassistant", "ssl", "apps_local", "supervisor")
                }
                components[f"{APP}.tar.gz"] = archive({
                    f"data/{name}": (DATA / name).read_bytes() for name in files
                })
                components["backup.json"] = json.dumps(metadata).encode()
                staging[SLUG] = archive(components, compressed=False)
                data = {"job_id": "job1"}
            elif (method, endpoint) == ("GET", "/jobs/info"):
                data = {"jobs": [{"uuid": "job1", "reference": SLUG, "done": True, "errors": []}]}
            elif (method, endpoint) == ("GET", ENDPOINT + "/info"):
                local = {"size_bytes": len(staging[SLUG]), "protected": False}
                data = dict(metadata, homeassistant="2026.12.0", homeassistant_exclude_database=False,
                            location_attributes={".local": local})
            elif (method, endpoint) == ("GET", ENDPOINT + "/download?location=.local"):
                return Response(staging[SLUG])
            elif (method, endpoint) == ("DELETE", ENDPOINT):
                self.assertEqual(payload, {"location": ".local"})
                del staging[SLUG]
                data = {}
            else:
                self.fail(f"Unexpected Supervisor request {method} {endpoint}")
            return Response(json.dumps({"result": "ok", "data": data}).encode())

        relative = Path("rodina") / "příloha.bin"
        payload = os.urandom(256 * 1024)
        (SOURCE / relative.parent).mkdir()
        (SOURCE / relative).write_bytes(payload)
        original = Engine(DATA, print)
        original.setup({
            "source": str(SOURCE), "target": str(TARGET), "schedule": "01:00",
            "reserve_gb": 1, "enabled": False, "accepted": True,
        })
        with patch("supervisor._request", request):
            original.backup()
        self.assertFalse(staging)
        root = TARGET / "Zalohy"
        self.assertTrue(original.file_backup_ready())
        self.assertEqual((root / "Obnova" / "recovery.key").read_bytes(), (DATA / "recovery.key").read_bytes())
        self.assertFalse((TARGET / "ResticBackup").exists())
        del original

        # Lose the original settings, key and source. Only synthetic files on
        # the disposable memory disks are removed. Recover from the .tar alone.
        for name in files:
            (DATA / name).unlink()
        (SOURCE / relative).unlink()
        fresh = DATA / "replacement-ssd"
        fresh.mkdir()
        standalone, = (root / "Home_Assistant").glob("*.tar")
        with tarfile.open(standalone, "r:") as outer:
            with outer.extractfile(f"{APP}.tar.gz") as stream, tarfile.open(fileobj=stream, mode="r:gz") as app:
                for name in files:
                    (fresh / name).write_bytes(app.extractfile(f"data/{name}").read())
        self.assertEqual({path.name for path in fresh.iterdir()}, set(files))

        recovered = Engine(fresh, print)
        self.assertTrue(recovered.file_backup_ready())
        pair, = recovered.history()
        self.assertEqual(pair["format"], "files")
        self.assertEqual(root / pair["archive"], standalone)
        self.assertEqual((root / pair["folders"][str(SOURCE)] / "Aktualni" / relative).read_bytes(), payload)
        recovered.check()
        restored = recovered.restore(pair["id"], destination=str(RESTORE), empty_root=True)
        self.assertEqual(restored, RESTORE)
        self.assertEqual((RESTORE / relative).read_bytes(), payload)

        # A second direct restore must refuse the populated disk, even if the
        # existing files have the same names as entries in the selected backup.
        (RESTORE / relative).write_bytes(b"edited after recovery")
        with self.assertRaises((ValueError, RuntimeError)):
            recovered.restore(pair["id"], destination=str(RESTORE), empty_root=True)
        self.assertEqual((RESTORE / relative).read_bytes(), b"edited after recovery")
