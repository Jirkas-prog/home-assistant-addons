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


def digest(path: Path, *, progress=None):
    with path.open('rb') as src:
        if progress is not None:
            checksum = hashlib.sha256()
            while block := src.read(1024 * 1024):
                checksum.update(block)
                progress.advance(len(block))
            return checksum.hexdigest()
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


def _mount_types(ids=None):
    result = {}
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        raw = line.split()[4]
        path = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), raw)
        if re.fullmatch(r"/(?:media|share)/[A-Za-z0-9_-]+", path):
            kind = line.split(" - ", 1)[1].split()[0]
            result.setdefault(Path(path), set()).add(kind)
            if ids is not None and kind != "autofs":
                ids[Path(path)] = line.split()[0]
    return result


def _local_types():
    local = {"ext2", "ext3", "ext4", "btrfs", "vfat", "exfat", "ntfs", "ntfs3", "fuseblk", "f2fs"}
    if os.environ.get("HA_RESTIC_INTEGRATION") == "1":
        local.add("tmpfs")
    return local


def mounted_paths():
    """Observe mount entries without probing drives or triggering automounts."""
    local = _local_types()
    return {str(path) for path, kinds in _mount_types().items()
            if len(kinds & local) == 1 and not (kinds - local - {"autofs"})}


def list_mounts(*, only=None, rescan=False):
    """Observe mounted local disks. Probe dormant triggers only for explicit jobs."""
    mounts = {}
    local = _local_types()
    ids = {}
    for path, kinds in sorted(_mount_types(ids).items()):
        # Even statvfs can start an unrelated network mount on HAOS.
        if only is not None and str(path) not in only:
            continue
        if not rescan and only is None and kinds == {"autofs"}:
            continue
        try:
            if kinds - local - {"autofs"} or path.is_symlink():
                continue
            usage = shutil.disk_usage(path)
            if "autofs" in kinds:
                kinds = _mount_types(ids).get(path, set())
            filesystems = kinds.intersection(local)
            if len(filesystems) != 1 or kinds - local - {"autofs"}:
                continue
            info = path.stat()
            if info.st_dev == path.parent.stat().st_dev or not stat.S_ISDIR(info.st_mode):
                continue
            fs = os.statvfs(path)
            writable = (path.parent == Path('/share') and os.access(path, os.W_OK)
                        and not fs.f_flag & os.ST_RDONLY)
            # On FAT, exFAT and F2FS f_fsid is just the reusable device number.
            # Only trust drivers that derive it from a persistent filesystem ID.
            filesystem = filesystems.pop()
            stable = filesystem in {"ext4", "btrfs", "ntfs3", "tmpfs"}
            fsid = getattr(fs, "f_fsid", 0) if stable else None
            mounts[str(path)] = dict(path=str(path), total=usage.total, free=usage.free,
                                     writable=writable, dev=info.st_dev, filesystem=filesystem,
                                     mount_id=ids.get(path),
                                     volume=f"{filesystem}:{fsid:x}" if fsid else None)
        except OSError:
            continue
    return mounts


def volume_marker(volume):
    if volume and re.fullmatch(r"marker:[0-9a-f]{32}", volume):
        return ".ha-restic-volume-" + volume[7:]
    return None


def matches_volume(mount, volume):
    if not mount or not volume:
        return False
    marker = volume_marker(volume)
    if not marker:
        return mount.get("volume") == volume
    try:
        info = (Path(mount["path"]) / marker).lstat()
        return stat.S_ISREG(info.st_mode) and info.st_size == 0 and info.st_dev == mount["dev"]
    except OSError:
        return False


def mark_replacement(disk, device, volume):
    """Only mark verified replacements lacking a stable filesystem identifier."""
    marker = volume_marker(volume)
    if marker:
        fd = os.open(disk, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if os.fstat(fd).st_dev != device:
                raise RuntimeError("Restore destination changed.")
            os.close(os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd))
            os.fsync(fd)
        finally:
            os.close(fd)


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


def restore_capacity(disk, estimate):
    """Include allocation overhead. Availability may still change during a restore."""
    fs = os.statvfs(disk)
    free = shutil.disk_usage(disk).free
    items = estimate["items"]
    allocated = estimate["allocated"]
    # Allow for directory entries, extended attributes and filesystem metadata.
    # Cap the proportional part so a multi-TB restore needs no multi-GB margin.
    required = allocated + items * 512 + min(256 * 1024**2, (allocated + 999) // 1000)
    reason = ""
    if free < required:
        reason = "space"
    elif fs.f_files and fs.f_favail < items:
        reason = "inodes"
    return dict(required=required, free=free, fits=not reason, reason=reason)


def validate_pair(mounts, source, target, *, allow_missing_source=False):
    if not isinstance(source, str) or not isinstance(target, str):
        raise ValueError("Invalid storage paths")
    if target not in mounts or not mounts[target]["writable"]:
        raise RuntimeError("Backup disk unavailable or read-only.")
    if source not in mounts:
        if allow_missing_source:
            return
        raise RuntimeError("Source disk is not mounted.")
    if same_drive(mounts[source], mounts[target]):
        raise RuntimeError("Source and destination must be different drives.")
