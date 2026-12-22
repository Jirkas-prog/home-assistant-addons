"""Manual offline checks and opt-in repair of reciprocal NTFS references."""
import errno
import json
import os
import re
import secrets
import stat
import subprocess
import threading
import time
from contextlib import contextmanager

from disks import inspect_volume, inventory

CHECKER = "/usr/local/bin/ntfs-deep-check"
WRITER = "/usr/local/bin/ntfs-repair-link"
MAX_EXAMPLES = 32
PLAN_LIFETIME = 1800
SCAN_TIMEOUT = 12 * 3600
TOOL_ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C.UTF-8"}


def _identity(row):
    return tuple(row[k] for k in ("device", "uuid", "generation", "number", "size"))


def _present(row):
    matches = [d for d in inventory() if d["device"] == row["device"]]
    return len(matches) == 1 and _identity(matches[0]) == _identity(row)


def _path(fd):
    return f"/proc/self/fd/{fd}"


def _verified(fd, row):
    info = os.fstat(fd)
    if (not stat.S_ISBLK(info.st_mode) or
            f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}" != row["number"]):
        return False
    result = subprocess.run(["blkid", "-p", "-o", "export", _path(fd)],
                            pass_fds=(fd,), env=TOOL_ENV, capture_output=True, timeout=60, text=True, errors="replace")
    props = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    return (result.returncode == 0 and props.get("TYPE") == "ntfs" and
            props.get("UUID", "").upper() == row["uuid"] and _present(row))


@contextmanager
def _exclusive(row, write):
    # Hold the block-device reservation across scan, optional repair and verification.
    fd = os.open(row["device"], (os.O_RDWR if write else os.O_RDONLY) | os.O_EXCL | os.O_NONBLOCK)
    try:
        if not _verified(fd, row):
            raise OSError(errno.ENODEV, "Device changed")
        yield fd
    finally:
        os.close(fd)


def _number(event, field, bits=64):
    value = event.get(field)
    if type(value) is not int or not 0 <= value < 1 << bits:
        raise ValueError("Invalid checker counter")
    return value


def _issue(event):
    parent = _number(event, "parent", 48)
    record = _number(event, "record", 48)
    expected = _number(event, "expected", 16)
    kind = event["kind"]
    if kind not in ("sequence", "unreadable") or not isinstance(event["path"], str):
        raise ValueError("Invalid issue")
    actual = _number(event, "actual", 16) if kind == "sequence" else None
    path = event["path"]
    shown = "".join(c if c.isprintable() else "�" for c in path)
    if len(shown) > 1024:
        shown = shown[:480] + "…" + shown[-543:]
    example = dict(path=shown, kind=kind, record=record, expected=expected, actual=actual)
    key = event.get("key")
    if (kind == "sequence" and expected and actual and expected != actual and
            parent != record and record >= 16 and (parent == 5 or parent >= 16) and
            shown == path and path.startswith("/") and not path.endswith("/?") and
            isinstance(key, str) and re.fullmatch(r"(?:[a-f0-9]{2}){68,576}", key)):
        return example, f"{parent} {record} {expected} {actual} {key}\n".encode("ascii")
    return example, None


