"""Poll approved devices only. Physical identities never leave this process in clear text."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
from tempfile import NamedTemporaryFile
import threading

from smart import read_drive


DEVICE = re.compile(r"/dev/(?:sd[a-z]+|nvme[0-9]+n[1-9][0-9]*)")
IDENTIFIER = re.compile(r"[0-9a-f]{20}")
DIGEST = re.compile(r"[0-9a-f]{64}")
FIELDS = ("model", "transport", "capacity", "temperature", "hours", "cycles", "attributes",
          "status", "reason", "checked")


def _atomic(path, value):
    with NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as out:
        temporary = Path(out.name)
        try:
            json.dump(value, out)
            out.flush()
            os.fsync(out.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    fd = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _load(path, fallback):
    if not path.exists():
        return fallback
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError("Unsafe settings file.")
    obj = json.loads(path.read_bytes())
    if not isinstance(obj, dict):
        raise ValueError("Invalid settings file.")
    return obj


def _device(value):
    if not isinstance(value, str) or len(value) > 256:
        return None
    if re.fullmatch(r"/dev/disk/by-id/[A-Za-z0-9_+:.@-]+", value):
        value = os.path.realpath(value)
    return value if DEVICE.fullmatch(value) else None


def _sys(path):
    try:
        return path.read_text().strip()[:256]
    except (OSError, UnicodeError):
        return ""


def hardware(device):
    """Use a disk WWID or the nearest USB bridge identity, never just a reused path."""
    if not DEVICE.fullmatch(device):
        return None
    try:
        row = os.lstat(device)
        if not stat.S_ISBLK(row.st_mode):
            return None
        node = (Path("/sys/class/block") / Path(device).name).resolve(strict=True)
        if ((node / "partition").exists() or
                _sys(node / "dev") != f"{os.major(row.st_rdev)}:{os.minor(row.st_rdev)}"):
            return None
        size = int(_sys(node / "size")) * 512
        if size <= 0:
            return None
        identifier = _sys(node / "wwid") or _sys(node / "device/wwid") or _sys(node / "device/serial")
        if not identifier:
            for parent in node.parents:
                if (parent / "idVendor").is_file() and (parent / "idProduct").is_file():
                    serial = _sys(parent / "serial")
                    if serial and serial.strip("0 "):
                        identifier = "/".join([_sys(parent / k) for k in ("idVendor", "idProduct", "serial")])
                    break
        model = _sys(node / "device/model")
        transport = "USB" if "/usb" in str(node) else "NVMe" if "/nvme" in device else "SATA"
        return dict(model=model, capacity=size, transport=transport, identifier=identifier,
                    instance=(row.st_rdev, _sys(node / "diskseq"), str(node)))
    except (OSError, ValueError):
        return None


def _empty(device, reason, info=None):
    info = info or {}
    return dict(model=info.get("model", ""), transport=info.get("transport", ""),
                capacity=info.get("capacity"), device=device, temperature=None,
                hours=None, cycles=None, attributes=[], status="unknown", reason=reason,
                checked=datetime.now(timezone.utc).isoformat())


def _interval(value):
    if type(value) is not int or not 15 <= value <= 1440:
        raise ValueError("invalid_request")
    return value


class Monitor:
    def __init__(self, data, discovery):
        self.lock = threading.RLock()
        self.path = data / "monitor.json"
        settings = _load(self.path, {})
        self.interval = _interval(settings.get("interval", 60))
        self.bindings = settings.get("bindings", {})
        if not isinstance(self.bindings, dict) or not all(
                isinstance(v, dict) and IDENTIFIER.fullmatch(v.get("id", ""))
                and (v.get("fingerprint") is None or DIGEST.fullmatch(v["fingerprint"]))
                for v in self.bindings.values()):
            raise ValueError("Invalid drive map.")
        self.salt = settings.get("salt", secrets.token_hex(32))
        if not DIGEST.fullmatch(self.salt):
            raise ValueError("Invalid drive settings.")
        self.discovery = discovery
        self.drives = []
        self.pending = {}
        self.options = []
        self.running = False
        self.wake = threading.Event()
        self.stopping = threading.Event()
        options = _load(data / "options.json", {}).get("drives", [])
        if not isinstance(options, list):
            raise ValueError("Invalid options.")
        seen = set()
        for idx, item in enumerate(options, 1):
            raw = item.get("device") if isinstance(item, dict) else None
            if not isinstance(raw, str) or raw in seen:
                continue
            seen.add(raw)
            label = str(item.get("label") or "").strip()[:48] or f"Drive {idx}"
            self.options.append((raw, label))
            self.bindings.setdefault(raw, dict(id=secrets.token_hex(10), fingerprint=None))
        # Prune stale selections. Never transfer their bindings to newly added paths.
        self.bindings = {path: self.bindings[path] for path, _ in self.options}
        self._save()

    def _save(self):
        _atomic(self.path, dict(interval=self.interval, salt=self.salt, bindings=self.bindings))

    def _probe(self, raw):
        device = _device(raw)
        if not device:
            return _empty("", "unmapped"), None
        info = hardware(device)
        if not info:
            return _empty(device, "not_available"), None
        try:
            result = read_drive(device)
        except Exception:
            return _empty(device, "probe_failed", info), None
        if hardware(device) != info or _device(raw) != device:
            return _empty(device, "identity_changed"), None
        # A USB bridge can keep its own identity when the disk behind it changes.
        identity = result.get("_wwn") or result.get("_serial") or info["identifier"]
        if not identity:
            unavailable = _empty(device, result.get("reason") or "not_supported", info)
            if result.get("status") == "standby":
                unavailable["status"] = "standby"
            return unavailable, None
        digest = hashlib.sha256(json.dumps([self.salt, identity, info["capacity"]]).encode()).hexdigest()
        public = _empty(device, "probe_failed", info)
        for field in FIELDS:
            if result.get(field) not in (None, "") or field == "reason":
                public[field] = result.get(field)
        return public, digest

    def scan(self):
        with self.lock:
            if self.running:
                return
            self.running = True
        try:
            rows, pending, fingerprints = [], {}, {}
            for raw, label in self.options:
                if self.stopping.is_set():
                    return
                result, fingerprint = self._probe(raw)
                rows.append((raw, label, result, fingerprint))
                if fingerprint:
                    fingerprints[fingerprint] = fingerprints.get(fingerprint, 0) + 1
            devices = []
            with self.lock:
                changed = False
                for raw, label, result, fingerprint in rows:
                    binding = self.bindings[raw]
                    identifier = binding["id"]
                    if fingerprint and fingerprints[fingerprint] > 1:
                        result = _empty(result["device"], "not_supported", result)
                    elif fingerprint and binding["fingerprint"] is None and result["status"] in ("ok", "problem"):
                        binding["fingerprint"] = fingerprint
                        changed = True
                    elif (fingerprint and binding["fingerprint"] and binding["fingerprint"] != fingerprint
                          and result["status"] in ("ok", "problem")):
                        pending[identifier] = (raw, fingerprint)
                        result = _empty(result["device"], "identity_changed", result)
                    devices.append(dict(result, id=identifier, label=label,
                                        entity=f"binary_sensor.drive_health_{identifier}_smart"))
                if changed:
                    self._save()
                self.drives = devices
                self.pending = pending
                interval = self.interval
            self.discovery.update(devices, interval=interval)
        finally:
            with self.lock:
                self.running = False

    def state(self):
        with self.lock:
            return dict(drives=self.drives, interval=self.interval, mqtt=self.discovery.connected(),
                        running=self.running or self.wake.is_set())

    def request(self, action, payload):
        if not isinstance(payload, dict):
            raise ValueError("invalid_request")
        with self.lock:
            if self.running or self.wake.is_set():
                raise RuntimeError("busy")
            if action == "settings" and set(payload) == {"interval"}:
                interval = _interval(payload["interval"])
                previous = self.interval
                self.interval = interval
                try:
                    self._save()
                except OSError:
                    self.interval = previous
                    raise
            elif action == "rebind" and set(payload) == {"id", "confirm"} and payload["confirm"] is True:
                ident = payload["id"]
                if not isinstance(ident, str) or ident not in self.pending:
                    raise RuntimeError("identity_changed")
                raw, fingerprint = self.pending[ident]
                previous = self.bindings[raw]
                # Always give a replacement its own MQTT identity. Recheck on the next poll.
                self.bindings[raw] = dict(id=secrets.token_hex(10), fingerprint=fingerprint)
                try:
                    self._save()
                except OSError:
                    self.bindings[raw] = previous
                    raise
                self.pending.clear()
                self.drives = []
            elif action != "refresh" or payload:
                raise ValueError("invalid_request")
            self.wake.set()

    def run(self):
        while not self.stopping.is_set():
            self.wake.clear()
            try:
                self.scan()
                wait = self.interval * 60
            except Exception:
                print("Drive check unavailable. Retrying in one minute.", flush=True)
                wait = 60
            self.wake.wait(wait)
