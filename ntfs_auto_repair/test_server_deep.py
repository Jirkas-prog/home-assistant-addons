"""Exercise the HTTP boundary and durable startup gate without opening any device."""
import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

import deep
import server
from test_repair import row


class FakeChecks:
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.report = None
        self.begin = Mock(side_effect=self._begin)
        self.run = Mock(side_effect=self._run)
        self.interrupt = Mock(side_effect=self._interrupt)
        self.outcome = "deep_clean"

    def _begin(self, disk, action, data):
        self.report = {"running": True, "examples": ["private-file"], "token": "private-token"}
        return True

    def _run(self, disk, action):
        self.started.set()
        if not self.release.wait(5):
            raise TimeoutError
        self.report.update(running=False, result=self.outcome)
        return self.outcome

    def _interrupt(self, action):
        result = server.INTERRUPTED[action]
        self.report = {"running": False, "result": result}
        return result

    def snapshot(self):
        return dict(self.report) if self.report else None


class ServerDeepTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.disk = row(1)
        self.rows = [self.disk, row(2)]
        for attr, value in (("DATA", Path(tmp.name)), ("operation", threading.Lock()),
                            ("poll_requested", threading.Event()), ("restarting", False),
                            ("DeepChecks", FakeChecks), ("inventory", lambda: self.rows),
                            ("inspect_volume", Mock(return_value="clean"))):
            mocked = patch.object(server, attr, value)
            mocked.start()
            self.addCleanup(mocked.stop)
        (server.DATA / "options.json").write_text(json.dumps({"partitions": [self.disk]}))
        server.app.config.update(TESTING=True, INGRESS_PEERS={"127.0.0.1"})
        self.client = server.app.test_client()
        self.setup_server()
        self.addCleanup(self.finish)

    def setup_server(self):
        with patch("startup.boot_id", return_value="example-boot"):
            server.setup()
        server.startup.rules["local_share"] = [list(server.identity(self.disk))]

    def finish(self):
        if isinstance(server.deep, FakeChecks):
            server.deep.release.set()
        self.assertTrue(server.operation.acquire(timeout=5))
        server.operation.release()

    def state(self):
        return self.client.get("/api/state").get_json()

    def post(self, action, generation="9", **extra):
        headers = {"X-NTFS-UI": "1"}
        if generation is not None:
            headers["X-NTFS-Generation"] = generation
        body = dict(device=self.disk["device"], uuid=self.disk["uuid"], action=action)
        if action == "repair_links":
            body.update(confirmation=self.disk["uuid"], backup=True, token="private-token")
        return self.client.post("/api/action", json=body | extra, headers=headers)

    def gate(self):
        return server.startup.disk_status("local_share", {server.identity(self.disk)}, self.rows)

    def test_async_actions_hold_the_operation_until_the_worker_finishes(self):
        for action, accepted, outcome in (("deep", "deep_started", "deep_clean"),
                                          ("repair_links", "links_started", "links_repaired")):
            with self.subTest(action=action):
                self.setup_server()
                server.startup.checks[server.connection(self.disk)] = "clean"
                server.deep.outcome = outcome
                response = self.post(action)
                self.assertEqual((response.status_code, response.json), (202, {"result": accepted}))
                self.assertTrue(server.deep.started.wait(3))
                server.deep.run.assert_called_once_with(self.disk, action)
                state = self.state()
                self.assertTrue(state["busy"] and state["deep"]["running"])
                self.assertEqual(state["deep"]["examples"], ["private-file"])
                self.assertIsNotNone(self.gate())
                for other in ("check", "repair", "deep", "repair_links"):
                    self.assertEqual(self.post(other).status_code, 409)
                self.assertEqual(self.client.post("/api/selection", json=[],
                                                 headers={"X-NTFS-UI": "1"}).status_code, 409)
                self.finish()
                state = self.state()
                self.assertFalse(state["busy"] or state["deep"]["running"])
                self.assertEqual(state["deep"]["result"], outcome)
                last = state["events"][0]
                self.assertEqual((last["action"], last["result"]), (action, outcome))
                self.assertIsNone(self.gate())
                self.assertTrue(server.poll_requested.is_set())
                with server.database() as db:
                    self.assertIsNone(db.execute("SELECT * FROM deep_guard").fetchone())
                server.inspect_volume.assert_not_called()

    def test_reject_untrusted_or_stale_requests_before_begin(self):
        for action in ("deep", "repair_links"):
            for generation in (None, "8"):
                self.assertEqual(self.post(action, generation).status_code, 409)
            self.assertEqual(self.post(action, device=row(2)["device"], uuid="TEST2").status_code, 409)
            self.assertEqual(self.post(action, device="/dev/unknown").status_code, 409)
            self.assertEqual(self.post(action, device=[]).status_code, 400)
            self.assertEqual(self.post(action, path="/dev/unknown").status_code, 400)
            self.assertEqual(self.post(action, links=[123]).status_code, 400)
            self.rows = [self.disk, dict(self.disk)]
            self.assertEqual(self.post(action).status_code, 409)
            self.rows = []
            self.assertEqual(self.post(action).status_code, 409)
            self.rows = [self.disk]
            server.restarting = True
            self.assertEqual(self.post(action).status_code, 409)
            server.restarting = False
        server.deep.begin.assert_not_called()
        server.deep.begin.side_effect = None
        server.deep.begin.return_value = False
        self.assertEqual(self.post("repair_links", token="stale").status_code, 409)
        args = server.deep.begin.call_args.args
        self.assertEqual(args[:2], (self.disk, "repair_links"))
        self.assertEqual((args[2]["token"], args[2]["backup"], args[2]["confirmation"]),
                         ("stale", True, self.disk["uuid"]))
        server.deep.run.assert_not_called()
        self.assertFalse(self.state()["busy"])
        self.assertFalse(self.state()["events"])
        self.assertEqual(self.post("check", None).status_code, 200)

    def test_api_uses_only_the_current_server_generated_repair_plan(self):
        instruction = b"synthetic-instruction"
        issue = (1, (instruction,))
        with (patch.object(server, "deep", deep.DeepChecks()),
              patch("deep._present", return_value=True),
              patch("deep.inspect_volume", return_value="clean"),
              patch("deep._exclusive", side_effect=lambda *args: nullcontext(123)),
              patch("deep._verified", return_value=True),
              patch("deep._scan", side_effect=[issue, issue, (0, ())]),
              patch("deep._write_link") as write):
            self.assertEqual(self.post("repair_links").status_code, 409)
            self.assertEqual(self.post("deep").status_code, 202)
            self.finish()
            report = self.state()["deep"]
            token = report["token"]
            self.assertTrue(report["can_repair"])
            self.assertEqual(self.gate(), "blocked")
            for change in ({"backup": False}, {"confirmation": "OTHER"}, {"token": "expired"}):
                self.assertEqual(self.post("repair_links", **({"token": token} | change)).status_code, 409)
            write.assert_not_called()
            self.assertEqual(self.post("repair_links", token=token).status_code, 202)
            self.finish()
            write.assert_called_once_with(123, instruction)
            self.assertIsNone(self.gate())
            self.assertEqual(self.post("repair_links", token=token).status_code, 409)
            self.assertNotIn(token, json.dumps(self.state()))

    def test_basic_repairs_and_restart_cannot_clear_a_failed_deep_check(self):
        server.deep.outcome = "deep_errors"
        self.assertEqual(self.post("deep").status_code, 202)
        self.finish()
        self.assertEqual(self.gate(), "blocked")
        for action, result in (("check", "clean"), ("repair", "repaired")):
            server.inspect_volume.return_value = result
            self.assertEqual(self.post(action).json["result"], result)
            self.assertEqual(self.gate(), "blocked")
        self.setup_server()
        server.scan()
        self.assertEqual(self.gate(), "blocked")
        self.assertEqual(server.inspect_volume.call_count, 2)
        server.deep.outcome = "links_changed"
        self.assertEqual(self.post("repair_links").status_code, 202)
        self.finish()
        self.assertEqual(self.gate(), "blocked")
        server.deep.outcome = "deep_clean"
        self.assertEqual(self.post("deep").status_code, 202)
        self.finish()
        self.assertIsNone(self.gate())
        self.setup_server()
        self.assertEqual(self.gate(), "checking")
        server.scan()
        self.assertIsNone(self.gate())

    def test_crash_recovery_records_one_event_without_resuming_or_saving_details(self):
        with patch("server.threading.Thread.start"):
            self.assertEqual(self.post("repair_links").status_code, 202)
        self.assertTrue(server.operation.locked())
        with server.database() as db:
            marker = dict(db.execute("SELECT * FROM deep_guard").fetchone())
        self.assertIsNone(marker["result"])
        for private in (self.disk["device"], self.disk["uuid"], "private-token", "private-file"):
            self.assertNotIn(private, json.dumps(marker))
        # A new process has no locks or in-memory reports from the old worker.
        server.operation = threading.Lock()
        self.setup_server()
        self.setup_server()
        state = self.state()
        self.assertFalse(state["busy"])
        self.assertIsNone(state["deep"])
        self.assertNotIn("private-", json.dumps(state))
        self.assertEqual([(e["action"], e["result"]) for e in state["events"]],
                         [("repair_links", "links_interrupted")])
        server.scan()
        self.assertEqual(self.gate(), "blocked")
        server.deep.run.assert_not_called()
        server.inspect_volume.assert_not_called()
        self.rows = [self.disk | {"generation": "10"}]
        self.assertEqual(self.gate(), "checking")
        server.scan()
        self.assertIsNone(self.gate())
        server.inspect_volume.assert_called_once_with(self.rows[0], True)

    def test_unavailable_volume_is_not_persistently_marked_damaged(self):
        for result in ("in_use", "identity", "access", "offline"):
            with self.subTest(result=result):
                server.deep.outcome = result
                self.assertEqual(self.post("deep").status_code, 202)
                self.finish()
                self.assertEqual(self.gate(), "blocked")
                self.assertIsNone(server.blocked_result(self.disk))
                self.setup_server()
                server.scan()
                self.assertIsNone(self.gate())
        self.assertEqual(server.inspect_volume.call_count, 4)

    def test_unavailable_retry_cannot_erase_an_earlier_failure(self):
        for result in ("deep_errors", "links_failed", "in_use", "identity"):
            server.deep.outcome = result
            action = "repair_links" if result == "links_failed" else "deep"
            self.assertEqual(self.post(action).status_code, 202)
            self.finish()
            self.setup_server()
            server.scan()
            self.assertEqual(self.gate(), "blocked")
            server.inspect_volume.assert_not_called()
        self.assertEqual(server.blocked_result(self.disk), "links_failed")

    def test_worker_and_thread_launch_failures_release_the_lock(self):
        server.deep.run.side_effect = RuntimeError("private-filename")
        with self.assertLogs(level="ERROR") as logged:
            self.assertEqual(self.post("deep").status_code, 202)
            self.finish()
        self.assertNotIn("private-filename", str(logged.output))
        server.deep.interrupt.assert_called_once_with("deep")
        self.assertEqual(self.state()["events"][0]["result"], "deep_interrupted")
        self.assertEqual(self.gate(), "blocked")
        with patch("server.threading.Thread.start", side_effect=RuntimeError("cannot launch")):
            self.assertEqual(self.post("repair_links").status_code, 503)
        self.assertFalse(self.state()["busy"] or self.state()["deep"]["running"])
        self.assertEqual(self.state()["events"][0]["result"], "links_interrupted")
        self.assertEqual(self.gate(), "blocked")

    def test_failed_result_commit_keeps_the_interrupted_gate(self):
        response = self.post("deep")
        self.assertEqual(response.status_code, 202)
        with patch("server.event", side_effect=sqlite3.OperationalError("disk full")), self.assertLogs(level="ERROR"):
            self.finish()
        self.assertEqual(self.gate(), "blocked")
        self.assertEqual(self.state()["deep"]["result"], "deep_interrupted")
        self.setup_server()
        self.assertEqual(self.state()["events"][0]["result"], "deep_interrupted")
        server.scan()
        self.assertEqual(self.gate(), "blocked")
        server.inspect_volume.assert_not_called()

    def test_neither_a_basic_result_nor_auto_toggle_can_bypass_the_guard(self):
        server.deep.outcome = "clean"
        with self.assertLogs(level="ERROR"):
            self.assertEqual(self.post("deep").status_code, 202)
            self.finish()
        self.assertEqual(self.gate(), "blocked")
        for enabled in (False, True):
            response = self.client.post("/api/settings", json={"auto": enabled, "language": "en"},
                                        headers={"X-NTFS-UI": "1"})
            self.assertEqual(response.status_code, 200)
            server.scan()
        self.assertEqual(self.gate(), "blocked")
        server.inspect_volume.assert_not_called()
