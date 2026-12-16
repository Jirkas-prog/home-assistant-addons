"""Authenticated live readings from paired desktop encoders, held only in memory."""
import concurrent.futures
import hmac
import ipaddress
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
TAILNET = ipaddress.ip_network("100.64.0.0/10")


def is_tailnet(host):
    try:
        return ipaddress.ip_address(host) in TAILNET
    except ValueError:
        return False


def budgets(host):
    """TCP connect, signed status, optional activity. The router only needs the first two."""
    return (3.25, 6.0, 6.0) if is_tailnet(host) else (1.5, 2.5, 2.5)


def send(sock, data, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    sock.settimeout(remaining)
    sock.sendall(data)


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
    connect_timeout, auth_timeout, activity_timeout = budgets(host)
    try:
        sock = socket.create_connection((host, int(port)), timeout=connect_timeout)
    except OSError:
        return {"state": "offline"}
    with sock:
        try:
            started = time.monotonic()
            deadline = started + auth_timeout
            send(sock, MAGIC, deadline)
            if read_exact(sock, 4, deadline) != MAGIC:
                return {"state": "unsupported"}
            challenge = read_exact(sock, 32, deadline)
            rtt_ms = round((time.monotonic() - started) * 1000)
            send(sock, hmac.digest(key, REQUEST + challenge, "sha256"), deadline)
            try:
                data = read_exact(sock, PAYLOAD.size, deadline)
                signature = read_exact(sock, 32, deadline)
            except EOFError:
                # Clients reject an incorrect proof by closing cleanly before
                # sending signed status. A transport timeout remains offline.
                return {"state": "unverified"}
            if not hmac.compare_digest(signature, hmac.digest(key, RESPONSE + challenge + data, "sha256")):
                return {"state": "unverified"}
            ready, jobs, pc_rx, pc_tx = PAYLOAD.unpack(data)
            if ready not in (0, 1):
                return {"state": "unverified"}
            verified = time.monotonic()
            admission = {}
            if activity is not None:
                # The previous signed status remains meaningful for older clients that
                # close without accepting activity. Never infer successful sync from it.
                admission.update(_verifiedAt=verified, rttMs=rtt_ms, activitySynced=False)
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
                        deadline = time.monotonic() + activity_timeout
                        send(sock, verifier, deadline)
                        confirmation = read_exact(sock, 32, deadline)
                        expected = hmac.digest(key, b"expander/activity/accept" + challenge + verifier, "sha256")
                        if not hmac.compare_digest(confirmation, expected):
                            return {"state": "unverified"}
                        proof = hmac.digest(key, b"expander/activity/v1" + challenge + verifier + body, "sha256")
                        send(sock, struct.pack("!I",len(body)) + body + proof, deadline)
                        if view.get("protocol")==2:
                            reply = read_exact(sock, 2, deadline)
                            tag = read_exact(sock, 32, deadline)
                            expected = hmac.digest(key,b"expander/admission/v1"+challenge+verifier+reply,"sha256")
                            if not hmac.compare_digest(expected,tag) or reply[0] > 7:
                                return {"state": "unverified"}
                            admission.update(localDrain=bool(reply[0]&1), remoteDrain=bool(reply[0]&2),
                                             streams=reply[1], activitySynced=True)
                            if reply[0]&3 or reply[1] >= view.get("maxJobs", 8):
                                ready = 0
                            if view.get("skipProtocol")==1 and reply[0]&4:
                                job = read_exact(sock,16,deadline)
                                tag = read_exact(sock,32,deadline)
                                proof = hmac.digest(key,b"expander/skip/v1"+challenge+verifier+job,"sha256")
                                if not hmac.compare_digest(proof,tag):
                                    return {"state": "unverified"}
                                offered = {v["id"] for v in view["videos"] if v.get("canSkip")}
                                if job.hex() in offered:
                                    admission["skipJob"]=job.hex()
                    except (EOFError, OSError):
                        pass  # Desktop 0.2 closes after its normal status response.
            return {"state": "connected", "ready": bool(ready), "jobs": jobs,
                    "send": pc_rx, "receive": pc_tx, **admission}
        except (OSError, EOFError):
            # A timeout/reset is not evidence that a signature was invalid. Fail
            # closed for the router instead of triggering its legacy fallback.
            return {"state": "offline"}


def progress_for(readings, key, peer):
    """Absence means no reading. Only an explicit video list can clear the desktop."""
    view = readings.get(key)
    if not isinstance(view, dict) or not isinstance(view.get("videos"), list):
        return None
    return dict(view, protocol=2, skipProtocol=1, drain=bool(peer.get("drain")),
                maxJobs=peer.get("limit", 1))


class Monitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.samples = {}

    def remember(self, key, identity, now, data, progress, activity_at=None):
        """Store diagnostics only for this address and key. Caller holds the lock."""
        old = self.samples.get(key)
        previous = old[2] if old and old[0] == identity else {}
        data = dict(data)
        if data["state"] == "connected":
            data.setdefault("_verifiedAt", now)
            if progress is not None:
                data.update(activity=progress, _activityAt=now if activity_at is None else activity_at)
            else:
                data.update(activityStale=True, activitySynced=False)
                # This display-only fallback must never be signed and sent to the
                # worker: replay would indefinitely refresh its activity timer.
                if "activity" in previous and now - previous["_activityAt"] < EXPIRY:
                    prior = previous["activity"]
                    videos = [dict(video, eta=None, canSkip=False) for video in prior["videos"]]
                    data.update(activity=dict(prior, videos=videos), _activityAt=previous["_activityAt"])
        elif data["state"] == "offline" and "_verifiedAt" in previous:
            data.update(_verifiedAt=previous["_verifiedAt"], _failures=previous.get("_failures", 0) + 1)
        self.samples[key] = (identity, now, data)

    def snapshot(self, peers):
        now = time.monotonic()
        with self.lock:
            result = {}
            for key, peer in peers.items():
                sample = self.samples.get(key)
                value = dict(state="checking", healthy=False, verifiedAgeSec=None, rttMs=None,
                             retrying=False, activitySynced=False, activityStale=False)
                result[key] = value
                if sample is None or sample[0] != (peer["address"], peer["secret"]):
                    continue
                _, sampled, data = sample
                verified = data.get("_verifiedAt", sampled if data["state"] == "connected" else None)
                # The last status can be one activity exchange + polling interval +
                # one complete slow VPN poll old before the next sample arrives.
                expiry = 28 if is_tailnet(peer["address"].rsplit(":", 1)[0]) else EXPIRY
                if verified is not None:
                    value["verifiedAgeSec"] = max(0, int(now - verified))
                if now - sampled > expiry or (data["state"] == "connected" and now - verified > expiry):
                    value["state"] = "stale"
                elif data["state"] == "offline" and data.get("_failures") == 1 and now - verified <= expiry:
                    value.update(state="stale", retrying=True)
                else:
                    value.update((k, v) for k, v in data.items() if not k.startswith("_"))
                    value["healthy"] = data["state"] == "connected"
                    if value["activityStale"] and "activity" in value and now - data["_activityAt"] >= EXPIRY:
                        del value["activity"]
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
                    for key, (identity, task, progress, activity_at) in list(pending.items()):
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
                                self.remember(key, identity, now, data, progress, activity_at)
                            del pending[key]
                    activity = None
                    for key, peer in peers.items():
                        identity = (peer["address"], peer["secret"])
                        previous = self.samples.get(key)
                        if key not in pending and (not previous or previous[0] != identity or now - previous[1] >= INTERVAL):
                            if activity is None:
                                try:
                                    activity = readings(book) or {}
                                except (OSError, sqlite3.Error):
                                    activity = {}
                            progress = progress_for(activity, key, peer)
                            pending[key] = (identity, pool.submit(poll, peer, progress), progress, now)
                time.sleep(0.5)


live = Monitor()
