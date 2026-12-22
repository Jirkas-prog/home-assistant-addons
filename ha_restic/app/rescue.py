"""Manual salvage of readable ordinary files. Never alter normal recovery points."""
from __future__ import annotations

from contextlib import ExitStack
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import time
import unicodedata

from filecopy import _BLOCK, _Tree, _digest, _meta, _safe_name
from storage import sync_dir


_LIMIT = 100
_LOCAL_ERRORS = {getattr(errno, name) for name in (
    "EACCES", "EPERM", "EINVAL", "EIO", "ENOENT", "ESTALE", "ELOOP", "ENOTDIR",
    "EISDIR", "ENAMETOOLONG", "EBADMSG", "EUCLEAN") if hasattr(errno, name)}
_NO_SPACE = "Insufficient space for a rescue copy."
_NO_FILES = "No readable files were rescued."
FAILED = "Rescue copy failed. Check the rescue folder on the backup disk."


class RescueError(RuntimeError):
    """Only these messages, never private item names, may reach the console."""


def _line(stream, record):
    stream.write(json.dumps(record, ensure_ascii=True, separators=(",", ":")).encode() + b"\n")


class Rescue:
    """One disposable inventory and one unique, append-only output tree."""

    def __init__(self, folder, sources, guard, log, reserve, filesystem):
        self.tree = _Tree(folder)
        self.sources = {name: _Tree(Path(name)) for name in sources}
        if len({name.casefold() for name in sources}) != len(self.sources):
            raise RescueError("The rescue source folder names conflict.")
        for name in sources:
            for part in Path(name).parts[1:]:
                _safe_name(part)
        self.guard, self.log = guard, log
        self.reserve, self.filesystem = reserve, filesystem
        self.block = os.statvfs(folder).f_frsize or 4096
        self.files = self.total = self.skipped = self.errors = 0
        self.scanned = self.planned = self.required = self.in_flight = 0
        self.next_guard = 0
        self.next_log = time.monotonic() + 15
        self.copying = self.exporting = False

    def _tick(self, force=False):
        now = time.monotonic()
        if force or now >= self.next_guard:
            self.guard()
            with self.tree.directory():
                pass
            for tree in self.sources.values():
                with tree.directory():
                    pass
            if shutil.disk_usage(self.tree.path).free < self.reserve:
                raise RescueError(_NO_SPACE)
            self.next_guard = now + 1
        if now >= self.next_log:
            if self.copying:
                self.saved.flush()
                done = self.total + self.in_flight
                self.log(f"Rescuing readable files: {self.files} files, {done} bytes, {self.skipped} skipped",
                         min(99, int(done * 100 / max(1, self.planned))))
            elif not self.exporting:
                self.log(f"Scanning rescue sources: {self.scanned} items, {self.planned} bytes, "
                         f"{self.skipped} skipped")
            self.next_log = now + 15

    def _skip(self, source, path, reason, error=None):
        code = error.errno if error is not None else None
        self.skipped += 1
        _line(self.issues, dict(source=source, path=path, reason=reason, errno=code))
        self.issues.flush()
        if error is not None and code not in _LOCAL_ERRORS:
            raise RescueError("The rescue source is unavailable.") from None
        if error is not None or reason == "changed":
            with self.sources[source].directory():
                pass
            self.errors += 1
            if self.errors >= _LIMIT:
                raise RescueError("Too many source errors. Rescue stopped.")

    def _walk(self, source, exclusions):
        """Catch errors only around source calls. A failed target write is fatal."""
        tree = self.sources[source]
        pending = [""]
        while pending:
            parent = pending.pop()
            self._tick()
            with ExitStack() as stack:
                try:
                    fd = stack.enter_context(tree.directory(parent))
                    entries = stack.enter_context(os.scandir(fd))
                except OSError as error:
                    self._skip(source, parent, "open-directory", error)
                    continue
                names = set()
                while True:
                    self._tick()
                    try:
                        entry = next(entries)
                    except StopIteration:
                        break
                    except OSError as error:
                        self._skip(source, parent, "list-directory", error)
                        break
                    name = entry.name
                    path = f"{parent}/{name}" if parent else name
                    if path in exclusions:
                        continue
                    try:
                        _safe_name(name)
                    except RuntimeError:
                        self._skip(source, path, "unsupported-name")
                        continue
                    folded = unicodedata.normalize("NFC", name).casefold()
                    if folded in names:
                        self._skip(source, path, "name-collision")
                        continue
                    names.add(folded)
                    try:
                        st = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    except OSError as error:
                        self._skip(source, path, "stat", error)
                        continue
                    if path in tree.mounts or st.st_dev != tree.dev:
                        self._skip(source, path, "nested-mount")
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        pending.append(path)
                    elif not stat.S_ISREG(st.st_mode):
                        self._skip(source, path, "link-or-special-file")
                        continue
                    yield path, _meta(st)

    def _scan(self, plan, excluded):
        self.log("Scanning rescue sources")
        for name in self.sources:
            for path, meta in self._walk(name, excluded[name]):
                size = meta[1]
                if self.filesystem == "vfat" and size >= 2**32:
                    raise RescueError("The selected drive cannot store files this large.")
                self.scanned += 1
                self.planned += size
                self.required += ((size + self.block - 1) // self.block if meta[0] else 1) * self.block
                data = [name, path, meta]
                _line(plan, data)
                self.required += 1024 + len(path.encode("utf-8")) * 2
        plan.flush()
        plan.seek(0)
        self.ensure_space(0)

    def ensure_space(self, archive_size):
        self._tick(True)
        fs = os.statvfs(self.tree.path)
        if (shutil.disk_usage(self.tree.path).free < self.reserve + self.required + archive_size + 1024**2
                or fs.f_files and fs.f_favail < self.scanned + len(self.sources) * 2 + 8):
            raise RescueError(_NO_SPACE)
        return False

    def _copy(self, name, path, meta, dest, slot):
        source = self.sources[name]
        stage = f".Porizovani/{slot}.part"
        checksum = hashlib.sha256()
        self.in_flight = 0
        with ExitStack() as stack:
            try:
                inp = stack.enter_context(source.file(path, source=True))
                before = os.fstat(inp.fileno())
            except OSError as error:
                self._skip(name, path, "open", error)
                return
            except RuntimeError:
                self._skip(name, path, "changed")
                return
            if _meta(before) != meta:
                self._skip(name, path, "changed")
                return
            with self.tree.file(stage, write=True) as out:
                while True:
                    self._tick()
                    try:
                        block = inp.read(_BLOCK)
                    except OSError as error:
                        self._skip(name, path, "read", error)
                        return
                    if not block:
                        break
                    self.in_flight += len(block)
                    if self.in_flight > meta[1]:
                        self._skip(name, path, "changed")
                        return
                    checksum.update(block)
                    out.write(block)
                out.flush()
                os.utime(out.fileno(), ns=(meta[2], meta[2]))
                written = os.fstat(out.fileno())
            try:
                stable = (_meta(os.fstat(inp.fileno())) == meta and _meta(source.info(path)) == meta)
            except OSError as error:
                self._skip(name, path, "recheck", error)
                return
            except RuntimeError:
                stable = False
            if not stable or self.in_flight != meta[1]:
                self._skip(name, path, "changed")
                return
        expected = checksum.hexdigest()
        with self.tree.file(stage) as saved:
            if (written.st_size != meta[1] or _meta(os.fstat(saved.fileno())) != _meta(written)
                    or _digest(saved, self._tick) != expected
                    or _meta(os.fstat(saved.fileno())) != _meta(written)):
                raise RescueError("Rescue destination verification failed.")
        self.tree.move(stage, dest)
        published = self.tree.info(dest)
        if (not os.path.samestat(written, published) or published.st_size != meta[1]
                or published.st_mtime_ns != written.st_mtime_ns):
            raise RescueError("Rescue destination verification failed.")
        self.files += 1
        self.total += meta[1]
        self.in_flight = 0
        _line(self.saved, dict(source=name, path=path, bytes=meta[1], mtime_ns=meta[2], sha256=expected))

    def run(self, excluded, export):
        self._tick(True)
        for directory in ("Data", "Home_Assistant", ".Porizovani"):
            self.tree.mkdir(directory)
        with (self.tree.file("Chyby.jsonl", write=True) as self.issues,
              self.tree.file("Soubory.jsonl", write=True) as self.saved,
              tempfile.TemporaryFile(dir=self.tree.path) as plan):
            self._scan(plan, excluded)
            self.exporting = True
            self.log("Preparing the Home Assistant archive")
            archive = export(self.ensure_space)
            self._tick(True)
            relative = archive.relative_to(self.tree.path).as_posix()
            with self.tree.file(relative) as stream:
                start = _meta(os.fstat(stream.fileno()))
                archive_hash = _digest(stream, self._tick)
                if start[1] <= 0 or stream.tell() != start[1] or _meta(os.fstat(stream.fileno())) != start:
                    raise RescueError("Rescue destination verification failed.")
            if _meta(self.tree.info(relative)) != start:
                raise RescueError("Rescue destination verification failed.")
            self.ensure_space(0)
            self.copying = True
            self.log("Rescuing readable files")
            for name in self.sources:
                with self.tree.directory("Data" + str(Path(name).parent), create=True):
                    pass
                self.tree.mkdir("Data" + name)
            for slot, line in enumerate(plan, 1):
                self._tick()
                name, path, fields = json.loads(line)
                dest = f"Data{name}/{path}"
                if fields[0]:
                    self._copy(name, path, tuple(fields), dest, slot)
                else:
                    self.tree.mkdir(dest)
            if not self.files:
                raise RescueError(_NO_FILES)
        self._tick(True)
        self.tree.flush()
        summary = dict(files=self.files, bytes=self.total, skipped=self.skipped,
                       folder=str(self.tree.path), archive=str(archive))
        with self.tree.file("Vysledek.json", write=True) as stream:
            _line(stream, dict(summary, archive_sha256=archive_hash, type="rescue"))
            stream.flush()
            os.fsync(stream.fileno())
        sync_dir(self.tree.path)
        self._tick(True)
        self.log("Rescue copy complete", 100)
        return summary
