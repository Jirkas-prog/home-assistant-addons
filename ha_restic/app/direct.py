"""Prove a Supervisor Backup mount and the app's local Share are the same disk.

The owner registers the nested CIFS location in Home Assistant. This module
never receives the SMB password, mounts a disk, or changes the default location.
"""
from __future__ import annotations

import ctypes
import errno
import ipaddress
import os
from pathlib import Path
import re
import secrets
import shutil

from storage import subdir, sync_dir

PENDING = "Finish direct archive setup before backing up."
UNAVAILABLE = "The external archive location is unavailable or points to another folder."
BUSY = "A previous archive is still in the export folder. Check it before retrying."
FULL = "Insufficient space on the external archive disk."
ADDRESS = "Cannot determine the local Home Assistant address."
DISK = "Direct archive disk is unavailable."
INVALID = "Invalid direct archive settings."
ROUTE = re.compile(r"ResticHA_[a-f0-9]{16}")
TARGET = re.compile(r"/share/[A-Za-z0-9_-]+")
MODES = ("pending", "direct")


def addresses(api):
    result = []
    for adapter in api("/network/info")["interfaces"]:
        state = adapter.get("state")
        if not isinstance(state, dict):
            state = adapter
        if not state.get("connected"):
            continue
        v4 = state.get("ipv4") or {}
        for address in v4.get("address") or v4.get("addresses") or []:
            ip = ipaddress.ip_interface(address).ip
            if (ip.version == 4 and not ip.is_loopback and not ip.is_unspecified
                    and not ip.is_link_local and not ip.is_multicast):
                result.append((not adapter.get("primary", False), str(ip)))
    return [ip for _, ip in sorted(result)]


def validate(target, route):
    if (not isinstance(target, str) or not TARGET.fullmatch(target)
            or not isinstance(route, dict) or set(route) != {"mode", "location", "server", "repository"}
            or route["mode"] not in MODES or not isinstance(route["location"], str)
            or not ROUTE.fullmatch(route["location"]) or not isinstance(route["repository"], str)
            or not re.fullmatch(r"[a-f0-9]{64}", route["repository"])
            or not isinstance(route["server"], str)):
        raise ValueError(INVALID)
    ipaddress.IPv4Address(route["server"])


def public(target, route):
    if route is None:
        return dict(mode="local", location="", share="", server="", error="")
    validate(target, route)
    return dict(mode=route["mode"], location=route["location"], server=route["server"],
                share=target.lstrip("/") + "/" + route["location"], error="")


def _require_share(target, mounts):
    if not any(m.get("name") == target.name and m.get("type") == "disk"
               and m.get("usage") == "share" and m.get("state") == "active"
               and m.get("read_only") is False for m in mounts):
        raise RuntimeError(DISK)


def prepare(api, target, fingerprint, previous):
    if not TARGET.fullmatch(str(target)):
        raise ValueError(INVALID)
    mounts = api("/mounts")["mounts"]
    _require_share(target, mounts)
    try:
        server = addresses(api)[0]
    except (ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError) as error:
        raise RuntimeError(ADDRESS) from error
    if previous:
        validate(str(target), previous)
        if previous["repository"] != fingerprint:
            raise RuntimeError(DISK)
        location = previous["location"]
        subdir(target, location, create=False)
    else:
        location = "ResticHA_" + secrets.token_hex(8)
        if any(m.get("name", "").casefold() == location.casefold() for m in mounts):
            raise RuntimeError(INVALID)
        (target / location).mkdir(mode=0o700, exist_ok=False)
        sync_dir(target)
    return dict(mode="pending", location=location, server=server, repository=fingerprint)


def _registered(api, target, route):
    info = public(str(target), route)
    mounts = api("/mounts")["mounts"]
    _require_share(target, mounts)
    options = [m for m in mounts if m.get("name") == info["location"]]
    if len(options) != 1:
        raise RuntimeError(UNAVAILABLE)
    m = options[0]
    if (m.get("usage") != "backup" or m.get("type") != "cifs" or m.get("read_only") is not False
            or m.get("server") != info["server"] or info["server"] not in addresses(api)
            or m.get("port") not in (None, 445)
            or m.get("share", "").strip("/").split("/", 1)[0].casefold() != "share"
            or m.get("share", "").strip("/").partition("/")[2] != info["share"].partition("/")[2]
            # Supervisor caches mount states. A dormant CIFS automount must
            # still pass the live challenge before it can receive an archive.
            or m.get("state") not in ("active", "activating", "inactive")):
        raise RuntimeError(UNAVAILABLE)
    return subdir(target, info["location"], create=False)


def _probe(api, folder):
    # A configured share name and reported free bytes do not prove identity.
    # Require a fresh, unique directory to be visible *through Supervisor*.
    name = "Check_" + secrets.token_hex(16)
    marker = folder / name
    marker.mkdir(mode=0o700)
    try:
        path = marker / "probe"
        probe = path.open("xb")
        try:
            with probe:
                probe.write(secrets.token_bytes(1024))
                probe.flush()
                os.fsync(probe.fileno())
            usage = api(f"/host/disks/{folder.name}/usage?max_depth=2")
            if (usage.get("id") != folder.name or not any(
                    c.get("id") == name and c.get("used_bytes") == 1024
                    for c in usage.get("children", []))):
                raise RuntimeError(UNAVAILABLE)
        finally:
            path.unlink()
    finally:
        marker.rmdir()


def verify(api, target, route, fingerprint):
    try:
        if route["repository"] != fingerprint:
            raise RuntimeError(DISK)
        folder = _registered(api, target, route)
        if any(p.suffix.casefold() in (".tar", ".part") for p in folder.iterdir()):
            raise RuntimeError(BUSY)
        before = folder.stat()
        _probe(api, folder)
        if not os.path.samestat(before, _registered(api, target, route).stat()):
            raise RuntimeError(UNAVAILABLE)
        return folder
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, AttributeError) as error:
        if str(error) in (BUSY, DISK, UNAVAILABLE):
            raise
        raise RuntimeError(UNAVAILABLE) from error


def check_capacity(system, folder, reserve):
    # Conservatively budget for the occupied local volume and archive overhead.
    # We never prune a previous generation to make an unverified export fit.
    system_usage = shutil.disk_usage(system)
    used = system_usage.total - system_usage.free
    if type(used) is not int or used <= 0:
        raise RuntimeError(UNAVAILABLE)
    budget = used + used // 20 + 16 * 1024**2
    if shutil.disk_usage(folder).free < reserve + budget:
        raise RuntimeError(FULL)
    return budget


def publish(source: Path, destination: Path):
    """Atomic no-clobber rename on the same filesystem. No copy fallback."""
    if os.name == "nt":
        source.rename(destination)  # Windows already refuses existing destinations
        return
    libc = ctypes.CDLL(None, use_errno=True)
    rename = getattr(libc, "renameat2", None)
    if rename is None:
        raise OSError(errno.ENOTSUP, "No safe archive rename on this platform")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))
    sync_dir(destination.parent)
    sync_dir(source.parent)
