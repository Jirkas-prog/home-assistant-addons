"""Exercise an existing repository across migration to a direct HA archive.

Run only in the isolated Docker suite. Restic and all four filesystems are
real. A local Supervisor fixture writes nested archives to its assigned path.
"""
import hashlib
import json
import os
import tarfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
import unittest
from unittest.mock import patch


@unittest.skipUnless(
    os.environ.get("HA_RESTIC_INTEGRATION") == "1" and Path("/.dockerenv").is_file(),
    "requires an explicitly enabled, isolated Docker test container",
)
class DirectArchiveIntegrationTests(unittest.TestCase):
    def setUp(self):
        from test_engine import DATA, RESTORE, SOURCE, TARGET

        mounts = {}
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            fields, filesystem = line.split(" - ", 1)
            mounts[fields.split()[4]] = filesystem.split()[0]
        for path in (SOURCE, TARGET, RESTORE, DATA):
            self.assertEqual(mounts.get(str(path)), "tmpfs", f"Unsafe test volume: {path}")
            self.assertFalse(any(path.iterdir()), f"Test volume is not empty: {path}")
        self.assertEqual(len({p.stat().st_dev for p in (SOURCE, TARGET, RESTORE, DATA)}), 4)

        self.registered = [dict(name=TARGET.name, type="disk", usage="share",
                                state="active", read_only=False)]
        self.address = "192.0.2.1"
        self.location = None
        self.exports = []
        self.probes = 0
        self.reloads = 0
        self.enterContext(patch("supervisor._api", self.api))
        self.enterContext(patch("supervisor._request", self.download))

    def download(self, method, endpoint, payload=None):
        from test_supervisor import Response

        # Only the previous generation may use the SSD-backed API.
        self.assertIsNone(self.location)
        self.assertEqual((method, endpoint), ("GET", f"/backups/{self.slug}/download?location=.local"))
        return Response(self.content)

    def api(self, path, method="GET", payload=None):
        from test_engine import TARGET
        from test_supervisor import APP, assert_system_scope

        if path == "/mounts":
            return {"mounts": self.registered}
        if path == "/hardware/info":
            return self.hardware
        if path == "/network/info":
            return {"interfaces": [dict(primary=True, connected=True, ipv4={"address": [self.address + "/24"]})]}
        if self.location and path == f"/host/disks/{self.location}/usage?max_depth=2":
            # Derive the response from the real, ephemeral on-disk probe.
            entries = list((TARGET / self.location).iterdir())
            self.assertEqual(len(entries), 1)
            probe = entries[0]
            self.assertRegex(probe.name, r"^Check_[a-f0-9]{32}$")
            self.probes += 1
            return {"id": self.location, "children": [
                {"id": probe.name, "used_bytes": (probe / "probe").stat().st_size}]}
        if path == "/addons/self/info":
            return {"slug": APP}
        if path == "/supervisor/info":
            return {"addons": [{"slug": APP}]}
        if path == "/backups/new/partial":
            self.assertEqual(method, "POST")
            self.assertIsNone(payload["password"])
            assert_system_scope(self, payload, [{"slug": APP}])
            self.assertEqual(payload["location"], self.location or ".local")
            self.make_export(payload)
            return {"job_id": "test-job"}
        if path == "/jobs/info":
            if self.location:
                self.assertTrue(self.data_started.wait(8), "Restic did not start alongside Supervisor")
                self.archive_polled.set()
            return {"jobs": [dict(uuid="test-job", done=True, reference=self.slug, errors=[])]}
        if path == f"/backups/{self.slug}/info":
            return self.info
        if method == "DELETE":
            self.assertIsNone(self.location)
            self.assertEqual((path, payload), (f"/backups/{self.slug}", {"location": ".local"}))
            return {}
        if (method, path) == ("POST", "/backups/reload"):
            if self.location == TARGET.name:
                self.assertFalse(list(TARGET.glob("export-*.tar")))
            else:
                self.assertFalse(any((TARGET / self.location).iterdir()))
            self.reloads += 1
            return {}
        self.fail(f"Unexpected Supervisor request {method} {path}")

    def make_export(self, body):
        from test_engine import DATA, TARGET
        from test_supervisor import APP, archive

        self.exports.append(body["location"])
        self.slug = f"{len(self.exports):08x}"
        meta = dict(slug=self.slug, type="partial", compressed=True, protected=False,
                    extra=body["extra"], addons=[{"slug": APP}],
                    folders=["ssl", "apps/local"],
                    homeassistant={"version": "2026.12.0", "exclude_database": False})
        parts = {f"{name}.tar.gz": archive({"fixture": b"data"})
                 for name in ("ssl", "apps_local", "homeassistant")}
        parts[f"{APP}.tar.gz"] = archive({f"data/{name}": (DATA / name).read_bytes()
                                          for name in ("settings.json", "recovery.key")})
        parts["backup.json"] = json.dumps(meta).encode()
        self.content = archive(parts, compressed=False)
        attrs = {body["location"]: dict(protected=False, size_bytes=len(self.content))}
        self.info = dict(meta, homeassistant_exclude_database=False, location_attributes=attrs)
        if self.location:
            self.assertRegex(body["filename"], r"^export-[a-f0-9]{32}\.tar$")
            folder = TARGET if self.location == TARGET.name else TARGET / self.location
            output = folder / body["filename"]
            with output.open("xb") as file:
                file.write(self.content)
            self.original = output.stat()

    def seed_prior_full_archive(self):
        """Represent an existing 0.7 backup on the isolated migration volume."""
        from engine import signature
        from test_engine import ROOT
        from test_supervisor import archive

        record, = (ROOT / "history").glob("*.json")
        row = json.loads(record.read_bytes())
        key = (ROOT / "recovery.key").read_bytes()
        self.assertEqual(row.pop("signature"), signature(key, row))
        path = ROOT / row["archive"]
        with tarfile.open(path, "r:") as source:
            parts = {item.name: source.extractfile(item).read() for item in source}
        meta = json.loads(parts["backup.json"])
        self.assertEqual(meta["type"], "partial")
        meta["type"] = "full"
        for folder in ("share", "media"):
            meta["folders"].append(folder)
            parts[f"{folder}.tar.gz"] = archive({"previous": b"data"})
        parts["backup.json"] = json.dumps(meta).encode()
        previous = archive(parts, compressed=False)
        path.write_bytes(previous)
        row.update(size=len(previous), sha256=hashlib.sha256(previous).hexdigest())
        record.write_text(json.dumps(dict(row, signature=signature(key, row))), encoding="utf-8")
        return previous

    def test_existing_pair_to_verified_direct_backup_and_restore(self):
        import direct
        from engine import Engine
        from restic import Restic
        from test_engine import DATA, RESTORE, ROOT, SOURCE, TARGET

        target = str(TARGET)
        sample = SOURCE / "sample.bin"
        sample.write_bytes(b"earlier version")
        engine = Engine(DATA, lambda *_: None)
        engine.setup(dict(source=str(SOURCE), target=target, reserve_gb=1,
                          enabled=False, accepted=True, schedule="01:00"))

        class Yesterday(datetime):
            @classmethod
            def now(cls, tz=None):
                return (datetime.now(timezone.utc) - timedelta(days=1)).astimezone(tz)

        # Daily retention must preserve the previous complete generation.
        with patch("engine.datetime", Yesterday):
            engine.backup()
        prior_full = self.seed_prior_full_archive()
        previous, = engine.history()
        self.assertEqual(self.exports, [".local"])
        self.assertNotIn("archive_routes", json.loads(engine.settings.read_bytes()))

        engine = Engine(DATA, lambda *_: None)
        engine.set_archive(dict(action="prepare", target=target))
        route = engine.archive_state()[target]
        self.location = route["location"]
        self.assertEqual(route["mode"], "pending")
        self.assertEqual(route["server"], self.address)
        self.assertEqual(route["share"], f"share/{TARGET.name}/{self.location}")
        self.assertEqual(self.exports, [".local"])
        with self.assertRaisesRegex(RuntimeError, direct.PENDING):
            Engine(DATA, lambda *_: None).backup()
        self.assertEqual(engine.history(), [previous])
        self.assertEqual(self.exports, [".local"])

        mount = dict(name=self.location, type="cifs", usage="backup", state="active",
                     server=self.address, share=route["share"], read_only=False)
        self.registered.append(mount)
        engine.set_archive(dict(action="verify", target=target))
        self.assertEqual(self.probes, 1)
        self.assertEqual(self.exports, [".local"])
        engine = Engine(DATA, lambda *_: None)
        self.assertEqual(engine.archive_state()[target], dict(route, mode="direct"))
        self.assertFalse(engine.config["enabled"])

        self.registered.remove(mount)
        with self.assertRaisesRegex(RuntimeError, direct.UNAVAILABLE):
            engine.backup()
        self.assertEqual(self.exports, [".local"])
        self.assertEqual(engine.history(), [previous])
        self.registered.append(mount)
        payload = bytes(range(256)) * 100
        sample.write_bytes(payload)
        before = {p.name: p.stat().st_mtime_ns for p in DATA.iterdir()}
        self.data_started, self.archive_polled = threading.Event(), threading.Event()
        phases = []
        engine.phase = lambda target, sources, key, status, *_: phases.append((key, status))
        original_backup = Restic.backup

        def watch_start(instance, *args, **kwargs):
            self.assertFalse(kwargs.get("estimate"))
            self.data_started.set()
            self.assertTrue(self.archive_polled.wait(8))
            return original_backup(instance, *args, **kwargs)

        with patch.object(Restic, "backup", watch_start):
            engine.backup(target)
        for key in ("data", "archive"):
            self.assertIn((key, "running"), phases)
            self.assertIn((key, "success"), phases)
        self.assertEqual({p.name: p.stat().st_mtime_ns for p in DATA.iterdir()}, before)
        self.assertEqual(self.exports, [".local", self.location])
        self.assertEqual(self.probes, 2)
        self.assertEqual(self.reloads, 1)
        latest, earlier = engine.history()
        self.assertEqual(earlier, previous)
        self.assertEqual((ROOT / earlier["archive"]).read_bytes(), prior_full)
        saved = ROOT / latest["archive"]
        self.assertEqual(saved.parent, ROOT / "HA")
        self.assertTrue(os.path.samestat(saved.stat(), self.original))
        self.assertEqual(latest["sha256"], hashlib.sha256(self.content).hexdigest())
        self.assertTrue((ROOT / "history" / (latest["id"] + ".json")).is_file())
        repo = Restic(ROOT / "repository", ROOT / "recovery.key", lambda *_: None)
        self.assertCountEqual(repo.snapshots(), [latest["snapshot"], earlier["snapshot"]])
        engine.check()
        restored = engine.restore(latest["id"], destination=str(RESTORE))
        self.assertEqual((restored / sample.name).read_bytes(), payload)
        recovered = engine.restore(earlier["id"], destination=str(RESTORE))
        self.assertEqual((recovered / sample.name).read_bytes(), b"earlier version")
