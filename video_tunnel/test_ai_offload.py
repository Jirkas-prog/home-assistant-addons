"""AI routing tests use isolated state, synthetic media and loopback sockets only."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
import hmac
import http.client
import json
from pathlib import Path
import secrets
import socket
import struct
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import ai_offload as ai
import ai_transport as wire
import queue_limit
import studio
import webui


SLUG = "example_immich"
URL = "http://example-video-tunnel:3003"
MIME = "multipart/form-data; boundary=example"
TASKS = ("clip", "face", "ocr")


def form(entries=b'{"clip":{"textual":{"modelName":"sample"}}}', field=b"text"):
    data = b'"; filename="blob"\r\nContent-Type: image/jpeg\r\n\r\n\xff\xd8\xff\xd9' if field == b"image" else b'"\r\n\r\nsample text'
    return (b'--example\r\nContent-Disposition: form-data; name="entries"\r\n\r\n' + entries
            + b'\r\n--example\r\nContent-Disposition: form-data; name="' + field + data + b'\r\n--example--\r\n')


def plan(*peers):
    return {task: dict(enabled=True, parallel=list(peers), backup=[], limits=dict.fromkeys(peers, 1))
            for task in TASKS}


class IsolatedState(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for ctx in (patch.object(studio, "ROOT", Path(tmp.name)),
                    patch.multiple(ai, CHECKS={}, HEALTH={}, ACTIVE=Counter(), DONE=Counter(),
                                   FAILED=Counter(), MINUTES={}, SECONDS={}, buffered_bytes=0)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.core = SimpleNamespace(LOCK=threading.RLock(), targets=lambda: [SLUG])
        self.book = {
            "peers": {p: dict(name=p, address=f"127.0.0.1:{port}", secret=secrets.token_hex(24))
                      for port, p in enumerate("abcd", 5001)},
            "plans": {SLUG: dict(order=["a", "b"], enabled=True)},
        }
        studio.write("computers", self.book)
        self.rules = plan("a", "b")
        ai.save_plan(SLUG, self.rules)
        for key in self.book["peers"]:
            self.ready(key)

    def ready(self, key, *, age=0, **changes):
        peer = self.book["peers"][key]
        info = dict(ready=True, active=0, limit=2, tasks=list(TASKS), state="ready")
        info.update(changes)
        ai.HEALTH[key] = ((peer["address"], peer["secret"]), time.monotonic() - age, info)

    def action(self, operation, **kwargs):
        return ai.action(self.core, dict(action=operation, slug=SLUG, **kwargs))


class Connection(IsolatedState):
    def setUp(self):
        super().setUp()
        self.original = ["http://first:3003", "http://second:3003/"]
        self.initial = dict(machineLearning=dict(urls=self.original, enabled=True, clip=dict(enabled=True)),
                            ffmpeg=dict(crf=21), job=dict(smartSearch=dict(concurrency=3)))
        self.live = deepcopy(self.initial)
        self.writes = []
        studio.write("queue-connections", {SLUG: {"key": "fixture", "port": 2283}})
        self.api = patch.object(queue_limit, "request", side_effect=self.request)
        self.calls = self.api.start()
        self.addCleanup(self.api.stop)
        node = patch.object(ai, "endpoint", return_value=URL)
        node.start()
        self.addCleanup(node.stop)

    def request(self, slug, connection, method="GET", body=None):
        self.assertEqual(slug, SLUG)
        if method == "PUT":
            self.assertEqual(ai.configured(slug)["original"], self.original)
            self.writes.append(deepcopy(body))
            self.live = deepcopy(body)
        return deepcopy(self.live)

    def test_explicit_connection_preserves_settings_and_restores_exact_urls(self):
        self.assertEqual(self.action("ai-connect"), {"message": "aiConnected"})
        expected = deepcopy(self.initial)
        expected["machineLearning"]["urls"].insert(0, URL)
        self.assertEqual(self.live, expected)
        self.assertTrue(ai.snapshot(self.core, SLUG)["installed"])
        self.action("ai-connect")
        self.assertEqual(len(self.writes), 1)
        self.live["ffmpeg"]["crf"] = 25
        self.assertEqual(self.action("ai-restore"), {"message": "aiRestored"})
        self.initial["ffmpeg"]["crf"] = 25
        self.assertEqual(self.live, self.initial)
        self.assertIsNone(ai.configured(SLUG))
        self.action("ai-restore")
        self.assertEqual(len(self.writes), 2)
        self.assertEqual(ai.current_plan(SLUG, self.book), self.rules)

    def test_manually_changed_urls_are_not_overwritten_by_connect_or_restore(self):
        self.action("ai-connect")
        self.live["machineLearning"]["urls"] = ["http://new:3003"]
        for op in ("ai-restore", "ai-connect"):
            with self.assertRaisesRegex(ValueError, "aiConflict"):
                self.action(op)
            self.assertEqual(ai.configured(SLUG)["original"], self.original)
        self.assertFalse(ai.snapshot(self.core, SLUG)["installed"])
        self.assertEqual(len(self.writes), 1)

    def test_unknown_existing_expander_url_is_not_adopted_as_original(self):
        self.live["machineLearning"]["urls"].append(URL + "/")
        with self.assertRaisesRegex(ValueError, "aiConflict"):
            self.action("ai-connect")
        self.assertFalse(self.writes)
        self.assertIsNone(ai.configured(SLUG))

    def test_lost_reply_after_write_remains_recoverable(self):
        def interrupted(*args):
            result = self.request(*args)
            if self.writes:
                raise TimeoutError
            return result
        self.calls.side_effect = interrupted
        with self.assertRaisesRegex(ValueError, "aiFailed"):
            self.action("ai-connect")
        self.assertIsNone(ai.snapshot(self.core, SLUG)["installed"])
        self.assertEqual(ai.configured(SLUG)["original"], self.original)
        self.calls.side_effect = self.request
        self.action("ai-restore")
        self.assertEqual(self.live, self.initial)

    def test_readonly_and_missing_key_block_admin_writes_but_allow_plan_edits(self):
        queue_limit.allow(SLUG, False)
        for error in ("aiReadOnly", "aiUnlinked"):
            for op in ("ai-connect", "ai-restore"):
                with self.assertRaisesRegex(ValueError, error):
                    self.action(op)
            self.assertEqual(self.action("ai-plan", tasks=plan("a")), {"message": "aiSaved"})
            studio.write("queue-connections", {})
            queue_limit.allow(SLUG, True)
        self.calls.assert_not_called()

    def test_connect_requires_enabled_reachable_compatible_worker(self):
        self.ready("a", tasks=["face"])
        self.ready("b", ready=False)
        self.rules["face"]["enabled"] = False
        ai.save_plan(SLUG, self.rules)
        with self.assertRaisesRegex(ValueError, "aiNoWorker"):
            self.action("ai-connect")
        self.calls.assert_not_called()

    def test_bad_plans_are_rejected_without_changing_previous_rules(self):
        bad_rules = (dict(limits={"a": n, "b": 1}) for n in (False, 0, 9, 1.5, "1"))
        for changes in (*bad_rules, dict(parallel="a"), dict(enabled=1), dict(extra=1),
                        dict(backup=["b"]), dict(backup=["@local"]), dict(limits={"a": 1}),
                        dict(parallel=["a", "a"]), dict(parallel=["unknown"]), dict(limits=[])):
            bad = deepcopy(self.rules)
            bad["ocr"].update(changes)
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "aiInvalid"):
                self.action("ai-plan", tasks=bad)
        for bad in (None, {}, {"clip": {}}, dict(self.rules, other={})):
            with self.assertRaisesRegex(ValueError, "aiInvalid"):
                self.action("ai-plan", tasks=bad)
        self.assertEqual(ai.current_plan(SLUG, self.book), self.rules)
        self.calls.assert_not_called()

    def test_another_editor_cannot_overwrite_a_newer_plan(self):
        edited = deepcopy(self.rules)
        edited["clip"]["limits"]["a"] = 3
        self.action("ai-plan",tasks=edited,previous=self.rules)
        with self.assertRaisesRegex(ValueError, "aiConflict"):
            self.action("ai-plan",tasks=self.rules,previous=self.rules)
        self.assertEqual(ai.current_plan(SLUG,self.book), edited)

    def test_disconnect_and_remove_require_restoration_first(self):
        webui.handle(self.core, dict(action="ai-connect", slug=SLUG))
        with patch.object(queue_limit, "disconnect") as disconnect:
            for operation in ("remove", "disconnectQueue"):
                with self.assertRaisesRegex(ValueError, "aiConflict"):
                    webui.handle(self.core, dict(action=operation, slug=SLUG, restored="yes"))
            disconnect.assert_not_called()
        self.assertIn(SLUG, studio.read("queue-connections", {}))
        self.assertEqual(webui.handle(self.core, dict(action="ai-restore", slug=SLUG)), {"message": "aiRestored"})
        self.assertEqual(self.live, self.initial)

    def test_first_plan_excludes_explicitly_disabled_video_peers(self):
        studio.write("ai-plans", {})
        self.book["plans"][SLUG]["disabled"] = ["b"]
        self.assertEqual(ai.current_plan(SLUG, self.book), plan("a"))

    def test_server_change_between_reads_prevents_unconditional_write(self):
        def changed_before_write(*args):
            if self.calls.call_count == 2:
                self.live["machineLearning"]["urls"] = ["http://new:3003"]
            return self.request(*args)
        self.calls.side_effect = changed_before_write
        with self.assertRaisesRegex(ValueError, "aiConflict"):
            self.action("ai-connect")
        self.assertFalse(self.writes)
        self.assertEqual(self.live["machineLearning"]["urls"], ["http://new:3003"])

    def test_stored_plan_does_not_opt_in_new_peers_or_keep_removed_peers(self):
        self.book["plans"][SLUG]["order"] = ["b", "c"]
        del self.book["peers"]["a"]
        self.assertEqual(ai.current_plan(SLUG, self.book), plan("b"))


class Routing(IsolatedState):
    def test_concurrent_per_task_and_shared_device_limits_release_after_work(self):
        self.rules["clip"]["backup"] = ["c", "d"]
        self.rules["clip"]["limits"].update(c=1, d=1)
        ai.save_plan(SLUG, self.rules)
        release = threading.Event()
        entered = threading.Event()

        def predict(peer, *_):
            entered.set()
            if not release.wait(5):
                raise AssertionError("request was not released")
            return 200, peer["name"].encode()

        with patch.object(wire, "predict", side_effect=predict), ThreadPoolExecutor(max_workers=5) as pool:
            jobs = []
            try:
                for task in ("clip", "face", "clip", "clip"):
                    entered.clear()
                    jobs.append(pool.submit(ai.route, SLUG, task, MIME, b"test"))
                    self.assertTrue(entered.wait(2))
                view = ai.snapshot(self.core, SLUG)
                self.assertEqual(view["peers"]["a"]["byTask"], {"clip": 1, "face": 1, "ocr": 0})
                self.assertEqual(view["tasks"]["clip"]["active"], 3)
                # The second backup must not join an already active backup.
                self.assertIsNone(ai.route(SLUG, "clip", MIME, b"test"))
                self.assertEqual(ai.reserve(SLUG, "ocr", self.rules["ocr"], self.book, set()), "b")
                del ai.ACTIVE[SLUG, "ocr", "b"]
            finally:
                release.set()
            self.assertEqual([job.result() for job in jobs], [b"a", b"a", b"b", b"c"])
        self.assertFalse(ai.ACTIVE)
        self.assertEqual(ai.DONE[SLUG, "clip"], 3)
        self.assertEqual(ai.DONE[SLUG, "peer", "a"], 2)

    def test_failed_or_busy_peer_retries_next_and_frees_its_reservation(self):
        for failure in (TimeoutError(), ValueError(), EOFError(), (429, None), (503, None)):
            self.ready("a")
            with self.subTest(failure=failure), patch.object(wire, "predict", side_effect=[failure, (200, b"ok")]) as calls:
                self.assertEqual(ai.route(SLUG, "ocr", MIME, b"body"), b"ok")
                self.assertEqual([c.args[0]["name"] for c in calls.call_args_list], ["a", "b"])
                self.assertFalse(ai.ACTIVE)
                if failure == (429, None):
                    self.assertTrue(ai.can_run("a", "ocr", self.book))
        self.assertEqual(ai.FAILED[SLUG, "ocr"], 4)
        self.assertEqual(ai.DONE[SLUG, "ocr"], 5)

    def test_short_busy_period_does_not_demote_the_entire_ml_url(self):
        self.ready("a", active=1, limit=1, external=0)
        self.ready("b", age=90)
        ai.ACTIVE[SLUG,"face","a"] = 1
        sleeping = threading.Event()
        original_wait = ai.CAPACITY.wait

        def wait(timeout):
            sleeping.set()
            return original_wait(timeout)

        with patch.object(ai.CAPACITY,"wait",side_effect=wait), patch.object(
                wire,"predict",return_value=(200,b"ok")), ThreadPoolExecutor(1) as pool:
            job = pool.submit(ai.route, SLUG, "clip", MIME, b"photo", wait=2)
            self.assertTrue(sleeping.wait(1))
            with ai.CAPACITY:
                del ai.ACTIVE[SLUG,"face","a"]
                ai.CAPACITY.notify_all()
            self.assertEqual(job.result(timeout=1), b"ok")
        self.assertFalse(ai.ACTIVE)

    def test_disabled_stale_full_or_unpaired_devices_fall_back_without_sending(self):
        self.rules["face"]["enabled"] = False
        ai.save_plan(SLUG, self.rules)
        with patch.object(wire, "predict") as send:
            self.assertIsNone(ai.route(SLUG, "face", MIME, b"test"))
            self.ready("a", age=90)
            self.ready("b", active=2)
            self.assertIsNone(ai.route(SLUG, "clip", MIME, b"test"))
            self.ready("a", tasks=["ocr"])
            self.ready("b")
            self.book["peers"]["b"]["secret"] = secrets.token_hex(24)
            studio.write("computers", self.book)
            self.assertIsNone(ai.route(SLUG, "clip", MIME, b"test"))
            send.assert_not_called()

    def test_device_capacity_follows_only_enabled_assignments_and_client_permissions(self):
        self.ready("a", limit=8)
        def limits():
            peer = ai.snapshot(self.core,SLUG)["peers"]["a"]
            return (peer["configuredLimit"],peer["taskLimit"],peer["effectiveLimit"])
        self.assertEqual(limits(), (3,3,3))
        self.rules["face"]["limits"]["a"] = 3
        self.rules["face"]["parallel"].remove("a")
        self.rules["face"]["backup"].append("a")
        ai.save_plan(SLUG,self.rules)
        self.assertEqual(limits(), (5,5,5))
        self.ready("a", limit=2)
        self.assertEqual(limits(), (5,5,2))
        self.ready("a", limit=8,tasks=["clip","ocr"])
        self.assertEqual(limits(), (5,2,2))
        self.rules["ocr"]["enabled"] = False
        self.rules["face"]["backup"].remove("a")
        ai.save_plan(SLUG,self.rules)
        self.assertEqual(limits(), (1,1,1))
        self.ready("a", ready=False)
        self.assertEqual(limits(), (1,1,0))
        ai.HEALTH.clear()
        self.assertEqual(limits(), (1,0,0))

    def test_three_distinct_tasks_share_one_device_and_can_drain_after_lowering(self):
        self.ready("a", limit=8)
        for task in TASKS:
            self.assertEqual(ai.reserve(SLUG,task,self.rules[task],self.book,set()), "a")
        peer = ai.snapshot(self.core,SLUG)["peers"]["a"]
        self.assertEqual((peer["active"],peer["effectiveLimit"],peer["state"]), (3,3,"busy"))
        self.rules["face"]["enabled"] = False
        ai.save_plan(SLUG,self.rules)
        del ai.ACTIVE[SLUG,"clip","a"]
        self.assertEqual(ai.reserve(SLUG,"clip",self.rules["clip"],self.book,set()), "b")
        del ai.ACTIVE[SLUG,"face","a"]
        self.assertEqual(ai.reserve(SLUG,"clip",self.rules["clip"],self.book,set()), "a")

    def test_snapshot_uses_a_rolling_minute_without_leaking_keys_or_other_installations(self):
        with patch.object(ai, "time") as clock:
            for now in (1, 600, 601, 659, 660):
                clock.monotonic.return_value = now
                ai.track(SLUG, "face", "a")
            ai.track("other", "face", "a")
            view = ai.snapshot(self.core, SLUG)
        face = view["tasks"]["face"]
        self.assertEqual(face["series"], [0] * 8 + [3, 1])
        self.assertEqual(face["perMinute"], 3)
        self.assertEqual(face["completed"], 5)
        self.assertEqual(view["peers"]["a"]["completed"], 5)
        self.assertNotIn(self.book["peers"]["a"]["secret"], json.dumps(view))


@contextmanager
def worker(reply, *, wrong_key=False, corrupt=False):
    """One independent IXA1 peer. Report the decrypted frame to the test."""
    secret = secrets.token_hex(24)

    def serve():
        client, _ = listener.accept()
        with client, client.makefile("rb") as reader:
            client.settimeout(4)
            if reader.read(4) != b"IXA1":
                raise AssertionError("incorrect protocol marker")
            challenge = secrets.token_bytes(32)
            client.sendall(b"IXA1" + challenge)
            cipher = AESGCM(hmac.digest(secret.encode(), b"expander/ai/v1" + challenge, "sha256"))
            size, = struct.unpack("!I", reader.read(4))
            payload = reader.read(size)
            try:
                request = cipher.decrypt(bytes(12), payload, b"IXA1")
            except InvalidTag:
                if wrong_key:
                    return None
                raise
            response = cipher.encrypt(bytes(11) + b"\x01", struct.pack("!H", 200) + reply, b"IXA1")
            if corrupt:
                response = response[:-1] + bytes([response[-1] ^ 1])
            client.sendall(struct.pack("!I", len(response)) + response)
            return request

    with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
        listener.bind(("127.0.0.1", 0))
        listener.settimeout(4)
        listener.listen(1)
        peer = dict(address="127.0.0.1:%s" % listener.getsockname()[1],
                    secret=secrets.token_hex(24) if wrong_key else secret)
        yield peer, pool.submit(serve)


class Protocol(unittest.TestCase):
    def test_authenticated_probe_and_incorrect_pairing_key(self):
        reply = b'{"ready":true,"active":1,"limit":2,"tasks":[1,3]}'
        with worker(reply) as (peer, received):
            ready = wire.status(peer)
            self.assertEqual(received.result(), b"\0")
            self.assertEqual(ready["state"], "ready")
            self.assertEqual(ready["tasks"], ["clip", "ocr"])
        with worker(reply, wrong_key=True) as (peer, received):
            self.assertFalse(wire.status(peer).get("ready"))
            self.assertIsNone(received.result())

    def test_modified_or_mislabeled_prediction_is_rejected(self):
        for corrupt in (True, False):
            with worker(b'{"ocr":[]}', corrupt=corrupt) as (peer, received):
                with self.assertRaises(ValueError):
                    wire.predict(peer, "face", MIME, b"test")
                self.assertEqual(received.result()[0], 2)

    def test_classifier_accepts_only_the_three_supported_requests(self):
        for name, task in (("clip", "clip"), ("facial-recognition", "face"), ("ocr", "ocr")):
            image = form(json.dumps({name: {}}).encode(), b"image")
            self.assertEqual(wire.classify('multipart/form-data; boundary="example"', image), (task, MIME))
        self.assertEqual(wire.classify(MIME, form()), ("clip", MIME))
        for bad in (b"{}", b"[]", b'{"other":{}}', b'{"clip":{},"clip":{}}',
                    b'{"clip":{},"ocr":{}}', b'{"clip":0}', b'{"ocr":{}}'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                wire.classify(MIME, form(bad))
        for mime, data in (("text/plain", form()), (MIME, form()[:-8]), (MIME, form() + b"extra")):
            with self.assertRaises(ValueError):
                wire.classify(mime, data)


class HttpBridge(IsolatedState):
    def setUp(self):
        super().setUp()
        studio.write("ai-connections", {SLUG: {"installed": [URL], "original": ["http://ml:3003"]}})
        dns = patch.object(socket, "gethostbyname_ex", return_value=("example-immich", [], ["127.0.0.1"]))
        self.dns = dns.start()
        self.addCleanup(dns.stop)
        server = ai.ThreadingHTTPServer(("127.0.0.1", 0), ai.Handler)
        server.core = self.core
        self.address = server.server_address
        thread = threading.Thread(target=server.serve_forever, kwargs=dict(poll_interval=0.01))
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        thread.start()

    def request(self, method="POST", path="/predict", data=None, **headers):
        conn = http.client.HTTPConnection(*self.address, timeout=4)
        try:
            conn.request(method, path, body=data, headers={"Content-Type": MIME, **headers})
            result = conn.getresponse()
            return result.status, result.read()
        finally:
            conn.close()

    def test_authorized_immich_http_request_reaches_encrypted_worker(self):
        self.assertEqual(self.request("GET", "/ping"), (200, b"pong"))
        answer = b'{"clip":{"textual":"sample"}}'
        with worker(answer) as (peer, received):
            self.book["peers"]["a"].update(peer)
            studio.write("computers", self.book)
            self.ready("a")
            self.assertEqual(self.request(data=form()), (200, answer))
            self.assertEqual(received.result(), struct.pack("!BH", 1, len(MIME)) + MIME.encode() + form())
        self.assertEqual(ai.DONE[SLUG, "clip"], 1)
        self.assertFalse(ai.ACTIVE)

    def test_unknown_caller_wrong_path_and_missing_configuration_are_denied(self):
        with patch.object(wire, "predict") as send:
            self.assertEqual(self.request(path="/other", data=form())[0], 403)
            self.dns.return_value = ("example-immich", [], ["127.0.0.2"])
            self.assertEqual(self.request("GET", "/ping")[0], 403)
            self.assertEqual(self.request(data=form())[0], 403)
            studio.write("ai-connections", {})
            self.dns.return_value = ("example-immich", [], ["127.0.0.1"])
            self.assertEqual(self.request(data=form())[0], 403)
            send.assert_not_called()

    def test_invalid_full_or_unavailable_requests_return_control_to_immich(self):
        with patch.object(wire, "predict") as send:
            self.assertEqual(self.request(data=b"")[0], 400)
            self.assertEqual(self.request(data=form(), **{"Content-Length": str(wire.MAX_INPUT + 1)})[0], 400)
            self.assertEqual(self.request(data=b"not an Immich form")[0], 503)
            with patch.object(ai, "PREVIEW_BUDGET", 0):
                self.assertEqual(self.request(data=form())[0], 503)
            self.assertEqual(ai.buffered_bytes, 0)
            ai.HEALTH.clear()
            self.assertEqual(self.request(data=form())[0], 503)
            send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
