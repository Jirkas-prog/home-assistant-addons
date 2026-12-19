"""Passive Supervisor inventory and an explicitly confirmed local Share mount."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time

import supervisor

SUPPORTED = {"ext2", "ext3", "ext4", "ntfs", "ntfs3", "vfat", "exfat", "btrfs", "f2fs"}
STALE = "Drive no longer available. Rescan and confirm again."
FAILED = "Home Assistant could not mount the drive. Check Storage and the Supervisor log."
IN_USE = "Storage name already in use."
BAD_NAME = "Choose a name using letters, numbers and underscores."
DEVICE = re.compile(r"/dev/(?:sd[a-z]+|vd[a-z]+|nvme\d+n\d+p|mmcblk\d+p)\d+$")


def _text(value):
    return "".join(c for c in value if c.isprintable())[:100].strip() if isinstance(value, str) else ""


def _number(value):
    return value if type(value) is int and value > 0 else 0


def _active_path(part, attrs, mounts):
    try:
        dev = os.makedev(int(attrs["MAJOR"]), int(attrs["MINOR"]))
        for path, mount in mounts.items():
            if mount["dev"] == dev:
                return path
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        pass
    for point in part.get("mount_points") or ():
        for path in mounts:
            if point in (path, "/mnt/data/supervisor" + path):
                return path
    return ""


def _system(part, attrs):
    labels = (part.get("name"), attrs.get("ID_FS_LABEL"), attrs.get("ID_PART_ENTRY_NAME"))
    return (any(_text(s).lower().startswith(("hassos-", "haos-")) for s in labels)
            or any(p in ("/", "/boot", "/mnt/data", "/mnt/boot", "/mnt/overlay")
                   for p in (part.get("mount_points") or ())))


def _eligible(disks):
    """Only Supervisor's mountable list can authorize a device, never a UI path."""
    partitions = {}
    for disk in disks:
        for p in disk.get("partitions") or ():
            device = _text(p.get("device"))
            if DEVICE.fullmatch(device) and p.get("mountable") is True and p.get("uuid"):
                partitions[device] = p
    return partitions


class DriveDiscovery:
    def __init__(self):
        self._key = secrets.token_bytes(32)
        self._lock = threading.Lock()
        self._cache = None
        self._refreshing = False
        self._expires = 0
        self._revision = 0

    def _read(self):
        hardware = supervisor._api("/hardware/info")
        if not isinstance(hardware.get("drives"), list):
            raise ValueError("No drive inventory")
        try:
            disks = supervisor._api("/host/disks")["disks"]
            return hardware, _eligible(disks)
        except (RuntimeError, ValueError, KeyError, TypeError, OSError):
            # A restricted or older Supervisor can still provide passive discovery.
            return hardware, None

    def _update(self, revision):
        try:
            result = self._read()
        except Exception:
            result = None
        with self._lock:
            if revision == self._revision:
                self._cache = result
                self._expires = time.monotonic() + 10
            self._refreshing = False

    def invalidate(self):
        with self._lock:
            self._revision += 1
            self._cache = None
            self._expires = 0

    def info(self, mounts):
        # Only poll while a user has the panel open. A slow Supervisor never
        # holds up status, backups, native sensors or a second browser tab.
        with self._lock:
            if not self._refreshing and time.monotonic() >= self._expires:
                self._refreshing = True
                threading.Thread(target=self._update, args=(self._revision,),
                                 name="drive-discovery", daemon=True).start()
            cached, pending = self._cache, self._refreshing
        if cached is not None:
            try:
                return self._inventory(*cached, mounts)[0]
            except (TypeError, KeyError, ValueError, AttributeError):
                pass
        return dict(status="pending" if pending else "unavailable", drives=[], can_mount=False)

    def _inventory(self, hardware, eligible, mounts):
        attrs = {d.get("dev_path") or "/dev/" + _text(d.get("name")): d.get("attributes") or {}
                 for d in hardware.get("devices") or [] if d.get("subsystem") in (None, "block")}
        drives, actions = [], {}
        for drive in hardware["drives"]:
            raw = drive.get("filesystems") or []
            parts = [p for p in raw if not re.match(r"^/dev/(loop|zram|ram|dm-|sr)", _text(p.get("device")))]
            if (raw and not parts) or re.match(r"^/dev/(loop|zram|ram|dm-|sr)", _text(drive.get("dev_path"))):
                continue
            if any(_system(part, attrs.get(part.get("device"), {})) for part in parts):
                continue
            if not parts and not _number(drive.get("size")):
                continue
            volumes = []
            for part in parts:
                device = _text(part.get("device"))
                properties = attrs.get(device, {})
                path = _active_path(part, properties, mounts)
                candidate = (eligible or {}).get(device)
                fs = _text((candidate or {}).get("filesystem") or properties.get("ID_FS_TYPE")).lower()
                volume = dict(name=_text(part.get("name") or properties.get("ID_FS_LABEL")),
                              filesystem=fs, size=_number(part.get("size")), path=path)
                if path:
                    status = "media" if path.startswith("/media/") else (
                        "writable" if mounts[path]["writable"] else "readonly")
                elif part.get("mount_points"):
                    status = "in_use"
                elif fs and fs not in SUPPORTED:
                    status = "unsupported"
                elif candidate and candidate.get("read_only") is True:
                    status = "readonly"
                elif candidate and candidate.get("read_only") is False and fs in SUPPORTED:
                    status = "unmounted"
                    # The UI gets an opaque reference only. Recompute it from
                    # fresh hardware + Supervisor data before every mount.
                    uuid = candidate["uuid"]
                    identity = (drive.get("id"), drive.get("serial"), device, uuid, fs, volume["size"])
                    if (volume["size"] and candidate.get("size") == volume["size"]
                            and _text(properties.get("ID_FS_UUID", uuid)).casefold() == _text(uuid).casefold()):
                        token = hmac.new(self._key, json.dumps(identity).encode(), hashlib.sha256).hexdigest()
                        volume["mount_token"] = token
                        actions[token] = dict(device=device, uuid=uuid)
                else:
                    status = "unknown" if eligible is not None else "unmounted"
                volumes.append(dict(volume, status=status))
            drives.append(dict(model=_text(drive.get("model")), bus=_text(drive.get("connection_bus")),
                               size=_number(drive.get("size")) or sum(p["size"] for p in volumes),
                               partitions=volumes))
        return dict(status="ok", drives=drives, can_mount=eligible is not None), actions

    def mount(self, payload, mounts):
        if not isinstance(payload, dict) or set(payload) != {"token", "name"}:
            raise ValueError(STALE)
        token, name = payload["token"], payload["name"]
        if not isinstance(token, str) or not re.fullmatch(r"[a-f0-9]{64}", token):
            raise ValueError(STALE)
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,48}", name):
            raise ValueError(BAD_NAME)
        try:
            hardware, eligible = self._read()
            _, choices = self._inventory(hardware, eligible, mounts)
            registered = supervisor._api("/mounts")["mounts"]
            taken = {m["name"].casefold() for m in registered}
            taken.update(p.name.casefold() for p in Path("/share").iterdir())
        except Exception:
            raise RuntimeError(FAILED) from None
        if name.casefold() in taken:
            raise ValueError(IN_USE)
        pick = choices.get(token)
        if not pick or any(m.get("uuid") == pick["uuid"] for m in registered):
            raise ValueError(STALE)
        try:
            supervisor._api("/mounts", "POST", dict(type="disk", name=name, usage="share",
                                                     read_only=False, **pick))
        except Exception:
            raise RuntimeError(FAILED) from None
        finally:
            self.invalidate()
