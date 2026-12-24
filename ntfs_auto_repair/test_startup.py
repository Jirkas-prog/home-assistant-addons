"""Isolated Supervisor and USB hotplug tests. No host device or API access."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server
import startup
from test_repair import row


def rule(app, *volumes):
    return {"slug": app, "disks": [list(server.identity(row(i))) for i in volumes]}


class StartupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        server.DATA = Path(tmp.name)
        server.restarting = False
        server.app.config.update(TESTING=True, INGRESS_PEERS={"127.0.0.1"})
        self.client = server.app.test_client()
        self.disks = [row(1), row(2)]
        (server.DATA / "options.json").write_text(json.dumps({"partitions": self.disks}))
        self.apps = {name: dict(slug=name, name=name, state="stopped", boot="manual")
                     for name in ("local_share", "local_index")}
        self.apps["local_system"] = dict(self.apps["local_share"], slug="local_system", system_managed=True)
        self.owner = dict(slug="repo_ntfs_auto_repair", boot="auto")
        self.starts = []
        self.trace = []
        self.state = "startup"
        self.post_state = "started"
        self.fail = False
        self.results = {}
        for name, effect in (("startup.api", self.api), ("server.inventory", lambda: self.disks),
                             ("server.inspect_volume", self.inspect)):
            mock = patch(name, side_effect=effect)
            mock.start()
            self.addCleanup(mock.stop)
        self.reboot("initial")
        self.run_scan()

    def api(self, path, data=None):
        if self.fail:
            raise OSError("temporarily unavailable")
        if path == "addons/self/info":
            return self.owner
        if path == "addons":
            return {"addons": [{k: v for k, v in app.items() if k != "boot"}
                               for app in self.apps.values()] + [dict(self.owner, name="self", state="started")]}
        if path == "info":
            return {"state": self.state}
        _, slug, action = path.split("/")
        if action == "info":
            return dict(self.apps[slug], options={"private": "do not forward"})
        self.assertEqual(action, "start")
        self.assertEqual(data, {})
        self.trace.append(slug)
        self.starts.append(slug)
        if self.fail_post:
            raise TimeoutError("no response")
        self.apps[slug]["state"] = self.post_state
        return {}

    def inspect(self, disk, repair):
        self.trace.append((disk["uuid"], repair))
        return self.results.get(disk["uuid"], "clean")

    def reboot(self, boot="next"):
        self.fail_post = False
        with patch("startup.boot_id", return_value=boot):
            server.setup()
        self.gate = server.startup
        self.get()

    def get(self):
        return self.client.get("/api/state").get_json()

    def save(self, *rules, code=200, token=None):
        headers = {"X-NTFS-UI": "1", "X-NTFS-Revision": token or self.get()["revision"]}
        result = self.client.post("/api/startup", json={"rules": list(rules)}, headers=headers)
        self.assertEqual(result.status_code, code)

    def poll(self):
        self.gate.poll_at = 0
        self.gate.poll(server.settings()["auto"], set(map(startup.identity, server.selection)), server.inventory)

    def run_scan(self):
        server.scan()
        self.poll()

    def test_enable_is_inert_then_checked_once_per_host_boot(self):
        self.save(rule("local_share", 1, 2))
        self.reboot("initial")
        self.run_scan()
        self.assertEqual(self.gate.statuses["local_share"], "next_boot")
        self.assertFalse(self.starts)
        self.reboot()
        self.trace.clear()
        self.results = {"TEST1": "mirror_repaired", "TEST2": "repaired"}
        self.poll()
        self.assertEqual(self.gate.statuses["local_share"], "checking")
        self.run_scan()
        self.assertEqual(self.trace, [("TEST1", True), ("TEST2", True), "local_share"])
        self.assertEqual(self.gate.statuses["local_share"], "started")
        self.apps["local_share"]["state"] = "stopped"
        self.reboot()
        self.run_scan()
        self.assertEqual(self.starts, ["local_share"])
        self.assertNotIn("do not forward", json.dumps(self.get()))

    def test_independent_rules_missing_and_late_disk(self):
        self.save(rule("local_share", 1, 2), rule("local_index", 1))
        self.reboot()
        self.disks = [row(1)]
        self.run_scan()
        self.assertEqual(self.starts, ["local_index"])
        self.assertEqual(self.gate.statuses["local_share"], "waiting_disk")
        self.disks.append(row(2))
        self.run_scan()
        self.assertEqual(self.starts, ["local_index", "local_share"])

    def test_previous_error_waits_for_all_required_checks(self):
        self.save(rule("local_index", 1, 2))
        self.reboot()
        self.apps["local_index"]["state"] = "error"
        self.results = {"TEST1": "mirror_repaired", "TEST2": "check_error"}
        self.trace.clear()
        self.poll()
        self.assertEqual(self.gate.statuses["local_index"], "checking")
        second = self.disks.pop()
        self.run_scan()
        self.assertEqual(self.gate.statuses["local_index"], "waiting_disk")
        self.disks.append(second)
        self.run_scan()
        self.assertEqual(self.gate.statuses["local_index"], "blocked")
        self.assertFalse(self.starts)
        self.results.clear()
        server.perform(second, "check")
        self.poll()
        self.assertEqual(self.trace, [("TEST1", True), ("TEST2", True), ("TEST2", False), "local_index"])
        self.assertEqual(self.gate.statuses["local_index"], "started")
        self.apps["local_index"]["state"] = "error"
        self.poll()
        self.reboot()
        self.run_scan()
        self.assertEqual(self.starts, ["local_index"])

    def test_error_after_accepted_start_is_reconciled_without_retry(self):
        self.save(rule("local_share", 1))
        self.reboot()
        self.apps["local_share"]["state"] = self.post_state = "error"
        self.run_scan()
        self.assertEqual(self.starts, ["local_share"])
        self.assertEqual(self.gate.statuses["local_share"], "failed")
        self.poll()
        self.reboot()
        self.run_scan()
        self.assertEqual(self.gate.statuses["local_share"], "failed")
        self.apps["local_share"]["state"] = "started"
        self.poll()
        self.assertEqual(self.gate.statuses["local_share"], "started")
        self.assertEqual(self.starts, ["local_share"])

    def test_delayed_error_after_start_is_reported_once(self):
        self.save(rule("local_share", 1))
        self.reboot()
        self.apps["local_share"]["state"] = "error"
        self.post_state = "startup"
        self.run_scan()
        self.assertEqual(self.gate.statuses["local_share"], "starting")
        self.apps["local_share"]["state"] = "error"
        self.poll()
        self.assertEqual(self.gate.statuses["local_share"], "failed")
        self.reboot()
        self.run_scan()
        self.assertEqual(self.starts, ["local_share"])

    def test_previous_error_does_not_allow_retry_after_timeout(self):
        self.save(rule("local_index", 1))
        self.reboot()
        self.apps["local_index"]["state"] = "error"
        self.fail_post = True
        self.run_scan()
        self.assertEqual(self.gate.statuses["local_index"], "uncertain")
        self.poll()
        self.reboot()
        self.run_scan()
        self.assertEqual(self.starts, ["local_index"])

    def test_failed_busy_or_unsafe_disks_never_start(self):
        self.save(rule("local_share", 1))
        for error in ("dirty", "access", "offline", "check_error", "repair_error", "identity",
                      "in_use", "hibernated", "mirror_difference", "unknown"):
            with self.subTest(error=error):
                self.reboot(error)
                self.results["TEST1"] = error
                self.run_scan()
                self.run_scan()
                self.assertEqual(self.gate.statuses["local_share"], "blocked")
                self.assertFalse(self.starts)
        self.results.clear()
        server.perform(row(1), "check")
        self.poll()
        self.assertEqual(self.starts, ["local_share"])

    def test_no_old_proof_after_reconnect_or_identity_change(self):
        self.save(rule("local_share", 1))
        self.reboot()
        server.scan()
        original = self.disks[0]
        for change in ({"generation": "13"}, {"number": "8:7"}, {"uuid": "OTHER"}, {"device": "/dev/other"}):
            self.disks[0] = original | change
            self.poll()
            self.assertFalse(self.starts)
        self.disks = [original, original]
        self.poll()
        self.assertFalse(self.starts)

    def test_auto_conflict_and_unavailable_supervisor(self):
        self.save(rule("local_share", 1))
        self.reboot()
        self.apps["local_share"]["boot"] = "auto"
        self.run_scan()
        self.assertEqual(self.gate.statuses["local_share"], "boot_conflict")
        self.apps["local_share"]["boot"] = "manual"
        self.fail = True
        self.run_scan()
        self.assertFalse(self.gate.available)
        self.fail = False
        for state in ("freeze", "shutdown", "unknown"):
            self.state = state
            self.poll()
        self.assertFalse(self.starts)
        self.state = "running"
        self.run_scan()
        self.assertEqual(self.starts, ["local_share"])

    def test_already_running_is_not_restarted(self):
        self.save(rule("local_share", 1))
        self.reboot()
        self.apps["local_share"]["state"] = "started"
        self.run_scan()
        self.apps["local_share"]["state"] = "stopped"
        self.run_scan()
        self.assertFalse(self.starts)

    def test_timeout_is_not_retried_after_restart(self):
        self.save(rule("local_share", 1))
        self.reboot()
        self.fail_post = True
        self.run_scan()
        self.reboot()
        self.run_scan()
        self.assertEqual(self.gate.statuses["local_share"], "uncertain")
        self.apps["local_share"]["state"] = "started"
        self.poll()
        self.assertEqual(self.gate.statuses["local_share"], "started")
        self.assertEqual(self.starts, ["local_share"])

    def test_reject_bad_targets_and_stale_edits(self):
        for name in ("self", "repo_ntfs_auto_repair", "local_system", "absent"):
            self.save(rule(name, 1), code=409)
        for name in ("", "a/../start", "a?b", "local_share\n"):
            self.save(rule(name, 1), code=400)
        self.save(rule("local_share"), code=400)
        self.save(rule("local_share", 1, 1), code=400)
        self.save(rule("local_share", 3), code=409)
        self.save(rule("local_share", 1), rule("local_share", 2), code=400)
        token = self.get()["revision"]
        self.save(rule("local_share", 1))
        self.save(code=412, token=token)
        res = self.client.post("/api/selection", json=[], headers={"X-NTFS-UI": "1"})
        self.assertEqual(res.status_code, 409)
        self.fail = True
        self.poll()
        self.save()
        self.assertEqual(self.get()["startup"]["rules"], [])
        self.assertFalse(self.starts)

    def test_disabled_or_unidentified_host_cannot_trigger_start(self):
        self.save(rule("local_share", 1))
        self.reboot(None)
        self.run_scan()
        self.assertEqual(self.gate.statuses["local_share"], "boot_unknown")
        self.reboot()
        self.owner["boot"] = "manual"
        self.run_scan()
        self.assertEqual(self.gate.statuses["local_share"], "own_boot")
        self.owner["boot"] = "auto"
        self.client.post("/api/settings", json={"auto": False, "language": "cs"}, headers={"X-NTFS-UI": "1"})
        self.run_scan()
        self.assertFalse(self.starts)
        self.assertEqual(self.gate.statuses["local_share"], "paused")
