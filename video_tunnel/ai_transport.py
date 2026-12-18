"""Send one authenticated prediction to an existing paired computer."""
import hmac
import json
import re
import socket
import struct
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from monitor import budgets, read_exact, send

TASKS = {"clip": "clip", "face": "facial-recognition", "ocr": "ocr"}
MAGIC = b"IXA1"
MAX_INPUT = 16 * 1024 * 1024
MAX_OUTPUT = 8 * 1024 * 1024
BOUNDARY = re.compile(r'multipart/form-data;\s*boundary=(?:"([-+_./:=?(),a-zA-Z0-9]{1,70})"|([-+_./:=?(),a-zA-Z0-9]{1,70}))', re.I)


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def classify(content_type, body):
    """Match the exact entries + image/text FormData shape produced by Immich."""
    match = BOUNDARY.fullmatch(content_type)
    if not match:
        raise ValueError("invalid boundary")
    boundary = match[1] or match[2]
    marker = b"--" + boundary.encode("ascii")
    header = marker + b'\r\nContent-Disposition: form-data; name="entries"\r\n\r\n'
    if not body.startswith(header):
        raise ValueError("missing entries")
    delimiter = b"\r\n" + marker
    end = body.find(delimiter, len(header), len(header) + 65536)
    if end < 0:
        raise ValueError("missing data")
    entries = json.loads(body[len(header):end], object_pairs_hook=unique)
    if not isinstance(entries, dict) or len(entries) != 1:
        raise ValueError("invalid entries")
    task = next((name for name, key in TASKS.items() if key in entries), None)
    if not task or not isinstance(entries[TASKS[task]], dict):
        raise ValueError("invalid task")
    start = end + len(delimiter)
    prefix = b'\r\nContent-Disposition: form-data; name="'
    is_image = body.startswith(prefix + b'image"', start)
    if not is_image and not (task == "clip" and body.startswith(prefix + b'text"', start)):
        raise ValueError("invalid payload")
    close = body.find(delimiter, start)
    if close < 0 or body[close:] not in (delimiter + b"--", delimiter + b"--\r\n"):
        raise ValueError("unexpected multipart field")
    return task, "multipart/form-data; boundary=" + boundary


def exchange(peer, request, timeout):
    if not 0 < len(request) <= MAX_INPUT:
        raise ValueError("invalid request size")
    address, port = peer["address"].rsplit(":", 1)
    connect, handshake, _ = budgets(address)
    with socket.create_connection((address, int(port)), timeout=connect) as sock:
        deadline = time.monotonic() + handshake
        send(sock, MAGIC, deadline)
        if read_exact(sock, 4, deadline) != MAGIC:
            raise ValueError("unsupported")
        challenge = read_exact(sock, 32, deadline)
        key = hmac.digest(peer["secret"].encode("ascii"), b"expander/ai/v1" + challenge, "sha256")
        cipher = AESGCM(key)
        data = cipher.encrypt(bytes(12), request, MAGIC)
        deadline = time.monotonic() + timeout
        send(sock, struct.pack("!I", len(data)), deadline)
        send(sock, data, deadline)
        size = struct.unpack("!I", read_exact(sock, 4, deadline))[0]
        if not 18 <= size <= MAX_OUTPUT + 16:
            raise ValueError("invalid reply size")
        try:
            reply = cipher.decrypt(bytes(11) + b"\x01", read_exact(sock, size, deadline), MAGIC)
        except InvalidTag:
            raise ValueError("unverified") from None
        return int.from_bytes(reply[:2], "big"), reply[2:]


def status(peer):
    start = time.monotonic()
    try:
        code, body = exchange(peer, b"\x00", 5)
        if code != 200 or len(body) > 1024:
            raise ValueError("bad status")
        info = json.loads(body)
        ready, count, limit, tasks = (info[key] for key in ("ready", "active", "limit", "tasks"))
        if (type(ready) is not bool or type(limit) is not int or not 1 <= limit <= 64
                or type(count) is not int or not 0 <= count <= 64 or not isinstance(tasks, list)
                or not all(type(v) is int and v in (1, 2, 3) for v in tasks)):
            raise ValueError("bad status")
        return {"ready": ready, "active": count, "limit": limit,
                "tasks": [k for i, k in enumerate(TASKS, 1) if i in tasks],
                "state": ("busy" if count >= limit else "ready") if ready else "paused",
                "ms": round((time.monotonic()-start)*1000)}
    except (OSError, EOFError):
        return {"state": "offline"}
    except (KeyError, ValueError, TypeError, RecursionError):
        return {"state": "unsupported"}


def predict(peer, task, content_type, body):
    data = content_type.encode("ascii")
    code = list(TASKS).index(task) + 1
    result, response = exchange(peer, struct.pack("!BH", code, len(data)) + data + body, 115)
    if result != 200:
        return result, None
    content = json.loads(response)
    if not isinstance(content, dict) or TASKS[task] not in content:
        raise ValueError("wrong prediction type")
    return 200, response
