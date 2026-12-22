"""Local HA media and share folders. Never treat a child mount as local data."""
from __future__ import annotations

import http.client
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat

import storage
import supervisor


ROOTS = frozenset({"/media", "/share"})
_MOUNTINFO = Path("/proc/self/mountinfo")
_UNVERIFIED = "Cannot verify the local Home Assistant folder mounts."
_SKIP = frozenset({
    "Zalohy", "ResticBackup", "lost+found", "$RECYCLE.BIN", "System Volume Information",
    ".Trash", ".Trash-0", ".Trash-1000", ".Trashes", "#recycle", ".recycle", "@Recycle",
})


def mount_id(fd: int) -> str:
    """st_dev alone cannot detect a bind of the same filesystem."""
    for line in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines():
        if line.startswith("mnt_id:") and (value := line[7:].strip()).isdigit():
            return value
    raise RuntimeError(_UNVERIFIED)


def _mountinfo():
    rows = _MOUNTINFO.read_text(encoding="utf-8", errors="surrogateescape").splitlines()
    if not rows:
        raise RuntimeError(_UNVERIFIED)
    for line in rows:
        before, sep, after = line.partition(" - ")
        fields = before.split()
        if (not sep or len(fields) < 6 or not fields[0].isdigit() or not after.split()
                or not re.fullmatch(r"[0-9]+:[0-9]+", fields[2]) or not fields[3].startswith("/")):
            raise RuntimeError(_UNVERIFIED)
        path = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[4])
        if not path.startswith("/"):
            raise RuntimeError(_UNVERIFIED)
        yield path, fields[0], after.split()[0], fields[2], fields[3]


def _mounts():
    for path, mid, fs, _, _ in _mountinfo():
        yield path, mid, fs


def nested_mounts(source: str) -> set[str]:
    prefix = source.rstrip("/") + "/"
    return {path[len(prefix):] for path, _, _ in _mounts() if path.startswith(prefix)}


def _on_data_device(dev: int) -> bool:
    data = os.stat("/data", follow_symlinks=False)
    return stat.S_ISDIR(data.st_mode) and dev == data.st_dev


def local_mounts() -> dict[str, dict]:
    """Return only explicit HA bind mounts on the app data filesystem."""
    result = {}
    try:
        local = storage._local_types()
        roots = {(path, mid): fs for path, mid, fs in _mounts() if path in ROOTS and fs in local}
    except (OSError, RuntimeError):
        return {}
    for path in sorted({path for path, _ in roots}):
        try:
            fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
            try:
                dev = os.fstat(fd).st_dev
                mid = mount_id(fd)
                if (path, mid) not in roots or not _on_data_device(dev):
                    continue
                usage = shutil.disk_usage(fd)
                result[path] = dict(path=path, dev=dev, mount_id=mid, filesystem=roots[path, mid],
                                    total=usage.total, free=usage.free, writable=False,
                                    local_folder=True, volume=None)
            finally:
                os.close(fd)
        except (OSError, RuntimeError):
            continue
    return result


def _restored(source: str) -> bool:
    """Recognize only a local, marked Drive Backup restore directory."""
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    root = os.open(source, flags)
    try:
        if not stat.S_ISDIR(os.stat("restored", dir_fd=root, follow_symlinks=False).st_mode):
            return False
        folder = os.open("restored", flags, dir_fd=root)
        try:
            if mount_id(folder) != mount_id(root):
                raise RuntimeError(_UNVERIFIED)
            marker = os.stat(".ha-restic-restore", dir_fd=folder, follow_symlinks=False)
            return stat.S_ISREG(marker.st_mode)
        finally:
            os.close(folder)
    except FileNotFoundError:
        return False
    finally:
        os.close(root)


def _registered():
    mounts = supervisor._api("/mounts")["mounts"]
    if not isinstance(mounts, list):
        raise ValueError
    for entry in mounts:
        name, usage = entry["name"], entry["usage"]
        if (not isinstance(name, str) or not name or PurePosixPath(name).name != name
                or name == ".." or "\0" in name or usage not in ("media", "share", "backup")):
            raise ValueError
        yield name, usage, entry.get("type")


