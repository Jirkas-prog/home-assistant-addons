"""Read a selected whole Linux disk with smartctl. Never scan devices or start tests."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat
import subprocess


_DISK = re.compile(r"/dev/(?:sd[a-z]+|nvme[0-9]+n[1-9][0-9]*)")
_TOOL = "/usr/sbin/smartctl"
_TIMEOUT = 12
_ATA = {
    5: ("reallocated_sectors", "reallocated_sector"),
    187: ("reported_uncorrectable", "reported_uncorrect"),
    197: ("pending_sectors", "current_pending_sector"),
    198: ("offline_uncorrectable", "offline_uncorrect"),
    199: ("crc_errors", "udma_crc_error"),
}
_NVME = {
    "critical_warning": "critical_warning",
    "percentage_used": "wear_percent",
    "available_spare": "spare_percent",
    "available_spare_threshold": "spare_threshold_percent",
    "unsafe_shutdowns": "unsafe_shutdowns",
    "media_errors": "media_errors",
    "num_err_log_entries": "error_log_entries",
}


def _text(value):
    if not isinstance(value, str) or not value.strip().isprintable():
        return ""
    return value.strip()[:160]


def _number(value):
    return value if type(value) is int and 0 <= value < 2**128 else None


def _object(value):
    return value if isinstance(value, dict) else {}


def _empty(device, reason, transport=""):
    # Keep identifiers private to the caller. Never return raw tool messages,
    # arguments, environment variables or an unfiltered SMART object.
    return dict(model="", device=device, transport=transport, capacity=None,
                status="unknown", reason=reason, temperature=None, hours=None,
                cycles=None, attributes=[], checked=datetime.now(timezone.utc).isoformat(),
                _serial="", _wwn="")


def _inspect(device):
    """Revalidate the block node, sysfs name and kernel disk sequence around every read."""
    node = Path(device)
    info = node.lstat()
    if not stat.S_ISBLK(info.st_mode):
        raise ValueError("Not a whole block device.")
    dev = f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"
    block = (Path("/sys/dev/block") / dev).resolve(strict=True)
    if block.name != node.name or (block / "partition").exists():
        raise ValueError("Block device identity mismatch.")
    if (block / "dev").read_text().strip() != dev:
        raise ValueError("Block device number mismatch.")
    # Disk numbers can be reused after a USB detach. diskseq is independent
    # of /dev names and is present on supported HA OS Linux kernels.
    sequence = (block / "diskseq").read_text().strip()
    if not sequence.isdecimal():
        raise ValueError("Invalid kernel disk sequence.")
    if node.name.startswith("nvme"):
        transport = "NVMe"
    elif any(re.fullmatch(r"usb[0-9]+", part) for part in block.parts):
        transport = "USB"
    elif any(re.fullmatch(r"ata[0-9]+", part) for part in block.parts):
        transport = "SATA"
    elif (block / "device/vendor").read_text().strip() == "ATA":
        transport = "ATA"
    else:
        transport = "SCSI"
    return transport, info.st_dev, info.st_ino, info.st_rdev, block, sequence


def _command(device, kind):
    # An explicit transport avoids smartctl's potentially wakeful autodetection.
    command = [_TOOL, "-j", "-d", kind]
    if kind != "nvme":
        # 3 = standby/sleep. ATA also stops with 5 if CHECK POWER MODE
        # is unsupported, instead of silently ignoring the no-wake request.
        command.extend(["-n", "standby,3" if kind == "scsi" else "standby,3,5"])
    command.extend(["-i", "-H", "-A"])
    if kind != "nvme":
        command.extend(["-l", "error"])
    command.append(device)
    return subprocess.run(command, shell=False, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=_TIMEOUT,
                          env={"LC_ALL": "C", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"}, check=False)


def _wwn(data):
    wwn = _object(data.get("wwn"))
    naa, oui, unique = (_number(wwn.get(key)) for key in ("naa", "oui", "id"))
    if (naa is not None and 0 < naa < 16 and oui is not None and oui < 2**24
            and unique is not None and unique < 2**36):
        return f"{naa:x}{oui:06x}{unique:09x}"
    logical = _text(data.get("logical_unit_id")).lower().removeprefix("0x")
    return logical if re.fullmatch(r"[a-f0-9]{16,32}", logical) and logical.strip("0") else ""


def _details(data, result):
    model = _text(data.get("model_name")) or _text(data.get("scsi_model_name"))
    if not model:
        model = " ".join(filter(None, (_text(data.get("vendor")), _text(data.get("product")))))
    nvme = _object(data.get("nvme_smart_health_information_log"))
    temperature = _object(data.get("temperature")).get("current", nvme.get("temperature"))
    hours = _object(data.get("power_on_time")).get("hours", nvme.get("power_on_hours"))
    cycles = data.get("power_cycle_count", nvme.get("power_cycles"))
    capacity = _number(_object(data.get("user_capacity")).get("bytes"))
    result.update(model=model[:160], _serial=_text(data.get("serial_number")), _wwn=_wwn(data),
                  capacity=capacity or _number(data.get("nvme_total_capacity")) or None,
                  temperature=temperature if type(temperature) is int and -80 <= temperature <= 180 else None,
                  hours=_number(hours), cycles=_number(cycles))
    attributes = {}
    table = _object(data.get("ata_smart_attributes")).get("table")
    threshold = False
    for row in table if isinstance(table, list) else ():
        if not isinstance(row, dict):
            continue
        threshold |= row.get("when_failed") == "now"
        # ATA IDs have vendor-specific meanings. Do not label an SSD's erase
        # counter as sector damage simply because the numeric ID matches.
        attribute = _ATA.get(_number(row.get("id")))
        if attribute and _text(row.get("name")).lower().startswith(attribute[1]):
            attributes[attribute[0]] = _number(_object(row.get("raw")).get("value"))
    summary = _object(_object(data.get("ata_smart_error_log")).get("summary"))
    attributes["ata_errors"] = _number(summary.get("count"))
    for key, label in _NVME.items():
        attributes[label] = _number(nvme.get(key))
    if attributes["wear_percent"] is None:
        # smartctl also normalizes the known ATA and SCSI SSD endurance formats.
        attributes["wear_percent"] = _number(_object(data.get("endurance_used")).get("current_percent"))
    for unit in ("read", "written"):
        count = _number(nvme.get("data_units_" + unit))
        if count is not None:
            attributes[f"data_{unit}_bytes"] = count * 512_000
    errors = _object(data.get("scsi_error_counter_log"))
    for operation in ("read", "write", "verify"):
        attributes[operation + "_uncorrected"] = _number(_object(errors.get(operation)).get("total_uncorrected_errors"))
    attributes["grown_defects"] = _number(data.get("scsi_grown_defect_list"))
    attributes["non_medium_errors"] = _number(data.get("scsi_non_medium_error_count"))
    result["attributes"] = [dict(name=k, value=v) for k, v in attributes.items() if v is not None]
    return threshold


def _parse(device, transport, process):
    result = _empty(device, "invalid_data", transport)
    rc = process.returncode
    if not 0 <= rc <= 255 or len(process.stdout) > 2 * 1024**2:
        return result
    try:
        data = _object(json.loads(process.stdout))
    except (ValueError, RecursionError):
        return result
    tool = _object(data.get("smartctl"))
    if _number(tool.get("exit_status")) != rc:
        return result
    info = _object(data.get("device"))
    if "name" in info and info["name"] != device:
        return result
    messages = tool.get("messages")
    lines = [_text(_object(msg).get("string")).lower() for msg in messages] if isinstance(messages, list) else []
    errors = " ".join(lines) + " " + process.stderr[:4096].decode("utf-8", "replace").lower()
    power = _text(_object(data.get("power_mode")).get("name")).upper()
    if "permission denied" in errors or "operation not permitted" in errors:
        return dict(result, reason="permission")
    if "no such device" in errors or "no such file" in errors:
        return dict(result, reason="unavailable")
    if rc == 3 and (power in {"STANDBY", "STANDBY_Y", "SLEEP"} or
                    any(re.search(r"device is in (?:standby|sleep)", line) for line in lines)):
        return dict(result, status="standby", reason="standby")
    if rc == 5 or ("not supported" in errors and not info):
        return dict(result, reason="unsupported")
    if info.get("name") != device:
        return dict(result, reason="unavailable" if rc & 2 else "invalid_data")
    protocol = _text(info.get("protocol")).upper()
    expected = {"NVMe": "NVME", "SCSI": "SCSI"}.get(transport, "ATA")
    if protocol != expected:
        return result
    threshold = _details(data, result)
    status = _object(data.get("smart_status"))
    passed = status.get("passed")
    warnings = (_object(data.get("nvme_smart_health_information_log")).get("critical_warning"),
                _object(status.get("nvme")).get("value"))
    support = _object(data.get("smart_support"))
    # An explicit failure has priority over a partial optional log read.
    if any(_number(value) for value in warnings):
        return dict(result, status="problem", reason="critical_warning")
    if threshold or rc & 16:
        return dict(result, status="problem", reason="threshold")
    if passed is False or rc & 8:
        return dict(result, status="problem", reason="smart_failed")
    if support.get("available") is False or support.get("enabled") is False:
        return dict(result, reason="unsupported")
    if rc or "based on an attribute check" in errors:
        return dict(result, reason="incomplete")
    if passed is not True:
        return dict(result, reason="unsupported" if passed is None else "invalid_data")
    if any(value is not None and _number(value) is None for value in warnings):
        return result
    return dict(result, status="ok", reason="")


def read_drive(device: str) -> dict:
    """Read only a whole disk selected by the caller from the administrator's allowlist."""
    if not isinstance(device, str) or not _DISK.fullmatch(device):
        raise ValueError("Invalid drive path.")
    transport = ""
    try:
        identity = _inspect(device)
        transport = identity[0]
        # SAT defaults to a 16-byte command. Some USB bridges require 12.
        kinds = {"NVMe": ("nvme",), "SCSI": ("scsi",), "USB": ("sat", "sat,12")}.get(transport, ("sat",))
        for kind in kinds:
            process = _command(device, kind)
            if _inspect(device) != identity:
                return _empty(device, "unavailable")
            result = _parse(device, transport, process)
            if result["reason"] not in {"unsupported", "incomplete"}:
                return result
        return result
    except subprocess.TimeoutExpired:
        return _empty(device, "timeout", transport)
    except PermissionError:
        return _empty(device, "permission", transport)
    except (ValueError, OSError):
        return _empty(device, "unavailable", transport)
