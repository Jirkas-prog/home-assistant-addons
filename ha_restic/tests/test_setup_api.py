"""Exercise an installation via the real HTTP controller in the offline test image."""
import http.client
import io
import json
import os
from pathlib import Path
import threading
import time
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout


@unittest.skipUnless(os.environ.get("HA_RESTIC_INTEGRATION") == "1" and Path("/.dockerenv").is_file(),
                     "requires the isolated setup test container")
class FirstRunTests(unittest.TestCase):
    def test_setup_over_ingress_and_restart(self):
        import server
        from test_engine import SOURCE, TARGET, DATA, ROOT, RESTORE
        from engine import DEFAULTS

        volumes = {line.split()[4]: line.split(" - ")[1].split()[0]
                   for line in Path("/proc/self/mountinfo").read_text().splitlines()}
        for disk in (SOURCE, TARGET, DATA, RESTORE):
            self.assertEqual(volumes.get(str(disk)), "tmpfs")
            self.assertFalse(any(disk.iterdir()))
        self.enterContext(patch("server.INGRESS", "127.0.0.1"))
        service = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        service.control = server.Controller(DATA)
        threading.Thread(target=service.serve_forever, daemon=True).start()
        self.addCleanup(service.server_close)
        self.addCleanup(service.shutdown)

        def api(action="state", payload=None, expect=200):
            con = http.client.HTTPConnection(*service.server_address, timeout=15)
            con.request("GET" if payload is None else "POST", "/api/" + action,
                        None if payload is None else json.dumps(payload),
                        {"X-Restic-UI": "1", "Content-Type": "application/json"})
            rsp = con.getresponse()
            result = json.loads(rsp.read())
            con.close()
            self.assertEqual(rsp.status, expect, result)
            return result

        def finish():
            deadline = time.monotonic() + 180
            while (state := api())["job"]["running"] and time.monotonic() < deadline:
                time.sleep(.25)
            self.assertEqual(state["job"]["status"], "success", state)
            return state

        self.assertNotIn("restic", api())
        self.assertEqual(api()["setup"], "new")
        self.assertEqual(api()["jobs"], [])
        self.assertEqual(api()["targets"], {})
        self.assertEqual(api()["system"]["total"], os.statvfs(DATA).f_blocks * os.statvfs(DATA).f_frsize)
        options = DATA / "options.json"
        options.write_text(json.dumps({"initial_source": "/media/disconnected"}))
        service.control = server.Controller(DATA)
        self.assertEqual(api()["setup"], "new")
        options.write_text(json.dumps(dict(initial_source=str(SOURCE), target=str(TARGET),
                                           accepted=True, enabled=True)))
        startup = io.StringIO()
        with redirect_stdout(startup):
            service.control = server.Controller(DATA)
        self.assertNotIn(str(SOURCE), startup.getvalue())
        self.assertIn("Configured sources: 1, available: 1.", startup.getvalue())
        waiting = api()
        self.assertEqual(waiting["setup"], "waiting")
        self.assertEqual(waiting["jobs"], [dict(source=str(SOURCE), target="", enabled=False)])
        self.assertFalse(waiting["ready"] or waiting["config"]["enabled"] or waiting["config"]["accepted"])
        self.assertFalse((DATA / "recovery.key").exists())
        for action in ("backup", "quick-check", "check", "restore"):
            api(action, {}, 400)
        self.assertFalse(any(TARGET.iterdir()))
        config = dict(DEFAULTS, source=str(SOURCE), target=str(TARGET),
                      schedule="00:00", enabled=True, reserve_gb=1, accepted=True)
        api("config", config, 400)
        devices = [d.stat().st_dev for d in (SOURCE, TARGET)]
        api("setup", dict(config=dict(config, accepted=False), devices=devices), 400)
        api("setup", dict(config=dict(config, source=str(TARGET)), devices=devices), 400)
        api("setup", dict(config=config, devices=devices[::-1]), 400)
        api("backup", {}, 400)
        self.assertFalse(any(TARGET.iterdir()))
        (SOURCE / "original.txt").write_text("unchanged")
        api("setup", dict(config=config, devices=devices))
        state = finish()
        self.assertEqual(state["setup"], "ready")
        self.assertTrue(state["ready"])
        self.assertEqual(state["history"], [])
        self.assertEqual(state["config"], config)
        self.assertEqual(state["targets"], {str(TARGET): "ready"})
        self.assertEqual(state["jobs"], [dict(source=str(SOURCE), target=str(TARGET), enabled=True)])
        self.assertEqual(state["scheduled"], state["now"][:10])
        identity = ROOT / "Obnova/identita.json"
        self.assertTrue(identity.is_file())
        self.assertTrue((ROOT / "Obnova/Postup.txt").is_file())
        self.assertNotIn((ROOT / "Obnova/recovery.key").read_text().strip(), json.dumps(state))
        self.assertNotIn("repository_sha256", json.dumps(state))
        self.assertFalse(any((ROOT / "Home_Assistant").iterdir()))
        self.assertFalse(any((ROOT / "Obnova/Katalog").iterdir()))
        self.assertFalse((TARGET / "ResticBackup").exists())
        service.control = server.Controller(DATA)
        self.assertEqual(api()["setup"], "ready")
        api("config", dict(config, target=str(RESTORE)), 400)
        api("config", dict(config, schedule="04:12", enabled=False))
        self.assertFalse(api()["config"]["enabled"])
        self.assertEqual(api()["config"]["schedule"], "04:12")
        self.assertEqual((SOURCE / "original.txt").read_text(), "unchanged")
        self.assertFalse(any(RESTORE.iterdir()))

        jobs = state["jobs"] + [dict(source=str(RESTORE), target=str(TARGET), enabled=True)]
        proposal = dict(jobs=jobs, accepted=True, reserve_gb=1, schedule="00:00", enabled=True)
        selection = {str(d): d.stat().st_dev for d in (SOURCE, RESTORE, TARGET)}
        api("manage", dict(config=dict(proposal, accepted=False), devices=selection), 400)
        api("manage", dict(config=proposal, devices=devices), 400)
        api("manage", dict(config=proposal, devices={**selection, str(RESTORE): -1}), 400)
        api("manage", dict(config=proposal, devices=selection))
        managed = finish()
        self.assertEqual(managed["jobs"], jobs)
        self.assertEqual(managed["job"]["action"], "manage")
        self.assertTrue(managed["ready"])
        self.assertEqual(managed["scheduled"], managed["now"][:10])
        service.control = server.Controller(DATA)
        self.assertEqual(api()["jobs"], jobs)
        api("setup", dict(config=config, devices=devices), 400)
        api("config", config, 400)
        api("config", dict(managed["config"], jobs=jobs[1:]), 400)
        api("config", dict(managed["config"], enabled=False, schedule="02:17"))
        self.assertEqual(api()["jobs"], jobs)
        self.assertFalse(api()["config"]["enabled"])
        api("check", {"target": str(TARGET)}, 400)
        api("quick-check", {"full": True}, 400)
        with patch.object(service.control.engine, "quick_check",
                          return_value={"status": "ok", "samples": 1}) as quick:
            api("quick-check", {"target": str(TARGET)})
            state = finish()
            self.assertEqual(state["job"]["quick"]["samples"], 1)
            self.assertEqual(state["job"]["target"], str(TARGET))
            quick.assert_called_once_with(restore=False, target=str(TARGET))
        for action in ("check", "backup"):
            api(action, {"target": str(RESTORE)}, 400)
            api(action, {"target": None}, 400)
            api(action, {"target": str(TARGET), "unrelated": True}, 400)
            with patch.object(service.control.engine, action) as invoke:
                api(action, {"target": str(TARGET), **({"full": True} if action == "check" else {})})
                finish()
                invoke.assert_called_once_with(target=str(TARGET))
        request = dict(id="a" * 32, destination=str(RESTORE), empty_root=False,
                       expected_device=selection[str(RESTORE)], target=str(TARGET), source=str(SOURCE))
        api("restore", dict(request, source="/media/../etc"), 400)
        api("restore", dict(request, target=str(RESTORE)), 400)
        with patch.object(service.control.engine, "restore") as restore:
            api("restore", request)
            finish()
            restore.assert_called_once_with(**request)
        api("manage", dict(config=dict(proposal, jobs=[], accepted=False), devices={}))
        self.assertEqual(finish()["setup"], "new")
        service.control = server.Controller(DATA)
        self.assertEqual(api()["jobs"], [])
        self.assertFalse(api()["config"]["enabled"])
        self.assertTrue(identity.is_file())
        self.assertFalse((TARGET / "ResticBackup").exists())
        self.assertFalse(any(RESTORE.iterdir()))
