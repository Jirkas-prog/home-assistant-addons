"""Only use distinct, currently mounted HA storage roots. Never mount devices ourselves."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path


def sync_dir(path: Path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path: Path, content: bytes):
    """Flush before publishing. Temporary files are private even on shared mounts."""
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".pending-")
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        sync_dir(path.parent)
    finally:
        Path(temp).unlink(missing_ok=True)


def save(path: Path, record: dict):
    atomic(path, (json.dumps(record, sort_keys=True) + "\n").encode())


def digest(path: Path):
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()


def regular(path: Path):
    mode = path.lstat().st_mode
    if not stat.S_ISREG(mode) or path.stat().st_nlink != 1:
        raise RuntimeError(f"Expected a regular file: {path.name}")
    return path


def subdir(parent: Path, name: str, create=True):
    path = parent / name
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    if not stat.S_ISDIR(path.lstat().st_mode) or path.stat().st_dev != parent.stat().st_dev:
        raise RuntimeError(f"Unsafe folder: {name}")
    return path


def read_json(path: Path, *, limit=65536):
    size = regular(path).stat().st_size
    if limit is not None and size > limit:
        raise RuntimeError(f"Unexpected file size: {path.name}")
    return json.loads(path.read_bytes())


def _mount_types():
    result = {}
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        raw = line.split()[4]
        path = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), raw)
        if re.fullmatch(r"/(?:media|share)/[A-Za-z0-9_-]+", path):
            result.setdefault(Path(path), set()).add(line.split(" - ", 1)[1].split()[0])
    return result


def list_mounts():
    """Trigger HA automounts, then exclude network aliases and empty mount points."""
    mounts = {}
    local = {"ext2", "ext3", "ext4", "btrfs", "vfat", "exfat", "ntfs", "ntfs3", "fuseblk", "f2fs"}
    if os.environ.get("HA_RESTIC_INTEGRATION") == "1":
        local.add("tmpfs")
    for path, kinds in sorted(_mount_types().items()):
        try:
            if kinds - local - {"autofs"} or path.is_symlink():
                continue
            usage = shutil.disk_usage(path)
            if "autofs" in kinds and not _mount_types().get(path, set()).intersection(local):
                continue
            info = path.stat()
            if info.st_dev == path.parent.stat().st_dev or not stat.S_ISDIR(info.st_mode):
                continue
            writable = (path.parent == Path('/share') and os.access(path, os.W_OK)
                        and not os.statvfs(path).f_flag & os.ST_RDONLY)
            mounts[str(path)] = dict(path=str(path), total=usage.total, free=usage.free,
                                     writable=writable, dev=info.st_dev)
        except OSError:
            continue
    return mounts


def _disk(dev):
    """Resolve two partitions of one local drive to the same parent if exposed."""
    if not hasattr(os, "major") or not os.major(dev):
        return dev
    block = Path(f"/sys/dev/block/{os.major(dev)}:{os.minor(dev)}")
    if not block.exists():
        return dev
    block = block.resolve()
    return block.parent if (block / "partition").is_file() else block


def same_drive(first, second):
    return _disk(first["dev"]) == _disk(second["dev"])


def validate_pair(mounts, source, target, *, allow_missing_source=False):
    if not isinstance(source, str) or not isinstance(target, str):
        raise ValueError("Invalid storage paths")
    if target not in mounts or not mounts[target]["writable"]:
        raise RuntimeError("Backup disk unavailable. Mount it as a writable Share.")
    if source not in mounts:
        if allow_missing_source:
            return
        raise RuntimeError("Source disk is not mounted.")
    if same_drive(mounts[source], mounts[target]):
        raise RuntimeError("Source and destination must be different drives.")
