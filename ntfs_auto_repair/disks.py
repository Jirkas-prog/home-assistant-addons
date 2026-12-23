"""Discover external NTFS partitions using cached kernel and udev information."""
import errno
import os
import re
import stat
import subprocess
from pathlib import Path

from mirror import tool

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


MIRROR_MESSAGE = "$MFTMirr does not match $MFT (record 3)."
EXTENDED_MESSAGE = "$MFTMirr does not match $MFT (record 0)."


def confirmed_mirror_difference(path, probe, *, extended=False, preview=None):
    """Require the exact read-only transcript, including the list of affected records."""
    message = EXTENDED_MESSAGE if extended else MIRROR_MESSAGE
    if (probe.stdout + probe.stderr).strip() != message:
        return False
    if preview is None:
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
    if extended:
        expected.insert(6, "Correcting differences in $MFTMirr record 0...OK")
    progress = [line.strip() for line in preview.stdout.splitlines()]
    errors = preview.stderr.strip().splitlines()
    return (preview.returncode == 1 and progress == expected and errors[:2] == [message] * 2
            and errors[2:] in (["Remount failed: I/O error"], ["Remount failed: Input/output error"]))


def parse_flags(details):
    flags = re.search(r"Volume Flags:\s*(0x[0-9a-f]+)", details.stdout, re.I)
    return int(flags[1], 16) if details.returncode == 0 and flags else None


def _classify(fd):
    probe = tool(fd, "ntfs-3g.probe", "--readwrite")
    if probe.returncode == 0:
        flags = parse_flags(tool(fd, "ntfsinfo", "-m"))
        if flags is None:
            return "check_error"
        return "dirty" if flags & 1 else "clean"
    if probe.returncode == 13:
        message = (probe.stdout + probe.stderr).strip()
        if message in (MIRROR_MESSAGE, EXTENDED_MESSAGE):
            extended = message == EXTENDED_MESSAGE
            preview = tool(fd, "ntfsfix", "-n")
            if confirmed_mirror_difference(None, probe, extended=extended, preview=preview):
                return "mirror_extended" if extended else "mirror_difference"
            return "mirror_unsafe" if extended else "check_error"
    return {14: "hibernated", 15: "dirty", 16: "in_use", 19: "access"}.get(probe.returncode, "check_error")


def inspect_volume(item, allow_repair):
    """Keep the same exclusive reservation from diagnosis through final checks."""
    from deep import _exclusive, _verified

    writing = False
    try:
        # Reject a stale link before opening. The reservation also validates
        # the opened block device, filesystem UUID and current USB generation.
        st = os.stat(item["device"])
        if not stat.S_ISBLK(st.st_mode) or f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}" != item["number"]:
            return "identity"
        with _exclusive(item, allow_repair) as fd:
            condition = _classify(fd)
            if not _verified(fd, item):
                return "identity"
            # Record 0 always requires the separate, explicitly approved recovery.
            if not allow_repair or condition not in ("dirty", "mirror_difference"):
                return condition
            writing = True
            result = tool(fd, "ntfsfix", "-d")
            os.fsync(fd)
            if result.returncode or tool(fd, "ntfs-3g.probe", "--readwrite").returncode:
                return "repair_error"
            flags = parse_flags(tool(fd, "ntfsinfo", "-m"))
            if flags is None or flags & 1 or not _verified(fd, item):
                return "repair_error"
            return "mirror_repaired" if condition == "mirror_difference" else "repaired"
    except OSError as exc:
        if writing:
            return "repair_error"
        return {errno.EBUSY: "in_use", errno.ENOENT: "offline", errno.ENODEV: "identity",
                errno.EACCES: "access", errno.EPERM: "access", errno.EROFS: "access"}.get(exc.errno, "check_error")
    except subprocess.SubprocessError:
        return "repair_error" if writing else "check_error"