def _scan(fd, update):
    """Treat truncated streams, excessive output and missing final passes as incomplete."""
    examples, plan = [], []
    summary = None
    entries = directories = 0
    with subprocess.Popen([CHECKER, _path(fd)], pass_fds=(fd,), env=TOOL_ENV, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        timer = threading.Timer(SCAN_TIMEOUT, process.kill)
        timer.daemon = True
        timer.start()
        try:
            while line := process.stdout.readline(65537):
                if len(line) > 65536 or not line.endswith(b"\n") or summary is not None:
                    raise ValueError("Invalid checker output")
                event = json.loads(line)
                if not isinstance(event, dict):
                    raise ValueError("Invalid checker event")
                if event["type"] == "issue" and len(examples) < MAX_EXAMPLES:
                    item, instruction = _issue(event)
                    examples.append(item)
                    if instruction:
                        plan.append(instruction)
                elif event["type"] in ("progress", "summary"):
                    current = _number(event, "entries"), _number(event, "directories")
                    if current[0] < entries or current[1] < directories:
                        raise ValueError("Inconsistent progress")
                    entries, directories = current
                    if event["type"] == "summary":
                        summary = event
                else:
                    raise ValueError("Unknown checker event")
                update(entries=entries, directories=directories, errors=len(examples), examples=examples.copy())
            code = process.wait()
        finally:
            timer.cancel()
            if process.poll() is None:
                process.kill()
    if not summary or not directories:
        raise ValueError("Missing summary")
    errors = _number(summary, "errors")
    other = _number(summary, "other_errors")
    if code != (2 if errors else 0) or errors < len(examples) or other > errors:
        raise ValueError("Inconsistent summary")
    update(errors=errors)
    if other or not errors or len(plan) != errors or len(set(plan)) != errors:
        plan = []
    return errors, tuple(plan)


def _write_link(fd, instruction):
    result = subprocess.run([WRITER, _path(fd)], input=instruction, pass_fds=(fd,), env=TOOL_ENV,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    if result.returncode:
        raise ValueError("Reference was not repaired")
    os.fsync(fd)


class DeepChecks:
    """The one-use repair plan and diagnostic paths never enter the event log."""

    def __init__(self):
        self.lock = threading.RLock()
        self.report = None
        self.plan = ()
        self.expires = 0
        self.device = None

    def snapshot(self):
        with self.lock:
            if self.report is None:
                return None
            if self.report["can_repair"] and time.monotonic() >= self.expires:
                self._invalidate()
            return self.report.copy()

    def _invalidate(self):
        self.plan = ()
        self.report["can_repair"] = False
        self.report.pop("token", None)

    def begin(self, row, action, data):
        with self.lock:
            if (self.report and self.report["running"]) or action not in ("deep", "repair_links"):
                return False
            repair = action == "repair_links"
            if repair:
                if (not self.plan or self.device != _identity(row) or time.monotonic() >= self.expires
                        or data.get("backup") is not True or data.get("confirmation") != row["uuid"]
                        or not isinstance(data.get("token"), str) or not data["token"].isascii()
                        or not secrets.compare_digest(data["token"], self.report.get("token", ""))):
                    return False
            else:
                self.plan = ()
            self.device = _identity(row)
            self.report = dict(device=row["device"], uuid=row["uuid"], label=row.get("label"),
                               generation=row["generation"], running=True, can_repair=False,
                               result="links_running" if repair else "deep_running", ts=int(time.time()),
                               entries=0, directories=0, errors=0, examples=[])
            return True

    def _update(self, **fields):
        with self.lock:
            self.report.update(fields)

    def _finish(self, result, plan=()):
        with self.lock:
            self._invalidate()
            if result == "deep_errors" and plan:
                self.plan = plan
                self.expires = time.monotonic() + PLAN_LIFETIME
                self.report.update(can_repair=True, token=secrets.token_urlsafe(24))
            self.report.update(running=False, result=result)
        return result

    def interrupt(self, action):
        return self._finish("links_interrupted" if action == "repair_links" else "deep_interrupted")

    def run(self, row, action):
        repair = action == "repair_links"
        wrote = False
        try:
            if self.device != _identity(row) or not _present(row):
                return self._finish("identity")
            condition = inspect_volume(row, False)
            if condition != "clean":
                return self._finish(condition)
            with _exclusive(row, repair) as fd:
                errors, fresh = _scan(fd, self._update)
                if not _verified(fd, row):
                    return self._finish("identity")
                if repair:
                    # Recompute the complete plan on the locked device. Never apply
                    # a reference, a path or a guessed sequence supplied by a client.
                    if not fresh or fresh != self.plan:
                        return self._finish("links_changed")
                    for instruction in fresh:
                        if not _verified(fd, row):
                            return self._finish("links_failed" if wrote else "links_changed")
                        wrote = True
                        _write_link(fd, instruction)
                    self._update(entries=0, directories=0, errors=0, examples=[])
                    errors, _ = _scan(fd, self._update)
                    if errors or not _verified(fd, row):
                        return self._finish("links_failed")
            if not _present(row):
                return self._finish("links_failed" if wrote else "identity")
            if repair:
                if inspect_volume(row, False) != "clean":
                    return self._finish("links_failed")
                return self._finish("links_repaired")
            return self._finish("deep_errors" if errors else "deep_clean", fresh)
        except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError) as exc:
            if wrote:
                return self._finish("links_failed")
            code = {errno.EBUSY: "in_use", errno.ENOENT: "offline", errno.ENODEV: "identity",
                    errno.EACCES: "access", errno.EPERM: "access"}.get(getattr(exc, "errno", None))
            return self._finish(code or "deep_incomplete")
