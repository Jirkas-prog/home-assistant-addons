"""Version 1 of the ordinary-file layout. No operation owns a sibling repository."""
from __future__ import annotations

from datetime import datetime
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import stat
import tempfile

import direct
import storage

ROOT = "Zalohy"
HA = "Home_Assistant"
RECOVERY = "Obnova"
CATALOG = "Katalog"
IDENTITY = "identita.json"
SOURCE = re.compile(r"/(?:media|share)(?:/[A-Za-z0-9_-]{1,255})?")
LOCAL_NAMES = {"/media": "HA_Media", "/share": "HA_Share"}
HEX = re.compile(r"[0-9a-f]{64}")
GENERATION = re.compile(r"[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}")
ARCHIVE = re.compile(r"Home_Assistant/ha-[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}\.tar")
RESERVED = {name.casefold() for name in (ROOT, HA, RECOVERY, "ResticBackup", "CON", "PRN", "AUX", "NUL")}
FIELDS = {"id", "format", "time", "source", "sources", "folders", "snapshot", "archive",
          "sha256", "size", "bytes", "files"}
LIMIT = 1024 * 1024
_DISK_KEY = object()

GUIDE = """Obnova souborů a Home Assistantu

Data i klíč jsou na tomto disku čitelné. Uložte disk na bezpečném místě.
Jednotlivé soubory zkopírujte ze složky Aktualni příslušného zdroje.
Starší verze a smazané soubory najdete v datovaných složkách Historie.
Pro obnovu celého stavu ke zvolenému dni použijte průvodce v doplňku.
Zvolte ověřenou zálohu a prázdný cílový disk. Obnovené soubory zkontrolujte.
Nepřesouvejte soubory uvnitř zálohy. Historie a katalogy patří k sobě.

Po výměně systémového disku nainstalujte Home Assistant OS. Při prvním
spuštění nahrajte odpovídající archiv .tar ze složky Home_Assistant.
Poté připojte datové disky a v doplňku ověřte přiřazení zdrojů a cíle.
Uchovejte Obnova/recovery.key i na jiném bezpečném místě.

File and Home Assistant recovery

Anyone with access to this disk can read the files and key. Keep it secure.
Copy individual files from the source's Aktualni folder. Dated folders under
Historie contain previous versions and deleted files. For an entire point in
time, use the app's restore wizard. Choose a verified backup and an empty
destination disk, then check the restored files. Keep the catalogs, history
and current files together. Do not move files within the backup.

After replacing the system disk, install Home Assistant OS. During onboarding
upload the matching .tar from Home_Assistant. Reconnect your data drives and
check the app's source and target assignments. Keep a separate, secure copy
of Obnova/recovery.key.
"""


def key_path(target: Path) -> Path:
    return target / ROOT / RECOVERY / "recovery.key"


def _target(target):
    if (any(part.rstrip(" .").casefold() == "resticbackup" or part == ".." for part in target.parts)
            or not stat.S_ISDIR(target.lstat().st_mode) or target.resolve() != target.absolute()):
        raise RuntimeError("Unsafe file backup destination.")
    return target.stat()


def _validate_key(key, fingerprint=None):
    if not isinstance(key, bytes) or not re.fullmatch(rb"[0-9a-f]{64}\n", key):
        raise RuntimeError("Invalid recovery key.")
    if fingerprint is not None and (not isinstance(fingerprint, str) or not HEX.fullmatch(fingerprint)):
        raise RuntimeError("Invalid backup identity.")


def _signature(key, purpose, data):
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hmac.new(key, b"files-v1\0" + purpose.encode() + b"\0" + payload, hashlib.sha256).hexdigest()


