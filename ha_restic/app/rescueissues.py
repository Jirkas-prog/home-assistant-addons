"""Bounded, read-only Ingress view of the last completed rescue report."""
from __future__ import annotations

import json
import os
from pathlib import Path

import filecopy as fc
import filelayout
from rescuecheck import _IO, _RESCUE, _SKIP, _label, _object, _require, _uint

_UNAVAILABLE = "Rescue report unavailable."
_MAX_LOG = 4 * 1024**2
_MAX_LINES = 20_000
_MAX_GROUPS = 256
_MAX_PATHS = 250
_MAX_PATH_BYTES = 192 * 1024


def _read(tree, rel, limit):
    # Bound the read itself even if an untrusted file grows after stat().
    info = tree.info(rel)
    fc._regular(info, rel)
    start = fc._meta(info)
    _require(info.st_size <= limit)
    with tree.file(rel) as stream:
        _require(fc._meta(os.fstat(stream.fileno())) == start)
        raw = stream.read(limit + 1)
        _require(len(raw) == info.st_size and fc._meta(os.fstat(stream.fileno())) == start)
    _require(fc._meta(tree.info(rel)) == start)
    return raw


def _json(raw):
    _require(0 < len(raw) <= 64 * 1024)
    row = json.loads(raw.decode("utf-8"), object_pairs_hook=_object)
    _require(isinstance(row, dict))
    return row


def _groups(raw, report):
    groups, seen = {}, set()
    remaining, budget = _MAX_PATHS, _MAX_PATH_BYTES
    skipped = report["skipped"]
    _require(skipped <= _MAX_LINES and raw.count(b"\n") == skipped and (not raw or raw.endswith(b"\n")))
    for line in raw[:-1].split(b"\n") if raw else ():
        item = _json(line)
        _require(set(item) == {"source", "path", "reason", "errno"})
        source, path, reason, code = (item[k] for k in ("source", "path", "reason", "errno"))
        _require(filelayout.SOURCE.fullmatch(source))
        if "sources" in report:
            _require(source in report["sources"])
        _label(path, empty=reason in ("open-directory", "list-directory"))
        _require((reason in _IO and _uint(code) and 0 < code <= 4095)
                 or (reason in _SKIP and code is None))
        _require((source, path) not in seen)
        seen.add((source, path))
        group = groups.setdefault((source, reason, code),
                                  dict(source=source, reason=reason, errno=code, count=0, paths=[]))
        _require(len(groups) <= _MAX_GROUPS)
        group["count"] += 1
        # Paths are display labels only. Never resolve a pathname from a log.
        if remaining and budget:
            size = len(json.dumps(path))
            if size <= budget:
                group["paths"].append(path)
                remaining -= 1
                budget -= size
    _require(len(seen) == skipped)
    return dict(ok=True, time=report["time"], skipped=skipped, groups=list(groups.values()),
                truncated=skipped > _MAX_PATHS - remaining)


def _load(view, report):
    target = report["target"]
    _require(view._fingerprint and target not in view._pending_files)
    mounts = view._mounts()
    key = view._read_key(view.key)
    base = view._file_guard(mounts, key)
    # Accept only the exact persisted path underneath this verified repository.
    folder = Path(report["folder"]).name
    _require(_RESCUE.fullmatch(folder))
    rel = f"{filelayout.ROOT}/{filelayout.RECOVERY}/{folder}"
    _require(base == Path(target) / filelayout.ROOT and report["folder"] == str(Path(target) / rel))
    tree = fc._Tree(Path(target))
    tree.local_id = mounts[target]["mount_id"]
    _require(tree.local_id and tree.dev == mounts[target]["dev"])
    saved = _json(_read(tree, rel + "/Vysledek.json", 16 * 1024))
    _require(set(saved) == {"type", "folder", "archive", "archive_sha256", "files", "bytes", "skipped"})
    _require(saved["type"] == "rescue" and filelayout.HEX.fullmatch(saved["archive_sha256"]))
    _require(all(_uint(saved[k]) and _uint(report[k]) and saved[k] == report[k]
                 for k in ("files", "bytes", "skipped")) and saved["files"] > 0)
    _require(saved["folder"] == report["folder"] and saved["archive"] == report["archive"])
    archive = saved["archive"].removeprefix(saved["folder"] + "/")
    _require(archive != saved["archive"] and filelayout.ARCHIVE.fullmatch(archive))
    result = _groups(_read(tree, rel + "/Chyby.jsonl", _MAX_LOG), report)
    view._file_guard(mounts, key)
    return result


def last_issues(control):
    """No client-supplied drive, folder, archive, source, or report identifier."""
    try:
        with control.lock:
            report = control.maintenance.rescue
            _require(isinstance(report, dict))
            target = report["target"]
            engine = control.engine
            _require(report["folder"] in engine.rescues.get(target, ()))
            view = engine._view(target, engine._groups(target)[target])
        result = _load(view, report)
        with control.lock:
            _require(report is control.maintenance.rescue and view._fingerprint == engine._bindings.get(target))
            engine._groups(target)
        return result
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, AttributeError, OverflowError):
        # Raw filesystem errors and invalid JSON can contain private names.
        raise RuntimeError(_UNAVAILABLE) from None
