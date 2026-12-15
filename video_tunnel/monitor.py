"""Authenticated live readings from paired desktop encoders, held only in memory."""
import concurrent.futures
import hmac
import socket
import struct
import threading
import time

MAGIC = b"IXS1"
REQUEST = b"expander/monitor/request/v1"
RESPONSE = b"expander/monitor/response/v1"
PAYLOAD = struct.Struct("!BIQQ")
INTERVAL = 3
EXPIRY = 18


def read_exact(sock, size, deadline):
    data = bytearray()
    while len(data) < size:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        sock.settimeout(remaining)
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise EOFError
        data.extend(chunk)
    return bytes(data)


def poll(peer):
    host, port = peer["address"].rsplit(":", 1)
    key = peer["secret"].encode("ascii")
    try:
        sock = socket.create_connection((host, int(port)), timeout=1.5)
    except OSError:
        return {"state": "offline"}
    with sock:
        supported = False
        try:
            deadline = time.monotonic() + 2.5
            sock.sendall(MAGIC)
            if read_exact(sock, 4, deadline) != MAGIC:
                return {"state": "unsupported"}
            supported = True
            challenge = read_exact(sock, 32, deadline)
            sock.sendall(hmac.digest(key, REQUEST + challenge, "sha256"))
            data = read_exact(sock, PAYLOAD.size, deadline)
            signature = read_exact(sock, 32, deadline)
            if not hmac.compare_digest(signature, hmac.digest(key, RESPONSE + challenge + data, "sha256")):
                return {"state": "unverified"}
            ready, jobs, pc_rx, pc_tx = PAYLOAD.unpack(data)
            if ready not in (0, 1):
                return {"state": "unverified"}
            return {"state": "connected", "ready": bool(ready), "jobs": jobs,
                    "send": pc_rx, "receive": pc_tx}
        except (OSError, EOFError):
            return {"state": "unverified" if supported else "unsupported"}


class Monitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.samples = {}

    def snapshot(self, peers):
        now = time.monotonic()
        with self.lock:
            result = {}
            for key, peer in peers.items():
                sample = self.samples.get(key)
                if sample is None or sample[0] != (peer["address"], peer["secret"]):
                    result[key] = {"state": "checking"}
                elif now - sample[1] > EXPIRY:
                    result[key] = {"state": "stale"}
                else:
                    result[key] = dict(sample[2])
            return result

    def run(self, registry):
        pending = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            while True:
                peers = registry()["peers"]
                now = time.monotonic()
                with self.lock:
                    for key in list(self.samples.keys() - peers.keys()):
                        del self.samples[key]
                    for key, (identity, task) in list(pending.items()):
                        if task.done():
                            try:
                                data = task.result()
                            except (OSError, ValueError, KeyError):
                                data = {"state": "unverified"}
                            if key in peers and (peers[key]["address"], peers[key]["secret"]) == identity:
                                self.samples[key] = (identity, now, data)
                            del pending[key]
                    for key, peer in peers.items():
                        identity = (peer["address"], peer["secret"])
                        previous = self.samples.get(key)
                        if key not in pending and (not previous or previous[0] != identity or now - previous[1] >= INTERVAL):
                            pending[key] = (identity, pool.submit(poll, peer))
                time.sleep(0.5)


live = Monitor()
