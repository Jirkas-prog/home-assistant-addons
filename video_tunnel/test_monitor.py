import hmac
import json
import socket
import sqlite3
import struct
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

import monitor


class LiveReadings(unittest.TestCase):
    def exchange(self, ready, signature_ok=True):
        client, server = socket.socketpair()
        self.addCleanup(server.close)
        key = b"test credential"
        def reply():
            with server:
                deadline = time.monotonic() + 2
                self.assertEqual(monitor.read_exact(server, 4, deadline), monitor.MAGIC)
                nonce = bytes(range(32))
                server.sendall(monitor.MAGIC + nonce)
                self.assertEqual(monitor.read_exact(server, 32, deadline),
                                 hmac.digest(key, monitor.REQUEST + nonce, "sha256"))
                payload = monitor.PAYLOAD.pack(ready, 2 if ready else 0, 262144, 4096)
                signature = hmac.digest(key, monitor.RESPONSE + nonce + payload, "sha256")
                server.sendall(payload + (signature if signature_ok else bytes(32)))
        thread = threading.Thread(target=reply)
        thread.start()
        with patch.object(socket, "create_connection", return_value=client):
            result = monitor.poll({"address":"localhost:5050", "secret":key.decode()})
        thread.join()
        return result

    def test_direction_and_two_jobs(self):
        self.assertEqual(self.exchange(1), {"state":"connected","ready":True,"jobs":2,"send":262144,"receive":4096})

    def test_paused_but_connected(self):
        self.assertFalse(self.exchange(0)["ready"])

    def test_wrong_signature_exposes_no_numbers(self):
        self.assertEqual(self.exchange(1, False), {"state":"unverified"})

    def test_stale_and_replaced_peer_clear_measurements(self):
        live = monitor.Monitor()
        peer = {"address":"localhost:5050","secret":"test"}
        live.samples["a"] = (("localhost:5050","test"),time.monotonic()-60,{"state":"connected","jobs":4})
        stale = live.snapshot({"a":peer})["a"]
        self.assertEqual(stale["state"], "stale")
        self.assertFalse(stale["healthy"])
        self.assertNotIn("jobs", stale)
        changed = live.snapshot({"a":dict(peer,secret="new")})["a"]
        self.assertEqual(changed["state"], "checking")
        self.assertIsNone(changed["verifiedAgeSec"])
        with patch.object(socket,"create_connection",side_effect=TimeoutError):
            self.assertEqual(monitor.poll(peer), {"state":"offline"})

    def test_retry_never_reuses_old_readiness(self):
        live = monitor.Monitor()
        peer = {"address": "100.85.0.4:5050", "secret": "credential"}
        identity = (peer["address"], peer["secret"])
        signed = dict(state="connected", ready=True, jobs=3, rttMs=1987, _verifiedAt=96.0)
        def remember(now, data):
            live.remember("a", identity, now, data, {"videos": []})
            with patch.object(time, "monotonic", return_value=now):
                return live.snapshot({"a": peer})["a"]
        first = remember(100, signed)
        self.assertTrue(first["healthy"])
        self.assertEqual(first["verifiedAgeSec"], 4)
        self.assertNotIn("_verifiedAt", first)
        stale = remember(106, {"state": "offline"})
        self.assertEqual((stale["state"], stale["retrying"], stale["verifiedAgeSec"]), ("stale", True, 10))
        self.assertFalse(stale["healthy"])
        self.assertIsNone(stale["rttMs"])
        for field in ("ready", "activity", "jobs", "_failures"):
            self.assertNotIn(field, stale)
        offline = remember(112, {"state": "offline"})
        self.assertEqual(offline["state"], "offline")
        self.assertFalse(offline["retrying"])
        self.assertTrue(remember(118, dict(signed, _verifiedAt=117))["healthy"])
        invalid = remember(124, {"state": "unverified"})
        self.assertEqual(invalid["state"], "unverified")
        self.assertFalse(invalid["retrying"])
        self.assertIsNone(invalid["verifiedAgeSec"])

    def slow_exchange(self, host, delay, activity=True, bad_admission=False, activity_delay=None):
        # A simulated clock exercises four genuine HMAC exchanges without wall-clock sleeps.
        sock = MagicMock()
        clock = [50.0]
        secret, nonce, verifier = b"key", b"n"*32, b"v"*32
        data = monitor.PAYLOAD.pack(1, 0, 123, 123)
        reply = bytes([0, 0])
        def sign(message):
            return hmac.digest(secret, message, "sha256")
        extra = delay if activity_delay is None else activity_delay
        packets = iter([(delay, monitor.MAGIC), (0, nonce), (delay, data),
                        (0, sign(monitor.RESPONSE + nonce + data)),
                        (extra, sign(b"expander/activity/accept" + nonce + verifier)),
                        (extra, reply), (0, bytes(32) if bad_admission else
                         sign(b"expander/admission/v1" + nonce + verifier + reply))])
        def recv(size):
            wait, chunk = next(packets)
            self.assertEqual(size, len(chunk))
            if wait > sock.settimeout.call_args.args[0]:
                raise TimeoutError
            clock[0] += wait
            return chunk
        sock.recv.side_effect = recv
        with patch.object(socket, "create_connection", return_value=sock) as connect, \
                patch.object(time, "monotonic", side_effect=lambda: clock[0]), \
                patch.object(monitor.secrets, "token_bytes", return_value=verifier):
            result = monitor.poll(dict(address=host + ":5050", secret=secret.decode()),
                                  {"protocol": 2, "videos": []} if activity else None)
            if sock.sendall.call_count == 4:
                packet = sock.sendall.call_args.args[0]
                size = struct.unpack("!I", packet[:4])[0]
                body = packet[4:4+size]
                self.assertEqual(json.loads(body)["videos"], [])
                self.assertEqual(packet[4+size:], sign(b"expander/activity/v1" + nonce + verifier + body))
            return result, connect.call_args.kwargs["timeout"], sock.sendall.call_count

    def test_slow_vpn_separate_signed_status_and_activity_budgets(self):
        for delay in (0.8, 1.8, 2.5):
            data, timeout, sends = self.slow_exchange("100.99.0.10", delay)
            self.assertEqual(data["state"], "connected")
            self.assertEqual(data["rttMs"], round(delay * 1000))
            self.assertTrue(data["activitySynced"])
            self.assertEqual(sends, 4)
            self.assertGreater(timeout, 2.5)
        data, _, sends = self.slow_exchange("100.99.0.10", 2.5, activity=False)
        self.assertEqual(data["state"], "connected")
        self.assertEqual(sends, 2)

    def test_timeout_is_not_bad_auth_and_lan_stays_fast(self):
        data, timeout, sends = self.slow_exchange("192.168.1.20", 1.6)
        self.assertEqual(data, {"state": "offline"})
        self.assertEqual(timeout, 1.5)
        self.assertEqual(sends, 2)
        self.assertEqual(self.slow_exchange("100.99.0.10", 3.2)[0], {"state": "offline"})
        self.assertEqual(self.slow_exchange("100.99.0.10", 1, bad_admission=True)[0], {"state": "unverified"})

    def test_activity_timeout_keeps_only_signed_status(self):
        data, _, sends = self.slow_exchange("100.99.0.10", 1, activity_delay=7)
        self.assertEqual(data["state"], "connected")
        self.assertFalse(data["activitySynced"])
        self.assertNotIn("streams", data)
        self.assertEqual(sends, 3)  # No activity names sent until the verifier is authenticated.

    def test_database_gap_only_polls_status_but_finished_jobs_send_empty_list(self):
        peer = dict(address="192.168.1.3:5050", secret="test", limit=3, drain=True)
        book = {"peers": {"pc": peer}}
        def scheduled(value):
            readings = MagicMock(return_value=value)
            if isinstance(value, Exception):
                readings.side_effect = value
            with patch.object(monitor.concurrent.futures, "ThreadPoolExecutor") as executor, \
                    patch.object(time, "sleep", side_effect=StopIteration), self.assertRaises(StopIteration):
                monitor.Monitor().run(lambda: book, readings, None)
            return executor.return_value.__enter__.return_value.submit.call_args.args[2]
        for missing in (sqlite3.OperationalError("locked"), {}, {"pc": {}}, {"other": {"videos": []}}):
            self.assertIsNone(scheduled(missing))
        done = scheduled({"pc": dict(videos=[], averages=[], coverage=5)})
        self.assertEqual(done["videos"], [])
        self.assertEqual(done["maxJobs"], 3)
        self.assertTrue(done["drain"])
        self.assertEqual(done["protocol"], 2)

    def test_missing_activity_never_refreshes_stale_display_or_crosses_peers(self):
        live = monitor.Monitor()
        peer = dict(address="192.168.1.3:5050", secret="test")
        ident = (peer["address"], peer["secret"])
        fresh = {"videos": [dict(id="running", canSkip=True, eta=55)]}
        def reading(now):
            with patch.object(time, "monotonic", return_value=now):
                return live.snapshot({"pc": peer})["pc"]
        def record(now, progress):
            live.remember("pc", ident, now, dict(state="connected", activitySynced=True), progress)
            return reading(now)
        self.assertFalse(record(100, fresh)["activityStale"])
        gap = record(104, None)
        self.assertTrue(gap["healthy"])
        self.assertTrue(gap["activityStale"])
        self.assertFalse(gap["activitySynced"])
        self.assertEqual(gap["activity"]["videos"], [dict(id="running", canSkip=False, eta=None)])
        self.assertEqual(fresh["videos"][0]["eta"], 55)
        self.assertIn("activity", record(116, None))
        self.assertNotIn("activity", reading(118))
        self.assertNotIn("activity", record(120, None))
        self.assertEqual(record(123, fresh)["activity"], fresh)
        self.assertEqual(record(127, {"videos": []})["activity"]["videos"], [])
        self.assertEqual(record(130, None)["activity"]["videos"], [])
        record(135, fresh)
        peer["secret"] = "replacement"
        ident = (peer["address"], peer["secret"])
        self.assertNotIn("activity", record(140, None))
