"""Read-only checks of completed salvage sets, independent of backup retention."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import tempfile
import time

import filecopy as fc
from filelayout import ARCHIVE, HEX, SOURCE

_RESCUE = re.compile(r"Zachrana-[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{6}-[a-f0-9]{8}")
_EXTRA = re.compile(r"Doplnene-[0-9]{8}-[0-9]{6}-[a-f0-9]{8}")
_GENERATED = re.compile(r"Soubor-[0-9]{8}\.[a-zA-Z0-9]{1,10}")
_RECOVERABLE = {"unsupported-name", "name-collision", "changed", "recheck"}
_IO = {"open-directory", "list-directory", "stat", "open", "read", "recheck"}
_SKIP = {"unsupported-name", "name-collision", "nested-mount", "link-or-special-file", "changed"}
_INVALID = "Invalid rescue report."
_FAILED = "Rescue file verification failed."
_MISSING = "Expected rescue copy is missing or incomplete."
_SPACE = "Not enough temporary space for a test restore."
_LIMIT = 1024**2


class _Invalid(RuntimeError):
    pass


def _require(ok, message=_INVALID):
    if not ok:
        raise _Invalid(message)


def _uint(number):
    return type(number) is int and number >= 0


def _object(pairs):
    row = dict(pairs)
    _require(len(row) == len(pairs))
    return row


def _label(path, *, empty=False):
    # Original NTFS names are opaque labels. Backslashes and colons in them
    # are not filesystem separators and are never passed to an open call.
    _require(isinstance(path, str) and "\0" not in path)
    _require((empty and not path) or all(part not in ("", ".", "..") for part in path.split("/")))


def _identifier(source, path):
    # Bound memory for large logs without keeping hundreds of thousands of names.
    return hashlib.sha256((source + "\0" + path).encode("utf-8", "surrogatepass")).digest()


def _owner(roots, path):
    _label(path)
    sources = set()
    while path:
        sources.update(roots.get(path, ()))
        path = path.rpartition("/")[0]
    _require(len(sources) == 1)
    return next(iter(sources))


class _Check:
    def __init__(self, base, guard, log, sample, progress=None):
        self.tree = fc._Tree(base)
        self.guard, self.log, self.sample = guard, log, sample
        self.progress = progress
        self.result = dict(files=0, bytes=0, copies=0, sources=set(), folders=set())
        self.choices = {}
        self.seen = {}
        self.deadline = 0

    def tick(self, force=False):
        now = time.monotonic()
        if force or now >= self.deadline:
            self.guard()
            self.deadline = now + 1

    def directories(self, parent, pattern):
        with self.tree.directory(parent) as fd, os.scandir(fd) as entries:
            for entry in entries:
                self.tick()
                if not pattern.fullmatch(entry.name):
                    continue
                folder = parent + "/" + entry.name
                with self.tree.directory(folder):
                    if self.tree.exists(folder + "/Vysledek.json"):
                        yield folder

    def rows(self, rel, checksum=None):
        """Read bounded JSON lines and validate the same inode through EOF."""
        digest = hashlib.sha256() if checksum else None
        with self.tree.file(rel) as stream:
            start = fc._meta(os.fstat(stream.fileno()))
            while raw := stream.readline(_LIMIT + 1):
                self.tick()
                _require(len(raw) <= _LIMIT)
                if digest:
                    digest.update(raw)
                row = json.loads(raw.decode("utf-8"), object_pairs_hook=_object)
                _require(isinstance(row, dict))
                yield row
            _require(stream.tell() == start[1] and fc._meta(os.fstat(stream.fileno())) == start)
        _require(fc._meta(self.tree.info(rel)) == start)
        if digest:
            _require(digest.hexdigest() == checksum)

    def report(self, folder, extra=False, *, planning=False):
        row, = self.rows(folder + "/Vysledek.json")
        keys = {"files", "bytes", "skipped"}
        _require(all(_uint(row[k]) for k in keys))
        if extra:
            _require(set(row) == keys | {"mapping_sha256"} and HEX.fullmatch(row["mapping_sha256"]))
        else:
            _require(set(row) == keys | {"folder", "archive", "type", "archive_sha256"})
            _require(row["type"] == "rescue" and row["files"] > 0 and HEX.fullmatch(row["archive_sha256"]))
            absolute = str(self.tree.path / folder)
            _require(row["folder"] == absolute and row["archive"].startswith(absolute + "/"))
            rel = row["archive"][len(absolute) + 1:]
            _require(ARCHIVE.fullmatch(rel))
            archive = folder + "/" + rel
            info = self.tree.info(archive)
            fc._regular(info, archive)
            _require(info.st_size > 0, _FAILED)
            if planning:
                # Count the archive itself as one file. This is only an estimate,
                # the regular pass still checks all metadata and hashes.
                return dict(bytes=row["bytes"] + info.st_size, files=row["files"] + 1)
            if not self.sample:
                self.read(archive, info.st_size, row["archive_sha256"])
        return row

    def read(self, rel, size, expected, scratch=None):
        with self.tree.file(rel) as stream:
            before = fc._meta(os.fstat(stream.fileno()))
            _require(before[1] == size, _FAILED)
            if scratch is None:
                actual = fc._digest(stream, self.tick, progress=self.progress)
            else:
                while data := stream.read(fc._BLOCK):
                    self.tick()
                    _require(scratch.tell() + len(data) <= size, _FAILED)
                    scratch.write(data)
                scratch.flush()
                scratch.seek(0)
                actual = fc._digest(scratch, self.tick)
                _require(scratch.tell() == size, _FAILED)
            _require(actual == expected and stream.tell() == size, _FAILED)
            _require(fc._meta(os.fstat(stream.fileno())) == before, _FAILED)
        if self.progress:
            self.progress.complete()

    def payload(self, source, rel, row):
        size, expected = row["bytes"], row["sha256"]
        _require(_uint(size) and HEX.fullmatch(expected))
        self.result["sources"].add(source)
        if not self.sample:
            self.read(rel, size, expected)
            self.result["files"] += 1
            self.result["bytes"] += size
        elif 0 < size <= self.limit:
            # One uniform reservoir per source across primary and extra files,
            # even if the drive has been rescued several times.
            choices = self.choices.setdefault(source, [])
            count = self.seen[source] = self.seen.get(source, 0) + 1
            if count <= fc._SAMPLE_COUNT:
                choices.append((rel, size, expected))
            else:
                slot = secrets.randbelow(count)
                if slot < fc._SAMPLE_COUNT:
                    choices[slot] = (rel, size, expected)
        return size

    def restore(self):
        for source in self.result["sources"]:
            choices = self.choices.get(source)
            _require(choices, "No nonempty file fits the test restore limit.")
            for rel, size, expected in choices:
                self.tick(True)
                _require(shutil.disk_usage(fc._SAMPLE_DIR).free >= size + fc._SAMPLE_RESERVE, _SPACE)
                with tempfile.TemporaryFile(dir=fc._SAMPLE_DIR, buffering=0) as target:
                    _require(os.fstat(target.fileno()).st_nlink == 0, "Unsafe test restore workspace.")
                    self.read(rel, size, expected, target)
                self.result["files"] += 1
                self.result["bytes"] += size

    def extra(self, folder, roots):
        report = self.report(folder, extra=True)
        files = total = skipped = 0
        paths, names = set(), set()
        for row in self.rows(folder + "/Mapovani.jsonl", report["mapping_sha256"]):
            _require(set(row) == {"path", "file", "bytes", "sha256"})
            source = _owner(roots, row["path"])
            name = row["file"]
            _require(_GENERATED.fullmatch(name) and name.casefold() not in names)
            _require(row["path"] not in paths)
            paths.add(row["path"])
            names.add(name.casefold())
            total += self.payload(source, folder + "/" + name, row)
            files += 1
        for row in self.rows(folder + "/Chyby.jsonl"):
            _require(set(row) == {"path", "errno"} and _uint(row["errno"]) and row["errno"])
            _owner(roots, row["path"])
            _require(row["path"] not in paths)
            paths.add(row["path"])
            skipped += 1
        _require((files, total, skipped) == (report["files"], report["bytes"], report["skipped"]))

    def primary(self, folder):
        report = self.report(folder)
        files = total = skipped = 0
        roots, paths = {}, set()
        for row in self.rows(folder + "/Chyby.jsonl"):
            _require(set(row) == {"source", "path", "reason", "errno"})
            source, path, reason = row["source"], row["path"], row["reason"]
            _require(SOURCE.fullmatch(source))
            _label(path, empty=reason in ("open-directory", "list-directory"))
            _require((reason in _IO and _uint(row["errno"]) and row["errno"] > 0)
                     or (reason in _SKIP and row["errno"] is None))
            identity = _identifier(source, path)
            _require(identity not in paths)
            paths.add(identity)
            if reason in _RECOVERABLE:
                roots.setdefault(path, set()).add(source)
            skipped += 1
        for row in self.rows(folder + "/Soubory.jsonl"):
            _require(set(row) == {"source", "path", "bytes", "mtime_ns", "sha256"})
            source, path = row["source"], row["path"]
            _require(SOURCE.fullmatch(source) and type(row["mtime_ns"]) is int)
            _label(path)
            for part in path.split("/"):
                fc._safe_name(part)
            identity = _identifier(source, path)
            _require(identity not in paths)
            paths.add(identity)
            total += self.payload(source, folder + "/Data" + source + "/" + path, row)
            files += 1
        _require((files, total, skipped) == (report["files"], report["bytes"], report["skipped"]))
        del paths
        for sub in self.directories(folder, _EXTRA):
            self.extra(sub, roots)
        self.result["folders"].add(report["folder"])
        self.result["copies"] += 1

    def run(self, expected, other):
        self.tick(True)
        folders = list(self.directories("Obnova", _RESCUE))
        if expected is not None:
            _require(any(expected == str(self.tree.path / f) for f in folders), _MISSING)
        if self.progress:
            size, count = other
            for folder in folders:
                main = self.report(folder, planning=True)
                size += main["bytes"]
                count += main["files"]
                for sub in self.directories(folder, _EXTRA):
                    extra = self.report(sub, extra=True)
                    size += extra["bytes"]
                    count += extra["files"]
            self.progress.start(size, count)
        if folders:
            self.log("Testing rescue copies" if self.sample else "Checking rescue copies")
            if self.sample:
                self.limit = min(fc._SAMPLE_LIMIT, shutil.disk_usage(fc._SAMPLE_DIR).free - fc._SAMPLE_RESERVE)
                _require(self.limit > 0, _SPACE)
            for folder in folders:
                self.tick(True)
                self.primary(folder)
            if self.sample:
                self.restore()
        self.tick(True)
        return self.result


def check_rescues(base: Path, guard, log, *, sample: bool, expected: str | None = None,
                  progress=None, other=(0, 0)) -> dict:
    """Check only completed, explicitly marked rescue folders on an already verified target."""
    try:
        return _Check(base, guard, log, sample, progress if not sample else None).run(expected, other)
    except _Invalid:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise RuntimeError(_INVALID) from None
    except (OSError, RuntimeError):
        # Keep names from original data and internal filesystem details out of logs.
        raise RuntimeError(_FAILED) from None
