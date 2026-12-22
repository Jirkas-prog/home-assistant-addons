"""Discover external NTFS partitions using cached kernel and udev information."""
import errno
import os
import re
import stat
import subprocess
from pathlib import Path

SYS = Path("/sys/class/block")
UDEV = Path("/run/udev/data")
BY_ID = Path("/dev/disk/by-id")


def inventory():
    entries = []
    protected = set()
    for block in SYS.iterdir():
        try:
            if not (block / "partition").is_file():
                continue
            parent = block.resolve().parent
            number = (block / "dev").read_text().strip()
            lines = (UDEV / ("b" + number)).read_text(errors="replace").splitlines()
            props = dict(line[2:].split("=", 1) for line in lines if line.startswith("E:") and "=" in line)
            if any(props.get(k, "").lower().startswith(("hassos-", "haos-")) for k in ("ID_FS_LABEL", "ID_PART_ENTRY_NAME")):
                protected.add(parent)
            links = sorted(line[len("S:disk/by-id/"):] for line in lines if line.startswith("S:disk/by-id/"))
            uuid = props.get("ID_FS_UUID", "").upper()
            if "/usb" not in str(parent) or props.get("ID_FS_TYPE") != "ntfs" or not uuid or not links:
                continue
            name = next((name for name in links if name.startswith("ata-")), links[0])
            entries.append((parent, dict(device=str(BY_ID / name), uuid=uuid,
                label=props.get("ID_FS_LABEL", "").replace("_", " ") or block.name,
                model=props.get("ID_MODEL", "").replace("_", " "), node=block.name,
                size=int((block / "size").read_text()) * 512, number=number,
                generation=(parent / "diskseq").read_text().strip())))
        except (FileNotFoundError, ProcessLookupError):
            continue
    return [entry for parent, entry in entries if parent not in protected]


def command(*args):
    return subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=180)


def device_access_error(item, *, write=True):
    path = item["device"]
    try:
        # Check the kernel device number before opening. Recheck identity before repair.
        st = os.stat(path)
        if not stat.S_ISBLK(st.st_mode) or f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}" != item["number"]:
            return "identity"
        fd = os.open(path, (os.O_RDWR if write else os.O_RDONLY) | os.O_EXCL | os.O_NONBLOCK)
        os.close(fd)
    except OSError as exc:
        if exc.errno == errno.EBUSY:
            return "in_use"
        if exc.errno in (errno.ENOENT, errno.ENODEV):
            return "offline"
        return "access"
    return None


MIRROR_MESSAGE = "$MFTMirr does not match $MFT (record 3)."


def confirmed_mirror_difference(path, probe):
    """Only recognize a readable primary and a simulated correction to mirror record 3."""
    if (probe.stdout + probe.stderr).strip() != MIRROR_MESSAGE:
        return False
    preview = command("ntfsfix", "-n", path)
    # libntfs logs progress and diagnostics on separate streams. With -n the
    # correction is simulated, so trying to reopen sees the original mismatch.
    expected = [
        "Mounting volume... FAILED", "Attempting to correct errors...",
        "Processing $MFT and $MFTMirr...", "Reading $MFT... OK", "Reading $MFTMirr... OK",
        "Comparing $MFTMirr to $MFT... FAILED", "Correcting differences in $MFTMirr record 3...OK",
        "Processing of $MFT and $MFTMirr completed successfully.",
        "Setting required flags on partition... OK", "Going to empty the journal ($LogFile)... OK",
    ]
    progress = [line.strip() for line in preview.stdout.splitlines()]
    errors = preview.stderr.strip().splitlines()
    return (preview.returncode == 1 and progress == expected and errors[:2] == [MIRROR_MESSAGE] * 2
            and errors[2:] in (["Remount failed: I/O error"], ["Remount failed: Input/output error"]))


def volume_flags(path):
    details = command("ntfsinfo", "-m", path)
    flags = re.search(r"Volume Flags:\s*(0x[0-9a-f]+)", details.stdout, re.I)
    return int(flags[1], 16) if details.returncode == 0 and flags else None


def inspect_volume(item, allow_repair):
    """The NTFS library also takes an exclusive block-device open during repair."""
    path = item["device"]
    error = device_access_error(item, write=allow_repair)
    if error:
        return error
    info = command("blkid", "-p", "-o", "export", path)
    props = dict(line.split("=", 1) for line in info.stdout.splitlines() if "=" in line)
    if info.returncode or props.get("TYPE") != "ntfs" or props.get("UUID", "").upper() != item["uuid"]:
        return "identity"
    probe = command("ntfs-3g.probe", "--readwrite", path)
    condition = "dirty"
    if probe.returncode == 0:
        flags = volume_flags(path)
        if flags is None:
            return "check_error"
        if not flags & 1:
            return "clean"
    elif probe.returncode == 13 and confirmed_mirror_difference(path, probe):
        condition = "mirror_difference"
    elif probe.returncode != 15:
        return {14: "hibernated", 16: "in_use", 19: "access"}.get(probe.returncode, "check_error")
    if not allow_repair:
        return condition
    if not any(all(row[k] == item[k] for k in ("device", "uuid", "generation", "number")) for row in inventory()):
        return "identity"
    error = device_access_error(item)
    if error:
        return error
    fixed = command("ntfsfix", "-d", path)
    if fixed.returncode:
        return "repair_error"
    if command("ntfs-3g.probe", "--readwrite", path).returncode != 0:
        return "repair_error"
    flags = volume_flags(path)
    if flags is None or flags & 1:
        return "repair_error"
    return "mirror_repaired" if condition == "mirror_difference" else "repaired"
