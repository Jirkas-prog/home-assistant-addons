"""SCRAM-SHA-256-PLUS for the TLS phone API (RFC 5802, 7677 and 5929)."""
import base64
from collections import deque
import hashlib
import hmac
import re
import secrets
from threading import Lock
import time

from identity import ITERATIONS, SESSION, decode64, display_name

GS2 = "p=tls-server-end-point,,"
FIRST = re.compile(r"n=((?:[^,=]|=2C|=3D)+),r=([\x21-\x2b\x2d-\x7e]{16,128})")
CHALLENGE_SECONDS = 90
MAX_PENDING = 256
WINDOW = 60
MAX_STARTS = 240
MAX_PER_PEER = 24
MAX_PER_NAME = 8


def encoded(data):
    return base64.b64encode(data).decode("ascii")


def validate(data, fields, peer):
    if (not isinstance(peer, str) or not 1 <= len(peer) <= 128
            or not isinstance(data, dict) or set(data) != fields
            or any(not isinstance(s, str) or not 1 <= len(s) <= 1024 for s in data.values())):
        raise ValueError("Invalid login request")


class Login:
    def __init__(self, accounts, binding):
        if not isinstance(binding, bytes) or len(binding) not in (32, 48, 64):
            raise ValueError("Missing TLS channel binding")
        self.accounts = accounts
        self.channel = encoded(GS2.encode("ascii") + binding)
        self._lock = Lock()
        self._pending = {}
        self._starts, self._finishes = deque(), deque()

    def _limit(self, peer, lookup=None):
        """Under the lock, cap both the request rate and the space used for throttling."""
        now = time.monotonic()
        while self._pending and next(iter(self._pending.values()))[0] <= now:
            del self._pending[next(iter(self._pending))]
        starting = lookup is not None
        queue = self._starts if starting else self._finishes
        while queue and queue[0][0] <= now - WINDOW:
            queue.popleft()
        scale = 1 if starting else 2
        if (len(queue) >= scale * MAX_STARTS
                or sum(p == peer for _, p, _ in queue) >= scale * MAX_PER_PEER
                or starting and sum(n == lookup for _, _, n in queue) >= MAX_PER_NAME
                or starting and len(self._pending) >= MAX_PENDING):
            raise BlockingIOError("Try again later")
        queue.append((now, peer, lookup))

    def start(self, data, peer):
        validate(data, {"clientFirst"}, peer)
        first = data["clientFirst"]
        if not first.startswith(GS2):
            raise ValueError("Channel binding required")
        bare = first[len(GS2):]
        match = FIRST.fullmatch(bare)
        if not match:
            raise ValueError("Invalid client first message")
        # Decode =3D last so that a literal '=2C' in a username stays literal.
        lookup = display_name(match[1].replace("=2C", ",").replace("=3D", "=")).casefold()
        with self._lock:
            self._limit(peer, lookup)
        uid, revision, salt, _, _ = self.accounts.credentials(lookup)
        nonce = match[2] + secrets.token_urlsafe(24)
        server = f"r={nonce},s={encoded(salt)},i={ITERATIONS}"
        challenge = secrets.token_urlsafe(32)
        with self._lock:
            if len(self._pending) >= MAX_PENDING:
                raise BlockingIOError("Try again later")
            # No password verifier is retained in the challenge cache.
            self._pending[challenge] = (time.monotonic() + CHALLENGE_SECONDS, peer, lookup,
                                        uid, revision, bare, server, nonce)
        return {"challenge": challenge, "serverFirst": server}

    def finish(self, data, peer):
        validate(data, {"challenge", "clientFinal"}, peer)
        if not SESSION.fullmatch(data["challenge"]):
            raise ValueError("Invalid challenge")
        with self._lock:
            self._limit(peer)
            # Consume before checking the proof so parallel requests cannot both succeed.
            pending = self._pending.pop(data["challenge"], None)
        if not pending or pending[1] != peer or pending[0] <= time.monotonic():
            raise PermissionError("Login failed")
        _, _, lookup, uid, revision, bare, server, nonce = pending
        final, separator, proof = data["clientFinal"].rpartition(",p=")
        if not separator or not final.isascii():
            raise ValueError("Invalid client final message")
        raw = decode64(proof, 32)
        auth = f"{bare},{server},{final}".encode("utf-8")
        current, generation, _, stored_key, server_key = self.accounts.credentials(lookup)
        signature = hmac.digest(stored_key, auth, "sha256")
        client_key = bytes(a ^ b for a, b in zip(raw, signature))
        valid = hmac.compare_digest(hashlib.sha256(client_key).digest(), stored_key)
        bound = hmac.compare_digest(final, f"c={self.channel},r={nonce}")
        server_signature = hmac.digest(server_key, auth, "sha256")
        if not valid or not bound or not uid or uid != current or revision != generation:
            raise PermissionError("Login failed")
        result = self.accounts.issue(uid, revision)
        result["serverFinal"] = "v=" + encoded(server_signature)
        return result
