"""Upgrade a 0.9 installation on private tmpfs mounts with a simulated Supervisor."""
import hashlib
import json
import os
from pathlib import Path
import threading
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
        self.enterContext(patch("supervisor._request", side_effect=AssertionError(
            "A direct backup must never download a local archive.")))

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
            self.assertIsNotNone(self.location)
            self.assertEqual(payload["location"], self.location)
            self.make_export(payload)
            return {"job_id": "test-job"}
        if path == "/jobs/info":
            if self.location:
                self.assertTrue(self.data_started.wait(8), "File copy did not start alongside Supervisor")
                self.archive_polled.set()
            return {"jobs": [dict(uuid="test-job", done=True, reference=self.slug, errors=[])]}
        if path == f"/backups/{self.slug}/info":
            return self.info
        if method == "DELETE":
            self.fail("A direct backup must never delete a Supervisor backup.")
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


    def run_parallel_backup(self, engine, target):
        from filecopy import FileCopy

        self.data_started, self.archive_polled = threading.Event(), threading.Event()
        apply = FileCopy.apply

        def watch_start(instance, *args, **kwargs):
            self.data_started.set()
            self.assertTrue(self.archive_polled.wait(8), "Supervisor did not poll alongside file copy")
            return apply(instance, *args, **kwargs)

        with patch.object(FileCopy, "apply", watch_start):
            engine.backup(target)
        self.assertTrue(self.data_started.is_set() and self.archive_polled.is_set())

    def test_existing_pair_to_verified_direct_backup_and_restore(self):
        import direct
        import filelayout
        from engine import Engine
        from test_engine import DATA, RESTORE, SOURCE, TARGET, legacy_installation, legacy_tree

        target = str(TARGET)
        sample = SOURCE / "sample.bin"
        sample.write_bytes(b"earlier version")
        previous, fingerprint = legacy_installation()
        unchanged = legacy_tree()
        engine = Engine(DATA, lambda *_: None)
        self.assertFalse(engine.file_backup_ready())
        self.assertFalse(engine.config["enabled"])
        self.assertFalse((TARGET / "Zalohy").exists())
        self.assertEqual(engine.history(), [])
        with self.assertRaises((ValueError, RuntimeError)):
            engine.restore(previous["id"], destination=str(RESTORE))
        self.assertFalse(any(RESTORE.iterdir()))
        with self.assertRaisesRegex(RuntimeError, "Confirm file backup mode"):
            engine.backup()
        self.assertFalse((TARGET / "Zalohy").exists())
        self.assertEqual(legacy_tree(), unchanged)
        self.assertFalse(self.exports)
        self.assertNotIn("archive_routes", json.loads(engine.settings.read_bytes()))

        engine.enable_file_mode()
        engine = Engine(DATA, lambda *_: None)
        self.assertTrue(engine.file_backup_ready())
        self.assertEqual(legacy_tree(), unchanged)
        self.assertEqual(engine.config["schedule"], "02:15")
        self.assertFalse(engine.config["enabled"])
        engine.set_archive(dict(action="prepare", target=target))
        route = engine.archive_state()[target]
        self.location = route["location"]
        self.assertEqual(route["mode"], "pending")
        self.assertEqual(route["server"], self.address)
        self.assertEqual(route["share"], f"share/{TARGET.name}/{self.location}")
        self.assertFalse(self.exports)
        with self.assertRaisesRegex(RuntimeError, direct.PENDING):
            Engine(DATA, lambda *_: None).backup()
        self.assertEqual(engine.history(), [])
        self.assertFalse(self.exports)

        mount = dict(name=self.location, type="cifs", usage="backup", state="active",
                     server=self.address, share=route["share"], read_only=False)
        self.registered.append(mount)
        engine.set_archive(dict(action="verify", target=target))
        self.assertEqual(self.probes, 1)
        self.assertFalse(self.exports)
        engine = Engine(DATA, lambda *_: None)
        self.assertEqual(engine.archive_state()[target], dict(route, mode="direct"))
        self.assertEqual(json.loads(engine.settings.read_bytes())["archive_routes"][target]["repository"],
                         fingerprint)
        self.assertFalse(engine.config["enabled"])

        self.registered.remove(mount)
        with self.assertRaisesRegex(RuntimeError, direct.UNAVAILABLE):
            engine.backup()
        self.assertFalse(self.exports)
        self.assertEqual(engine.history(), [])
        self.registered.append(mount)
        payload = bytes(range(256)) * 100
        sample.write_bytes(payload)
        before = {p.name: p.stat().st_mtime_ns for p in DATA.iterdir()}
        phases = []
        engine.phase = lambda target, sources, key, status, *_: phases.append((key, status))
        self.run_parallel_backup(engine, target)
        for key in ("data", "archive"):
            self.assertIn((key, "running"), phases)
            self.assertIn((key, "success"), phases)
        self.assertEqual({p.name: p.stat().st_mtime_ns for p in DATA.iterdir()}, before)
        self.assertEqual(self.exports, [self.location])
        self.assertEqual(self.probes, 2)
        self.assertEqual(self.reloads, 1)
        latest, = engine.history()
        self.assertEqual(legacy_tree(), unchanged)
        root = TARGET / "Zalohy"
        self.assertEqual(engine._base(), root)
        self.assertEqual(filelayout.identity(TARGET), fingerprint)
        self.assertEqual(filelayout.key_path(TARGET).read_bytes(), (DATA / "recovery.key").read_bytes())
        self.assertEqual(latest["format"], "files")
        self.assertEqual(latest["id"], latest["snapshot"])
        self.assertEqual((root / latest["folders"][str(SOURCE)] / "Aktualni" / sample.name).read_bytes(), payload)
        saved = root / latest["archive"]
        self.assertEqual(saved.parent, root / "Home_Assistant")
        self.assertTrue(os.path.samestat(saved.stat(), self.original))
        self.assertEqual(latest["sha256"], hashlib.sha256(self.content).hexdigest())
        self.assertTrue((root / "Obnova" / "Katalog" / (latest["id"] + ".json")).is_file())
        self.assertEqual(latest["files"], 1)
        self.assertEqual(latest["bytes"], len(payload))
        engine.check()
        restored = engine.restore(latest["id"], destination=str(RESTORE))
        self.assertEqual((restored / sample.name).read_bytes(), payload)
        with self.assertRaises(ValueError):
            engine.restore(previous["id"], destination=str(RESTORE))
        self.assertEqual(list((RESTORE / "restored").glob("*/sample.bin")), [restored / sample.name])
        self.assertEqual(legacy_tree(), unchanged)

        # Approval is consumed only once. The old sibling must not mask a
        # detached or missing Zalohy directory after a restart.
        detached = TARGET / "detached"
        root.rename(detached)
        restarted = Engine(DATA, lambda *_: None)
        self.assertEqual(restarted.setup_status(), "offline")
        with self.assertRaisesRegex(RuntimeError, "Configured repository missing"):
            restarted.backup()
        self.assertFalse(root.exists())
        self.assertEqual(legacy_tree(), unchanged)
        detached.rename(root)
        self.assertEqual(restarted.setup_status(), "ready")
