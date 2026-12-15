import hmac
import socket
import threading
import time
import unittest
from unittest.mock import patch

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
        self.assertEqual(live.snapshot({"a":peer})["a"], {"state":"stale"})
        self.assertEqual(live.snapshot({"a":dict(peer,secret="new")})["a"], {"state":"checking"})
        with patch.object(socket,"create_connection",side_effect=TimeoutError):
            self.assertEqual(monitor.poll(peer), {"state":"offline"})
