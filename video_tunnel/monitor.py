"""Authenticated live readings from paired desktop encoders, held only in memory."""
import concurrent.futures
import hmac
import json
import secrets
import socket
import struct
import sqlite3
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


def poll(peer, activity=None):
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
            admission = {}
            if activity is not None:
                # The desktop has proved its identity before it receives any video names.
                view = dict(activity)
                if "history" in view:
                    view["history"] = list(view["history"])
                while True:
                    body = json.dumps(view, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()
                    if len(body) <= 32768 or not view.get("history"): break
                    view["history"].pop()
                if len(body) <= 32768:
                    verifier = secrets.token_bytes(32)
                    try:
                        sock.sendall(verifier)
                        confirmation = read_exact(sock, 32, deadline)
                        expected = hmac.digest(key, b"expander/activity/accept" + challenge + verifier, "sha256")
                        if not hmac.compare_digest(confirmation, expected):
                            return {"state": "unverified"}
                        proof = hmac.digest(key, b"expander/activity/v1" + challenge + verifier + body, "sha256")
                        sock.sendall(struct.pack("!I",len(body)) + body + proof)
                        if view.get("protocol")==2:
                            reply = read_exact(sock, 2, deadline)
                            tag = read_exact(sock, 32, deadline)
                            expected = hmac.digest(key,b"expander/admission/v1"+challenge+verifier+reply,"sha256")
                            if hmac.compare_digest(expected,tag) and reply[0]<=7:
                                admission={"localDrain":bool(reply[0]&1),"remoteDrain":bool(reply[0]&2),"streams":reply[1]}
                                if view.get("skipProtocol")==1 and reply[0]&4:
                                    job = read_exact(sock,16,deadline)
                                    tag = read_exact(sock,32,deadline)
                                    proof = hmac.digest(key,b"expander/skip/v1"+challenge+verifier+job,"sha256")
                                    offered = {v["id"] for v in view["videos"] if v.get("canSkip")}
                                    if hmac.compare_digest(proof,tag) and job.hex() in offered:
                                        admission["skipJob"]=job.hex()
                    except (EOFError, OSError):
                        pass  # Desktop 0.2 closes after its normal status response.
            return {"state": "connected", "ready": bool(ready), "jobs": jobs,
                    "send": pc_rx, "receive": pc_tx, **admission}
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

    def run(self, registry, readings, peer_skip):
        pending = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            while True:
                book = registry()
                peers = book["peers"]
                now = time.monotonic()
                with self.lock:
                    for key in list(self.samples.keys() - peers.keys()):
                        del self.samples[key]
                    for key, (identity, task, progress) in list(pending.items()):
                        if task.done():
                            try:
                                data = task.result()
                            except (OSError, ValueError, KeyError):
                                data = {"state": "unverified"}
                            if key in peers and (peers[key]["address"], peers[key]["secret"]) == identity:
                                job=data.pop("skipJob",None)
                                if job:
                                    try:
                                        peer_skip(book,key,job)
                                    except (OSError,ValueError,sqlite3.Error):
                                        pass  # The paired client repeats a live request on the next poll.
                                self.samples[key] = (identity, now, dict(data, activity=progress))
                            del pending[key]
                    activity = None
                    for key, peer in peers.items():
                        identity = (peer["address"], peer["secret"])
                        previous = self.samples.get(key)
                        if key not in pending and (not previous or previous[0] != identity or now - previous[1] >= INTERVAL):
                            if activity is None:
                                activity = readings(book)
                            progress = dict(activity.get(key) or {"videos":[],"averages":[],"coverage":0},protocol=2,skipProtocol=1,drain=bool(peer.get("drain")))
                            progress["maxJobs"] = peer.get("limit", 1)
                            pending[key] = (identity, pool.submit(poll, peer, progress), progress)
                time.sleep(0.5)


live = Monitor()