def exclusions(source: str, configured: set[str]) -> set[str]:
    """Build relative exclusions only when preparing a selected local source."""
    if source not in ROOTS:
        return set()
    try:
        ignored = nested_mounts(source) | _SKIP
        for path in configured:
            if path.startswith(source + "/"):
                rel = path[len(source) + 1:]
                if not rel or any(part in ("", ".", "..") for part in rel.split("/")):
                    raise ValueError
                ignored.add(rel)
        # A registered but inactive automount may not currently appear in mountinfo.
        for name, usage, kind in _registered():
            # A native backup disk may also have an app-managed bind under
            # /share. Reserve its name even when that bind is currently absent.
            if source == "/" + usage or (source == "/share" and usage == "backup" and kind == "disk"):
                ignored.add(name)
        if ("restored" not in ignored and "restored/.ha-restic-restore" not in ignored
                and _restored(source)):
            ignored.add("restored")
        return ignored
    except (OSError, RuntimeError, http.client.HTTPException, AttributeError,
            KeyError, TypeError, ValueError) as error:
        raise RuntimeError(_UNVERIFIED) from error


def _archive_mounts(source, root_id, approved):
    """Only direct, registered children are excluded by Supervisor's folder writer."""
    roots = []
    seen = set()
    filesystems = {"disk": storage._local_types(), "cifs": {"cifs", "smb3"}, "nfs": {"nfs", "nfs4"}}
    disks = set()
    for path, mid, fs, dev, origin in _mountinfo():
        if path == source:
            roots.append((mid, dev))
        if not path.startswith(source + "/"):
            continue
        name = path[len(source) + 1:]
        kind = approved.get(name)
        # A normal automount may have one trigger plus one mounted volume.
        layer = (name, fs == "autofs")
        if not kind or layer in seen or (fs != "autofs" and fs not in filesystems[kind]):
            return False
        seen.add(layer)
        if kind == "disk" and fs != "autofs":
            if origin != "/":
                return False
            disks.add(dev)
    return len(roots) == 1 and roots[0][0] == root_id and roots[0][1] not in disks


def archive_allowed(folder: str, configured: set[str]) -> bool:
    """Preflight an optional whole-folder export at save time and before each POST.

    Supervisor cannot accept Drive Backup's custom exclusions. In particular,
    a Backup-usage USB disk bound into /share is NOT a Share-usage mount.
    """
    if folder not in ("media", "share") or not isinstance(configured, (set, frozenset)):
        return False
    source = "/" + folder
    try:
        root = local_mounts().get(source)
        if not root:
            return False
        approved = {}
        names = set()
        forbidden = {"zalohy", "resticbackup"}
        for name, usage, kind in _registered():
            if name.casefold() in names or kind not in ("disk", "cifs", "nfs"):
                return False
            names.add(name.casefold())
            if usage == folder:
                approved[name] = kind
            elif folder == "share" and usage == "backup" and kind == "disk":
                forbidden.add(name.casefold())
        for path in configured:
            if not re.fullmatch(r"/(?:media|share)(?:/[A-Za-z0-9_-]+)?", path):
                return False
            if path.startswith(source + "/") and approved.get(path[len(source) + 1:]) != "disk":
                return False
        fd = os.open(source, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        try:
            if mount_id(fd) != root["mount_id"] or os.fstat(fd).st_dev != root["dev"]:
                return False
            # Inspect names only. A stat of an excluded child can wake autofs.
            with os.scandir(fd) as entries:
                if any(entry.name.casefold() in forbidden for entry in entries):
                    return False
            return _archive_mounts(source, root["mount_id"], approved)
        finally:
            os.close(fd)
    except (OSError, RuntimeError, http.client.HTTPException, AttributeError,
            KeyError, TypeError, ValueError):
        return False
