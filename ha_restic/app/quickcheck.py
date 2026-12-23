"""Small read-only spot checks. Never walk the data tree or hash a whole catalog."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3
import tarfile
import tempfile
import time

import filecopy as fc
import filelayout as layout
import rescuecheck as rescue


_FAILED = "Quick check failed."
_SAMPLES = 2
_SAMPLE_BYTES = 256 * 1024
_ROWS = 8
_PREFIX = 16 * 1024
_MANIFEST = 64 * 1024
_SETS = 32
_ENTRIES = 64


class _Limit(Exception):
    """A budget was exhausted. Never promote an unfinished check to success."""


def _require(ok):
    if not ok:
        raise RuntimeError(_FAILED)


def _json(raw):
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=rescue._object)
    _require(isinstance(obj, dict))
    return obj


class _Quick:
    def __init__(self, base, key, guard, sources, deadline, restore):
        self.base, self.key, self.guard = base, key, guard
        self.sources, self.deadline, self.restore = set(sources), deadline, restore
        # Engine already calls guard() immediately before and after this run.
        # Reopening the disk identity and key for every item adds needless seeks.
        self.next_guard = time.monotonic() + 10
        self.result = dict(status="partial", sets=0, archives=0, samples=0, bytes=0,
                           unfinished=0, skipped=0, missing=0, limited=False)
        self.covered = set()
        self.pools = []

    def tick(self):
        now = time.monotonic()
        if now >= self.deadline:
            raise _Limit
        if now >= self.next_guard:
            _require(self.guard() == self.base)
            now = time.monotonic()
            if now >= self.deadline:
                raise _Limit
            self.next_guard = now + 10

    def entries(self, directory):
        with self.tree.directory(directory) as fd, os.scandir(fd) as entries:
            for i, entry in enumerate(entries):
                self.tick()
                if i >= _ENTRIES:
                    raise _Limit
                yield entry.name

    def metadata(self, rel, limit=_MANIFEST):
        self.tick()
        with self.tree.file(rel) as stream:
            fd = stream.fileno()
            size = os.fstat(fd).st_size
            if size > limit:
                raise _Limit
            raw = os.pread(fd, size, 0)
            _require(len(raw) == size)
            return _json(raw)

    def signed(self, rel, purpose):
        row = self.metadata(rel)
        signature = row.pop("signature")
        _require(hmac.compare_digest(signature, layout._signature(self.key, purpose, row)))
        return row

    def archive(self, rel, expected_size=None):
        self.tick()
        if self.result["archives"] >= _SETS:
            raise _Limit
        with self.tree.file(rel) as stream:
            fd = stream.fileno()
            size = os.fstat(fd).st_size
            _require((expected_size is None or expected_size == size) and size % 512 == 0)
            # TarInfo validates the header checksum without following a PAX header
            # or consuming the (potentially many GiB) contents of the first member.
            entry = tarfile.TarInfo.frombuf(os.pread(fd, 512, 0), "utf-8", "surrogateescape")
            _require(entry.name and (entry.isfile() or entry.type in (tarfile.XHDTYPE, tarfile.XGLTYPE))
                     and 0 <= entry.size <= size - 3 * 512)
        self.result["archives"] += 1

    def shortlist(self, candidates):
        small = [item for item in candidates if 0 < item[1] <= _SAMPLE_BYTES]
        if small:
            self.pools.append(small)
        elif candidates:
            # Even an oversized item has a cheap length to check. Don't read it.
            rel, size, _ = candidates[0]
            self.tick()
            info = self.tree.info(rel)
            fc._regular(info, rel)
            _require(info.st_size == size)
            self.result["limited"] = True

    def rescue_set(self, folder, required):
        self.tick()
        marker = folder + "/Vysledek.json"
        if not self.tree.exists(marker):
            _require(not required)
            self.result["unfinished"] += 1
            return
        report = self.metadata(marker, 4096)
        root = str(self.base / folder)
        _require(report["folder"] == root and report["type"] == "rescue"
                 and all(rescue._uint(report[k]) for k in ("files", "bytes", "skipped"))
                 and report["files"] and layout.HEX.fullmatch(report["archive_sha256"]))
        archive = report["archive"].removeprefix(root + "/")
        _require(layout.ARCHIVE.fullmatch(archive) and report["archive"] == root + "/" + archive)
        self.archive(folder + "/" + archive)
        errors = self.tree.info(folder + "/Chyby.jsonl")
        fc._regular(errors, folder)
        _require(bool(errors.st_size) == bool(report["skipped"]))

        self.tick()
        with self.tree.file(folder + "/Soubory.jsonl") as stream:
            fd = stream.fileno()
            size = os.fstat(fd).st_size
            raw = os.pread(fd, min(size, _PREFIX), 0)
            _require(size and len(raw) == min(size, _PREFIX))
        # A partial final line is not evidence of corruption when we stopped
        # at the read limit. On a tiny complete report, check the exact totals.
        lines = raw.split(b"\n", _ROWS)
        tail = lines.pop()
        complete = size == len(raw) and not tail
        if size == len(raw) and len(lines) < _ROWS:
            _require(not tail)
        seen, candidates = set(), []
        for line in lines:
            row = _json(line)
            source, path = row["source"], row["path"]
            _require(layout.SOURCE.fullmatch(source) and type(row["mtime_ns"]) is int
                     and rescue._uint(row["bytes"]) and layout.HEX.fullmatch(row["sha256"]))
            for part in path.split("/"):
                fc._safe_name(part)
            rel = folder + "/Data" + source + "/" + path
            _require(rel not in seen)
            seen.add(rel)
            candidates.append((rel, row["bytes"], row["sha256"]))
            self.covered.add(source)
        total = sum(item[1] for item in candidates)
        _require(total <= report["bytes"] and len(lines) <= report["files"])
        if complete:
            _require((len(lines), total) == (report["files"], report["bytes"]))
        else:
            _require(len(lines) < report["files"])
            # The prefix may only cover the first of several drives. A rescue
            # creates a dedicated data directory for every physical source.
            for source in self.sources - self.covered - layout.LOCAL_NAMES.keys():
                self.tick()
                try:
                    with self.tree.directory(folder + "/Data" + source):
                        self.covered.add(source)
                except FileNotFoundError:
                    pass
        self.shortlist(candidates)
        if not lines:
            self.result["limited"] = True
        self.result["skipped"] += report["skipped"]
        self.result["sets"] += 1

    def rescues(self, expected):
        seen = set()
        for absolute in expected:
            self.tick()
            name = Path(absolute).name
            folder = layout.RECOVERY + "/" + name
            _require(rescue._RESCUE.fullmatch(name) and absolute == str(self.base / folder))
            if name not in seen:
                self.rescue_set(folder, True)
                seen.add(name)
        for name in self.entries(layout.RECOVERY):
            if name not in seen and rescue._RESCUE.fullmatch(name):
                self.rescue_set(layout.RECOVERY + "/" + name, False)

    def current(self, source, folder, ids):
        self.tick()
        with self.tree.directory(folder):
            pass
        if not self.tree.exists(folder + "/Katalog/stav.json"):
            _require(not ids and not self.tree.exists(folder + "/Aktualni"))
            return
        reader = fc.FileCopy(self.base / folder, Path(source), self.tick, None, self.key)
        state = reader._state()  # Signed pointer only. _open() hashes the entire database.
        _require(state)
        if state["work"] or state["retirement"]:
            self.result["unfinished"] += 1
            return  # Do not recover, roll back or sample partially moved data.
        ref = state["active"]
        if not ref:
            _require(not ids)
            return
        _require(ids and fc._RUN.fullmatch(ref["token"]) and layout.HEX.fullmatch(ref["digest"]))
        rel = folder + "/Katalog/" + ref["token"] + ".sqlite"
        fc._regular(self.tree.info(rel), rel)
        self.tick()
        with fc._db(self.base / rel) as db:  # mode=ro&immutable=1
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, _MANIFEST)
            db.set_progress_handler(lambda: 1, 10_000)
            runs = {r[0] for r in db.execute("SELECT id FROM runs LIMIT ?", (_SETS + 1,))}
            _require(runs == ids)
            # LIMIT must apply before filtering directories/large files. A
            # WHERE size<=... filter could walk all 700k entries finding none.
            rows = db.execute("""SELECT path,kind,size,digest,location
                FROM versions INDEXED BY live WHERE end IS NULL ORDER BY path LIMIT ?""", (_ROWS,))
            candidates = []
            for path, kind, size, digest, location in rows:
                self.tick()
                _require(kind in (0, 1) and location is None)
                if kind:
                    _require(rescue._uint(size) and layout.HEX.fullmatch(digest))
                    for part in path.split("/"):
                        fc._safe_name(part)
                    candidates.append((folder + "/Aktualni/" + path, size, digest))
        with self.tree.directory(folder + "/Aktualni"):
            pass
        self.covered.add(source)
        self.shortlist(candidates)

    def normal(self):
        directory = layout.RECOVERY + "/" + layout.CATALOG
        data = self.signed(layout.RECOVERY + "/" + layout.IDENTITY, "identity")
        ids, archives = {}, set()
        pending = False
        for name in self.entries(directory):
            if not name.endswith(".json"):
                continue
            row = self.signed(directory + "/" + name, data["repository"])
            retiring = row.pop("retiring", False)
            _require(type(retiring) is bool and name == row["id"] + ".json")
            if len(row["sources"]) > _ENTRIES:
                raise _Limit
            layout._validate(self.base, data, row, verify_archives=False)
            if retiring:
                pending = True
                self.result["unfinished"] += 1
                continue
            _require(row["archive"] not in archives)
            archives.add(row["archive"])
            self.archive(row["archive"], row["size"])
            for source in row["sources"]:
                ids.setdefault(source, set()).add(row["id"])
            self.result["sets"] += 1
        if pending:
            return  # Retention may have deleted the run from only some catalogs.
        for i, source in enumerate(ids.keys() | (self.sources & data["sources"].keys())):
            if i >= _ENTRIES:
                raise _Limit
            self.current(source, data["sources"][source]["folder"], ids.get(source, set()))

    def sample(self):
        if self.restore:
            rng = secrets.SystemRandom()
            rng.shuffle(self.pools)
            for pool in self.pools:
                rng.shuffle(pool)
        # Prefer different sources/sets before taking a second item from one.
        selected = [pool[0] for pool in self.pools]
        if len(selected) == 1:
            selected = self.pools[0]
        for rel, size, expected in selected[:_SAMPLES]:
            self.tick()
            with self.tree.file(rel) as stream:
                fd = stream.fileno()
                before = fc._meta(os.fstat(fd))
                _require(before[1] == size)
                data = os.pread(fd, size, 0)
                _require(len(data) == size and before == fc._meta(os.fstat(fd)))
            if self.restore:
                self.tick()
                with tempfile.TemporaryFile(dir="/tmp", buffering=0) as scratch:
                    _require(os.fstat(scratch.fileno()).st_nlink == 0 and scratch.write(data) == size)
                    scratch.seek(0)
                    data = scratch.read(size)
            _require(len(data) == size and hashlib.sha256(data).hexdigest() == expected)
            self.result["samples"] += 1
            self.result["bytes"] += size

    def run(self, expected):
        try:
            self.tick()
            self.tree = fc._Tree(self.base)
            self.tick()
            if len(self.sources) > _ENTRIES or len(expected) > _SETS:
                raise _Limit
            if self.sources:
                layout._sources(list(self.sources))
            self.rescues(expected)
            self.normal()
            self.result["missing"] = len(self.sources - self.covered)
            self.sample()
            self.tick()
        except _Limit:
            self.result["limited"] = True
        if self.result["sets"] and not self.result["samples"]:
            self.result["limited"] = True
        if self.result["sets"] and not any(self.result[k] for k in ("unfinished", "skipped", "missing", "limited")):
            self.result["status"] = "ok"
        return self.result


def run(base, key, guard, sources, expected, deadline, *, restore=False):
    """Check one already opened target. 'ok' applies only to the bounded spot check."""
    try:
        return _Quick(base, key, guard, sources, deadline, restore).run(expected)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError, IndexError,
            OverflowError, RecursionError, tarfile.TarError, sqlite3.Error):
        raise RuntimeError(_FAILED) from None
