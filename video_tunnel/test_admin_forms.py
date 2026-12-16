"""Ordinary form and API fixtures. No listeners, real files or external services."""
import io
import json
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import computers
import queue_limit
import server
import studio
import webui


class AdminForms(unittest.TestCase):
    def setUp(self):
        self.core = SimpleNamespace(TOKEN="fixture-session")
        with patch.object(webui, "ThreadingHTTPServer") as http, patch.object(webui.threading, "Thread"), \
                patch.object(computers, "initialize"), patch.object(Path, "exists", return_value=False):
            webui.serve(self.core)
            handler = http.call_args.args[1]
        self.req = handler.__new__(handler)
        self.req.client_address = ("172.30.32.2", 1234)
        self.req.path = "/api/action"
        self.req.connection = Mock()
        self.req.headers = Message()
        self.req.headers["X-Expander-Token"] = self.core.TOKEN
        self.req.headers["Content-Type"] = "application/json; charset=utf-8"
        self.req.json = lambda status, value: (status, value)
        self.req.send_error = lambda status: (status, None)
        self.body = json.dumps({"action": "language", "language": "en"}).encode()

    def post(self, data=None, length=None):
        data = self.body if data is None else data
        self.req.rfile = io.BytesIO(data)
        del self.req.headers["Content-Length"]
        self.req.headers["Content-Length"] = str(len(data) if length is None else length)
        return self.req.do_POST()

    def test_submit_once_and_refresh_after_update(self):
        with patch.object(webui, "handle", return_value={"message": "saved"}) as action:
            self.assertEqual(self.post(), (200, {"message": "saved"}))
            self.assertEqual(action.call_args.args[1], json.loads(self.body))
            self.req.headers.replace_header("X-Expander-Token", "previous-session")
            self.assertEqual(self.post(), (403, {"error": "sessionExpired"}))
            self.req.client_address = ("192.0.2.1", 1)
            self.assertEqual(self.post(), (403, None))
            action.assert_called_once()

    def test_invalid_or_partial_forms_do_not_reach_settings(self):
        with patch.object(webui, "handle") as action:
            for body in (b"", b"[]", b"{}", b'{"action":"save","id":null}', b'{"action":3}',
                         b'{"action":"save","name":"A","name":"B"}', b'{"action":"save","interval":NaN}'):
                self.assertEqual(self.post(body), (400, {"error": "invalid"}))
            self.assertEqual(self.post(length=len(self.body)+1), (400, {"error": "invalid"}))
            self.assertEqual(self.post(length=65537), (413, {"error": "requestTooLarge"}))
            self.req.headers.replace_header("Content-Type", "text/plain")
            self.assertEqual(self.post(), (415, {"error": "invalid"}))
            action.assert_not_called()

    def test_timeout_and_action_errors_do_not_echo_submitted_values(self):
        with patch.object(webui, "handle", side_effect=ValueError("private form content")) as action:
            with patch.object(webui.time, "monotonic", side_effect=[0,webui.ACTION_TIMEOUT+1]):
                self.assertEqual(self.post(), (408, {"error": "requestTimeout"}))
            action.assert_not_called()
            self.assertEqual(self.post(), (400, {"error": "actionFailed"}))
        with patch("sys.stderr", new_callable=io.StringIO) as log:
            self.req.log_message("%s", "private form content")
            self.assertEqual(log.getvalue(), "")

    def test_invalid_pairing_code_is_actionable(self):
        with patch.object(computers, "registry", return_value={"peers": {}, "plans": {}}), \
                patch.object(studio,"write") as save:
            for code in (None, "incomplete", " " * 513):
                with self.assertRaisesRegex(ValueError, "^pairCode$"):
                    computers.change(server, {"action":"pair", "name":"Encoder", "code":code})
            save.assert_not_called()


class QueueCredentials(unittest.TestCase):
    slug = "demo_immich"
    old = "00000000-0000-4000-8000-000000000001"
    new = "00000000-0000-4000-8000-000000000002"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        context = patch.object(studio, "ROOT", Path(self.tmp.name))
        context.start()
        self.addCleanup(context.stop)
        self.prior = {self.slug: {"id": self.old, "original": 1, "key": "previous-fixture"}}
        studio.write("queue-connections", self.prior)

    def test_unverified_key_never_replaces_the_current_one(self):
        calls = []
        def fixture(slug, port, headers, method, path, body=None):
            calls.append((method, path))
            if path == "auth/login":
                return {"accessToken": "temporary"}
            if path == "api-keys":
                return {"id": self.new, "secret": "replacement-fixture"}
            if path == "api-keys/me":
                return {"id": self.old, "permissions": sorted(queue_limit.PERMISSIONS)}
        with patch.object(queue_limit, "api", side_effect=fixture):
            with self.assertRaisesRegex(ValueError, "^queueConnectFailed$"):
                queue_limit.generate(self.slug, 8080, "test@example.com", "temporary-fixture")
        self.assertEqual(studio.read("queue-connections", {}), self.prior)
        self.assertEqual(calls[-2:], [("DELETE", "api-keys/"+self.new), ("POST", "auth/logout")])
        self.assertNotIn(("DELETE", "api-keys/"+self.old), calls)

    def test_incomplete_immich_reply_does_not_change_connection(self):
        for login in (None, {}, {"accessToken": ""}, {"accessToken": None}):
            with patch.object(queue_limit, "api", return_value=login):
                with self.assertRaisesRegex(ValueError, "^queueLoginFailed$"):
                    queue_limit.generate(self.slug, 8080, "test@example.com", "temporary-fixture")
        for value in (None, False, "3", 0):
            replies = [{"id": self.new, "permissions": sorted(queue_limit.PERMISSIONS)},
                       {"job": {"videoConversion": {"concurrency": value}}}]
            with patch.object(queue_limit, "request", side_effect=replies):
                with self.assertRaisesRegex(ValueError, "^queueConnectFailed$"):
                    queue_limit.connect(self.slug, 8080, "replacement-fixture")
        self.assertEqual(studio.read("queue-connections", {}), self.prior)

    def test_api_does_not_accept_a_truncated_response(self):
        with patch.object(queue_limit.http.client, "HTTPConnection") as factory, \
                patch.object(queue_limit, "MAX_RESPONSE_BYTES", 10):
            response = factory.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"ok":true}'
            with self.assertRaises(ValueError):
                queue_limit.api(self.slug, 8080, {}, "GET", "admin/config")
            response.read.assert_called_once_with(11)
            factory.return_value.close.assert_called_once()