def _write(path, key, purpose, data, *, new=False):
    signed = dict(data, signature=_signature(key, purpose, data))
    encoded = (json.dumps(signed, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if len(encoded) > LIMIT:
        raise RuntimeError("File backup catalog entry is too large.")
    if not new:
        storage.atomic(path, encoded)
        return
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".pending-") as directory:
        staged = Path(directory) / path.name
        storage.atomic(staged, encoded)
        direct.publish(staged, path)


def _read(path, key, purpose):
    data = storage.read_json(path, limit=LIMIT)
    signed = data.pop("signature", None) if isinstance(data, dict) else None
    if (not isinstance(signed, str) or not HEX.fullmatch(signed)
            or not hmac.compare_digest(signed, _signature(key, purpose, data))):
        raise RuntimeError("Invalid file backup signature. Automatic removal blocked.")
    return data


def _sources(sources):
    if (not isinstance(sources, list) or not sources
            or not all(isinstance(s, str) and SOURCE.fullmatch(s) for s in sources)
            or len(set(sources)) != len(sources)):
        raise RuntimeError("Invalid file backup sources.")


def _source_id(source):
    # A replacement volume can take over the same source path and its history.
    return hashlib.sha256(source.encode()).hexdigest()


def _reserved(name):
    return name.casefold() in RESERVED or re.fullmatch(r"(?:COM|LPT)[1-9]", name, re.I)


def _layout(base, key, fingerprint=None):
    if key is not _DISK_KEY:
        _validate_key(key, fingerprint)
    if base.name != ROOT:
        raise RuntimeError("Unsafe file backup destination.")
    _target(base.parent)
    storage.subdir(base.parent, ROOT, create=False)
    recovery = storage.subdir(base, RECOVERY, create=False)
    storage.subdir(recovery, CATALOG, create=False)
    storage.subdir(base, HA, create=False)
    storage.regular(recovery / "Postup.txt")
    saved = storage.regular(key_path(base.parent))
    if saved.stat().st_size != 65:
        raise RuntimeError("Invalid recovery key file.")
    disk_key = saved.read_bytes()
    _validate_key(disk_key)
    if key is not _DISK_KEY and not hmac.compare_digest(disk_key, key):
        raise RuntimeError("Wrong backup disk or key. No operation was performed.")
    data = _read(recovery / IDENTITY, disk_key, "identity")
    if (set(data) != {"version", "repository", "sources"} or type(data["version"]) is not int
            or data["version"] != 1 or not isinstance(data["sources"], dict)
            or not isinstance(data["repository"], str) or not HEX.fullmatch(data["repository"])
            or fingerprint is not None and fingerprint != data["repository"]):
        raise RuntimeError("The configured file backup identity has changed.")
    used = set()
    for source, item in data["sources"].items():
        name = item.get("folder") if isinstance(item, dict) else None
        if (not SOURCE.fullmatch(source) or not isinstance(name, str)
                or not re.fullmatch(r"[a-zA-Z0-9_-]{1,255}", name) or _reserved(name)
                or item != {"id": _source_id(source), "folder": name} or name.casefold() in used):
            raise RuntimeError("Invalid file backup folder mapping.")
        used.add(name.casefold())
    return data


def identity(target: Path) -> str:
    return _layout(target / ROOT, _DISK_KEY)["repository"]


def open_layout(target: Path, key: bytes, fingerprint: str | None = None) -> Path:
    base = target / ROOT
    _layout(base, key, fingerprint)
    return base


def initialize(target: Path, key: bytes, fingerprint: str | None = None) -> str:
    """Publish a complete new tree once, or verify an existing one without changing it."""
    _validate_key(key, fingerprint)
    before = _target(target)
    base = target / ROOT
    if os.path.lexists(base):
        return _layout(base, key, fingerprint)["repository"]
    fingerprint = fingerprint or secrets.token_hex(32)
    with tempfile.TemporaryDirectory(dir=target, prefix=".zalohy-") as directory:
        stage = Path(directory)
        storage.subdir(stage, HA)
        recovery = storage.subdir(stage, RECOVERY)
        storage.subdir(recovery, CATALOG)
        storage.atomic(recovery / "recovery.key", key)
        storage.atomic(recovery / "Postup.txt", GUIDE.encode("utf-8"))
        _write(recovery / IDENTITY, key, "identity", dict(version=1, repository=fingerprint, sources={}))
        storage.sync_dir(stage)
        if not os.path.samestat(before, _target(target)):
            raise RuntimeError("Backup drive changed during setup.")
        direct.publish(stage, base)
    open_layout(target, key, fingerprint)
    return fingerprint


def folders(base: Path, key: bytes, sources: list[str], *, create=False) -> dict[str, str]:
    _sources(sources)
    data = _layout(base, key)
    known = data["sources"]
    used = {item["folder"].casefold() for item in known.values()}
    new = []
    for source in sorted(sources):
        if source in known:
            storage.subdir(base, known[source]["folder"], create=False)
            continue
        if not create:
            raise RuntimeError("Source is missing from the file backup catalog.")
        name = LOCAL_NAMES.get(source, source.rsplit("/", 1)[-1])
        sid = _source_id(source)
        if _reserved(name) or name.casefold() in used:
            name = name[:230] + "_" + sid[:16]
        if name.casefold() in used or os.path.lexists(base / name):
            raise RuntimeError("The file backup folder already exists. Nothing was replaced.")
        new.append(base / name)
        used.add(name.casefold())
        known[source] = dict(id=sid, folder=name)
    if new:
        for folder in new:
            folder.mkdir(mode=0o700)
        storage.sync_dir(base)
        _write(base / RECOVERY / IDENTITY, key, "identity", data)
    return {source: known[source]["folder"] for source in sources}


def _validate(base, data, row, *, retiring=False, verify_archives=True):
    if not isinstance(row, dict) or set(row) != FIELDS:
        raise RuntimeError("Invalid file backup manifest.")
    _sources(row["sources"])
    if (row["format"] != "files" or not isinstance(row["id"], str) or not GENERATION.fullmatch(row["id"])
            or row["snapshot"] != row["id"] or row["sources"][0] != row["source"]
            or not isinstance(row["sha256"], str) or not HEX.fullmatch(row["sha256"])
            or not isinstance(row["archive"], str) or not ARCHIVE.fullmatch(row["archive"])
            or not all(type(row[k]) is int and row[k] >= 0 for k in ("bytes", "files", "size"))
            or row["size"] == 0 or not isinstance(row["time"], str)
            or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:\+00:00|Z)", row["time"])):
        raise RuntimeError("Invalid file backup manifest.")
    datetime.fromisoformat(row["time"].replace("Z", "+00:00"))
    if (not all(s in data["sources"] for s in row["sources"])
            or row["folders"] != {s: data["sources"][s]["folder"] for s in row["sources"]}):
        raise RuntimeError("Invalid file backup folder mapping.")
    for name in row["folders"].values():
        storage.subdir(base, name, create=False)
    archive = base / row["archive"]
    if verify_archives and (not retiring or os.path.lexists(archive)):
        if storage.regular(archive).stat().st_size != row["size"]:
            raise RuntimeError("Missing or truncated Home Assistant archive.")


def _catalog(base, key, data, issues=None, *, verify_archives=True):
    active, pending, archives = [], [], set()
    # glob() can suppress directory read errors, making history look empty.
    for path in (base / RECOVERY / CATALOG).iterdir():
        if not path.name.endswith(".json"):
            continue
        try:
            row = _read(path, key, data["repository"])
            retiring = row.pop("retiring", False)
            _validate(base, data, row, retiring=retiring, verify_archives=verify_archives)
            if type(retiring) is not bool or path.name != row["id"] + ".json":
                raise RuntimeError("Invalid file backup manifest.")
        except (ValueError, KeyError, TypeError, OSError, RuntimeError) as error:
            if issues is None:
                raise
            issues.append(f"{path.name}: {error}")
            continue
        if row["archive"] in archives:
            raise RuntimeError("Duplicate backup references. Automatic removal blocked.")
        archives.add(row["archive"])
        (pending if retiring else active).append(row)
    active.sort(key=lambda r: (datetime.fromisoformat(r["time"].replace("Z", "+00:00")), r["id"]), reverse=True)
    return active, pending


def records(base: Path, key: bytes, *, issues=None, verify_archives=True) -> list[dict]:
    """Recover file-copy transactions using all signed commits, even if a .tar was lost.

    Only the restore reader skips archive checks, after selecting a healthy pair.
    Backup, commit and retention always require intact archive references.
    """
    return _catalog(base, key, _layout(base, key), issues, verify_archives=verify_archives)[0]


def retiring(base: Path, key: bytes) -> list[dict]:
    return _catalog(base, key, _layout(base, key))[1]


def commit(base: Path, key: bytes, row: dict):
    data = _layout(base, key)
    _validate(base, data, row)
    active, pending = _catalog(base, key, data)
    if any(r["id"] == row["id"] or r["archive"] == row["archive"] for r in active + pending):
        raise RuntimeError("Duplicate backup references. Automatic removal blocked.")
    _write(base / RECOVERY / CATALOG / (row["id"] + ".json"), key, data["repository"], row, new=True)


def retire(base: Path, key: bytes, row: dict):
    """Sign the change of state. Renaming a live record cannot authorize deletion."""
    data = _layout(base, key)
    _validate(base, data, row)
    if row not in _catalog(base, key, data)[0]:
        raise RuntimeError("File backup changed before retention.")
    _write(base / RECOVERY / CATALOG / (row["id"] + ".json"), key, data["repository"], dict(row, retiring=True))


def finish_retire(base: Path, key: bytes, row: dict):
    if row not in retiring(base, key):
        raise RuntimeError("File backup changed before retention.")
    path = base / RECOVERY / CATALOG / (row["id"] + ".json")
    path.unlink()
    storage.sync_dir(path.parent)
