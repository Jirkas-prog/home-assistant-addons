"""Versioned plain-file backups. The caller serializes access to each root.

Katalog/stav.json authenticates the active SQLite file and the write-ahead
state. Each revision covers [first, end) in runs.seq. A null end denotes a
file in Aktualni. Older files carry a relative path under Historie. A working
database never replaces the signed active one until the engine commits.
"""
from __future__ import annotations

from bisect import bisect_left
from contextlib import contextmanager, closing, nullcontext
import ctypes
import errno
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import stat
import sys
import tempfile
import time
import unicodedata

import localfolders
import storage
from storage import atomic, sync_dir

_RUN = re.compile(r"[a-f0-9]{32}")
_STAMP = re.compile(r"\d{4}-\d\d-\d\d_\d{6}-[a-f0-9]{8}", re.ASCII)
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?", re.I)
_DIR = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW if sys.platform == "linux" else None
_BLOCK = 2 * 1024**2
_SAMPLE_COUNT = 3
_SAMPLE_LIMIT = 64 * 1024**2
_SAMPLE_RESERVE = 16 * 1024**2
_SAMPLE_DIR = Path("/tmp")
_LIBC = ctypes.CDLL(None, use_errno=True) if sys.platform == "linux" else None
_COLUMNS = "kind,size,mtime,ctime,mode,inode"
_SCHEMA = """
CREATE TABLE runs(seq INTEGER PRIMARY KEY, id TEXT UNIQUE, stamp TEXT UNIQUE);
CREATE TABLE versions(
    path TEXT NOT NULL, first INTEGER NOT NULL, end INTEGER,
    kind INTEGER, size INTEGER, mtime INTEGER, ctime INTEGER, mode INTEGER, inode TEXT,
    digest TEXT, location TEXT, slot INTEGER, payload TEXT, PRIMARY KEY(path,first)
) WITHOUT ROWID;
CREATE UNIQUE INDEX live ON versions(path) WHERE end IS NULL;
CREATE INDEX opened ON versions(first,path);
CREATE INDEX closed ON versions(end,path);
"""
_PLAN = """
CREATE TABLE scan(
    slot INTEGER PRIMARY KEY, path TEXT UNIQUE, folded TEXT UNIQUE,
    kind INTEGER, size INTEGER, mtime INTEGER, ctime INTEGER, mode INTEGER, inode TEXT,
    dirty INTEGER DEFAULT 1
);
"""


def _require(ok, message="Invalid file backup catalog."):
    if not ok:
        raise RuntimeError(message)


def _json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _safe_name(name):
    # C1 code points can occur in legacy encodings. NTFS preserves them as
    # Unicode. Do not repair a damaged spelling or conflate distinct names.
    nonportable = not name.isprintable() and any(
        not c.isprintable() and not 0x80 <= ord(c) <= 0x9f for c in name)
    if (name in ("", ".", "..") or name[-1] in ". " or _BAD.search(name)
            or _RESERVED.fullmatch(name) or nonportable
            or len(name.encode("utf-16le")) > 510):
        raise RuntimeError(f"Unsupported filename for a portable backup: {name!r}")


def _regular(st, path, *, single=True):
    if not stat.S_ISREG(st.st_mode) or (single and st.st_nlink != 1):
        raise RuntimeError(f"Unsafe file or link: {path}")


def _meta(st):
    kind = int(stat.S_ISREG(st.st_mode))
    return (kind, st.st_size if kind else 0, st.st_mtime_ns, st.st_ctime_ns,
            st.st_mode & 0o777, str(st.st_ino))


def _db_time(ns):
    # SQLite's INTEGER affinity rounds unprefixed oversized decimals to REAL.
    return ns if -(1 << 63) <= ns < 1 << 63 else f"ns:{ns}"


def _read_time(value):
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"ns:-?[0-9]{1,30}", value):
        ns = int(value[3:])
        if _db_time(ns) == value:
            return ns
    raise ValueError("Invalid catalog timestamp.")


def _catalog_meta(meta):
    kind, size, mtime, ctime, mode, inode = meta
    return kind, size, _db_time(mtime), _db_time(ctime), mode, inode


def _row_meta(row):
    return (row["kind"], row["size"], _read_time(row["mtime"]), _read_time(row["ctime"]),
            row["mode"], row["inode"])


def _set_mtime(fd, ns):
    """Keep the original in the catalog even if the destination has a narrower range."""
    try:
        os.utime(fd, ns=(ns, ns))
    except (OverflowError, OSError) as exc:
        if isinstance(exc, OSError) and exc.errno not in (errno.EOVERFLOW, errno.EINVAL):
            raise
        bounded = max(-(1 << 63), min(ns, (1 << 63) - 1))
        if bounded == ns:
            raise
        os.utime(fd, ns=(bounded, bounded))


def _payload(meta):
    """Fingerprint the actual destination, including inode and change time."""
    return f"{meta[5]}:{meta[2]}:{meta[3]}"


def _digest(stream, tick, *, progress=None, readback=None):
    h = hashlib.sha256()
    while chunk := stream.read(_BLOCK):
        h.update(chunk)
        tick()
        if progress:
            progress.advance(len(chunk))
        if readback:
            readback(stream.tell())
    return h.hexdigest()


@contextmanager
def _io_path(path):
    """Keep destination failures out of the source-read error report."""
    try:
        yield
    except OSError as exc:
        if not exc.filename or not os.path.isabs(exc.filename):
            exc.filename = str(path)
        raise


def _rename(src, name, dst, target):
    """Atomic no-clobber rename, including between sibling subdirectories."""
    rename = getattr(_LIBC, "renameat2", None)
    if rename is None:
        raise OSError(errno.ENOTSUP, "Safe file rename unavailable")
    if rename(src, os.fsencode(name), dst, os.fsencode(target), 1):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), target)


class _SampleTarget:
    """Expose one anonymous file to the normal restore and read-back code."""

    def __init__(self, stream):
        self.path = _SAMPLE_DIR
        self.stream = stream

    def file(self, name, write=False):
        # A separate buffered handle prevents reads from using the writer's
        # Python buffer. The unnamed inode dies with the last open descriptor.
        self.stream.seek(0)
        return os.fdopen(os.dup(self.stream.fileno()), "wb" if write else "rb")


class _Tree:
    """Open untrusted path components relative to an anchored directory fd."""

    def __init__(self, path):
        _require(_DIR is not None, "File backups require Linux.")
        self.path = Path(path).absolute()
        _require(self.path.resolve(strict=True) == self.path, f"Unsafe root: {path}")
        self.identity = self.path.lstat()
        self.dev = self.identity.st_dev
        _require(stat.S_ISDIR(self.identity.st_mode), f"Invalid root: {path}")
        self.mounts = localfolders.nested_mounts(str(self.path))
        self.local_id = None
        if str(self.path) in localfolders.ROOTS:
            local = localfolders.local_mounts().get(str(self.path))
            _require(local and local["dev"] == self.dev, "Local Home Assistant folder unavailable.")
            self.local_id = local["mount_id"]

    def _check_mount(self, fd):
        if self.local_id is not None:
            _require(localfolders.mount_id(fd) == self.local_id, "Local folder mount changed.")

    @contextmanager
    def directory(self, rel="", create=False):
        fd = os.open(self.path, _DIR)
        try:
            _require(os.path.samestat(os.fstat(fd), self.identity), "Storage device changed.")
            self._check_mount(fd)
            prefix = ""
            for name in rel.split("/") if rel else ():
                _require(name and name not in (".", "..") and "\\" not in name)
                prefix = f"{prefix}/{name}" if prefix else name
                _require(prefix not in self.mounts, f"Nested mount: {prefix}")
                if create:
                    try:
                        os.mkdir(name, 0o700, dir_fd=fd)
                    except FileExistsError:
                        pass
                child = os.open(name, _DIR, dir_fd=fd)
                os.close(fd)
                fd = child
                _require(os.fstat(fd).st_dev == self.dev, f"Nested mount: {prefix}")
                self._check_mount(fd)
            yield fd
        finally:
            os.close(fd)

    @contextmanager
    def parent(self, rel, create=False):
        path, _, name = rel.rpartition("/")
        _require(rel and not rel.startswith("/") and name not in ("", ".", "..")
                 and "\\" not in name and rel not in self.mounts)
        with self.directory(path, create) as fd:
            yield fd, name

    def info(self, rel):
        with self.parent(rel) as (fd, name):
            st = os.stat(name, dir_fd=fd, follow_symlinks=False)
            _require(st.st_dev == self.dev and not stat.S_ISLNK(st.st_mode), f"Unsafe path: {rel}")
            return st

    def exists(self, rel):
        try:
            self.info(rel)
            return True
        except FileNotFoundError:
            return False

    @contextmanager
    def file(self, rel, write=False, source=False):
        with self.parent(rel) as (fd, name):
            flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY if write else os.O_RDONLY
            handle = os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=fd)
        with os.fdopen(handle, "wb" if write else "rb") as stream:
            self._check_mount(handle)
            st = os.fstat(handle)
            _regular(st, rel, single=not source)
            _require(st.st_dev == self.dev, f"Storage changed: {rel}")
            yield stream

    def mkdir(self, rel):
        with self.parent(rel) as (fd, name):
            os.mkdir(name, 0o700, dir_fd=fd)

    def move(self, old, new, parents=False):
        with self.parent(old) as (src, name), self.parent(new, parents) as (dst, target):
            st = os.stat(name, dir_fd=src, follow_symlinks=False)
            _regular(st, old)
            _require(st.st_dev == self.dev)
            _rename(src, name, dst, target)

    def remove(self, rel, directory=False):
        try:
            with self.parent(rel) as (fd, name):
                if directory:
                    os.rmdir(name, dir_fd=fd)
                else:
                    _regular(os.stat(name, dir_fd=fd, follow_symlinks=False), rel)
                    os.unlink(name, dir_fd=fd)
        except FileNotFoundError:
            pass

    def walk(self, excludes, *, single=False):
        def visit(fd, prefix):
            try:
                with os.scandir(fd) as entries:
                    for entry in entries:
                        name = entry.name
                        rel = prefix + name
                        if rel in excludes:
                            continue
                        _require(rel not in self.mounts, f"Nested mount: {rel}")
                        try:
                            st = entry.stat(follow_symlinks=False)
                            if self.local_id is not None and stat.S_ISLNK(st.st_mode):
                                continue
                            _safe_name(name)
                            _require(st.st_dev == self.dev, f"Nested mount: {rel}")
                            if not stat.S_ISDIR(st.st_mode):
                                _regular(st, self.path / rel, single=single)
                            yield rel, _meta(st)
                            if stat.S_ISDIR(st.st_mode):
                                child = os.open(name, _DIR, dir_fd=fd)
                                try:
                                    self._check_mount(child)
                                    _require(os.fstat(child).st_dev == self.dev)
                                    yield from visit(child, rel + "/")
                                finally:
                                    os.close(child)
                        except OSError as exc:
                            if not exc.filename or not os.path.isabs(exc.filename):
                                exc.filename = str(self.path / rel)
                            raise
            except OSError as exc:
                if not exc.filename:
                    exc.filename = str(self.path / prefix)
                raise

        with self.directory() as fd:
            yield from visit(fd, "")

    def flush(self):
        # One durability barrier per journal phase, instead of a separate
        # rotational-disk cache flush for every small file.
        with self.directory() as fd:
            if _LIBC.syncfs(fd):
                code = ctypes.get_errno()
                raise OSError(code, os.strerror(code), str(self.path))


def _uri(path):
    return path.as_uri() + "?mode=ro&immutable=1"


@contextmanager
def _db(path, write=False, existing=False):
    """Only private, disposable copies are writable. No off-disk temp files."""
    try:
        _require(path.parent.resolve(strict=True) == path.parent, "Unsafe catalog directory.")
        if write and not existing:
            with path.open("xb"):
                pass
        _regular(path.lstat(), path)
        uri = path.as_uri() + "?mode=rw" if write else _uri(path)
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("PRAGMA cache_size=-8192")
            if write:
                db.execute("PRAGMA journal_mode=OFF")
                db.execute("PRAGMA synchronous=OFF")
            yield db
            if write:
                db.commit()
    except sqlite3.Error as exc:
        raise RuntimeError(f"File backup catalog error: {exc}") from exc


class FileCopy:
    def __init__(self, root: Path, source: Path, guard, log, key: bytes):
        self.root = Path(root).absolute()
        self.source = Path(source).absolute()
        self.guard, self.log = guard, log
        self.key = key
        self.catalog = self.root / "Katalog"
        self.tree = _Tree(self.root)
        self._next = 0.0
        self._prepared = None

    def _tick(self, force=False):
        now = time.monotonic()
        if force or now >= self._next:
            self.guard()
            self._next = now + 1

    def _sign(self, state):
        return hmac.digest(self.key, b"filecopy-v1\0" + self.root.name.encode() +
                           b"\0" + _json(state), "sha256").hex()

    def _state(self, create=False):
        self._tick(True)
        if not self.tree.exists("Katalog"):
            _require(not any(self.root.iterdir()), "Unknown files in backup root.")
            if not create:
                return None
            self.tree.mkdir("Katalog")
            sync_dir(self.root)
        with self.tree.directory("Katalog"):
            pass
        if not self.tree.exists("Katalog/stav.json"):
            _require(not any(self.catalog.iterdir()) and len(list(self.root.iterdir())) == 1,
                     "Missing file backup state.")
            if not create:
                return None
            state = dict(version=1, active=None, work=None, retirement=None)
            self._save(state)
            return state
        with self.tree.file("Katalog/stav.json") as stream:
            data = stream.read(65537)
        _require(len(data) <= 65536)
        envelope = json.loads(data)
        state = envelope["state"]
        _require(hmac.compare_digest(self._sign(state), envelope["hmac"]) and state["version"] == 1)
        return state

    def _save(self, state):
        self._tick(True)
        with self.tree.directory("Katalog"):
            atomic(self.catalog / "stav.json", _json(dict(state=state, hmac=self._sign(state))) + b"\n")

    def _hash(self, rel, *, progress=None):
        with self.tree.file(rel) as stream:
            return _digest(stream, self._tick, progress=progress)

    def _check(self, ref):
        _require(ref and _RUN.fullmatch(ref["token"]), "Backup catalog unavailable.")
        path = self.catalog / (ref["token"] + ".sqlite")
        _require(hmac.compare_digest(self._hash("Katalog/" + path.name), ref["digest"]),
                 "Backup catalog checksum mismatch.")
        return path

    def _ref(self, token):
        self.tree.flush()
        return dict(token=token, digest=self._hash(f"Katalog/{token}.sqlite"))

    def _db_copy(self, old, token):
        """Create a private SQLite copy, keeping the previous signed file intact."""
        new = self.catalog / (token + ".sqlite")
        with _db(new, True) as db:
            if old:
                with _db(self._check(old)) as prior:
                    prior.backup(db)
                db.execute("DROP TABLE IF EXISTS garbage")
                if not self._has_payload(db):
                    db.execute("ALTER TABLE versions ADD COLUMN payload TEXT")
            else:
                db.executescript(_SCHEMA)
        return new

    @staticmethod
    def _has_payload(db):
        return any(row["name"] == "payload" for row in db.execute("PRAGMA table_info(versions)"))

    @staticmethod
    def _generation(db, run):
        _require(isinstance(run, str) and _RUN.fullmatch(run))
        row = db.execute("SELECT seq FROM runs WHERE id=?", (run,)).fetchone()
        _require(row is not None, "Backup generation unavailable.")
        return row[0]

    @contextmanager
    def _open(self, run):
        state = self._state()
        _require(state, "Backup catalog unavailable.")
        work = state["work"]
        if work and work["phase"] in ("move", "new"):
            raise RuntimeError("Recover the interrupted file backup first.")
        ref = work["new"] if work and work["phase"] == "published" else state["active"]
        with _db(self._check(ref)) as db:
            yield db, self._generation(db, run)

    @staticmethod
    def _rows(db, seq, order="path"):
        return db.execute(f"""SELECT * FROM versions WHERE first<=? AND
            (end IS NULL OR end>?) ORDER BY {order}""", (seq, seq))

    def _live(self, previous, *, pending=None):
        """Refuse foreign additions or missing data before pruning any history."""
        if not previous and pending is None:
            for name in ("Aktualni", "Historie"):
                if self.tree.exists(name):
                    with self.tree.directory(name) as fd:
                        _require(not os.listdir(fd), f"Unowned backup folder: {name}")
            return
        with (nullcontext(pending) if pending is not None else _db(previous)) as db:
            fingerprint = "payload" if self._has_payload(db) else "NULL AS payload"
            with self.tree.directory("Aktualni"):
                pass
            live = _Tree(self.root / "Aktualni")
            count = 0
            for path, meta in live.walk(set(), single=True):
                self._tick()
                row = db.execute(f"""SELECT kind,size,{fingerprint},digest FROM versions
                    WHERE path=? AND end IS NULL""", (path,)).fetchone()
                _require(row and (row[0], row[1]) == meta[:2], f"Unexpected current file: {path}")
                if row[0] and row[2] != _payload(meta):
                    _require(self._hash("Aktualni/" + path) == row[3], f"Current file changed: {path}")
                    if pending is not None:
                        db.execute("UPDATE versions SET payload=? WHERE path=? AND end IS NULL",
                                   (_payload(meta), path))
                count += 1
            _require(count == db.execute("SELECT count(*) FROM versions WHERE end IS NULL").fetchone()[0],
                     "Current backup files are missing.")

    def _separate_share_target(self, source, ignored):
        """Only allow /share/<separate mount>/Zalohy/<folder> below a local source."""
        parts = self.root.relative_to(self.source).parts
        if (self.source != Path("/share") or source.local_id is None or len(parts) != 3
                or parts[1] != "Zalohy" or parts[0] not in ignored or parts[0] not in source.mounts
                or source.dev == self.tree.dev):
            return False
        disk = self.source / parts[0]
        ids = {}
        kinds = storage._mount_types(ids).get(disk, set()) - {"autofs"}
        if len(kinds) != 1 or not kinds <= storage._local_types():
            return False
        # Do not accept another bind or a second filesystem under the disk root.
        with self.tree.directory() as fd:
            return (localfolders.mount_id(fd) == ids.get(disk)
                    and os.fstat(fd).st_dev == disk.lstat().st_dev)

    def _prepared_source(self):
        source = _Tree(self.source)
        _require(source.local_id == self._source_mount, "Local folder mount changed.")
        return source

    def prepare(self, run_id, stamp, excludes=()):
        _require(_RUN.fullmatch(run_id) and _STAMP.fullmatch(stamp), "Invalid backup ID or date.")
        ignored = {str(Path(x).relative_to(self.source)) for x in excludes}
        source = _Tree(self.source)
        _require(not self.source.is_relative_to(self.root)
                 and (not self.root.is_relative_to(self.source) or self._separate_share_target(source, ignored)),
                 "Source and backup folders overlap.")
        self._source_mount = source.local_id
        state = self._state(create=True)
        _require(not state["work"] and not state["retirement"], "Recover the previous backup first.")
        previous = self._check(state["active"]) if state["active"] else None
        self._live(previous)
        _require(not self.tree.exists("Historie/" + stamp), "History folder already exists.")
        self._ignored = ignored
        w = state["work"] = dict(id=run_id, stamp=stamp, phase="scan", token=secrets.token_hex(16))
        self._save(state)
        try:
            plan = self.catalog / (w["token"] + ".scan")
            with _db(plan, True) as db:
                db.executescript(_PLAN)
                insert = "INSERT INTO scan(path,folded," + _COLUMNS + ") VALUES(?,?,?,?,?,?,?,?)"
                for index, (path, meta) in enumerate(source.walk(ignored), 1):
                    self._tick()
                    try:
                        folded = unicodedata.normalize("NFC", path).casefold()
                        db.execute(insert, (path, folded, *_catalog_meta(meta)))
                    except sqlite3.IntegrityError as exc:
                        raise RuntimeError(f"Case or Unicode filename collision: {path}") from exc
                    if index % 10000 == 0:
                        self.log(f"Scanned {index} items")
                if previous:
                    db.execute("ATTACH ? AS old", (_uri(previous),))
                    _require(not db.execute("SELECT 1 FROM old.runs WHERE id=? OR stamp=?",
                                            (run_id, stamp)).fetchone(), "Duplicate backup generation.")
                    db.execute("""UPDATE scan SET dirty=0 WHERE EXISTS (
                        SELECT 1 FROM old.versions v WHERE v.end IS NULL AND v.path=scan.path
                        AND v.kind=scan.kind AND v.size=scan.size AND v.mtime=scan.mtime
                        AND v.ctime=scan.ctime AND v.mode=scan.mode AND v.inode=scan.inode)""")
                else:
                    db.execute("CREATE TABLE versions(path TEXT, kind INTEGER, end INTEGER, digest TEXT)")
                stats = self._plan_stats(db)
                _require(stats["files"] or source.local_id is not None, "Source drive is empty.")
            w.update(phase="prepared", scan=self._hash("Katalog/" + plan.name))
            self._save(state)
            self._prepared = w["token"]
            self._stats = stats
            return dict(stats)
        except Exception as error:
            self._recover_error(error)
            raise

    def _recover_error(self, original):
        # A detached drive or an aborting guard can make recovery impossible
        # until the next run. Do not lose the original errno or source path.
        try:
            self.recover(set())
        except Exception as cleanup:
            original.add_note(f"File backup recovery is still pending: {cleanup}")

    def _plan_stats(self, db):
        block = os.statvfs(self.root).f_frsize or 4096
        counts = dict(added=0, changed=0, deleted=0, unchanged=0)
        files = total = largest = allocated = items = transfer = 0
        changes = hashlib.sha256()
        for row in db.execute("""SELECT s.*,v.kind AS was,v.digest AS prior FROM scan s
                LEFT JOIN versions v ON v.path=s.path AND v.end IS NULL ORDER BY s.path"""):
            self._tick()
            items += 1
            if row["kind"]:
                files += 1
                size = row["size"]
                total += size
                largest = max(size, largest)
                counts["unchanged" if not row["dirty"] else
                       "changed" if row["was"] == 1 else "added"] += 1
                if row["dirty"]:
                    transfer += size
                    allocated += ((size + block - 1) // block) * block
            if row["dirty"]:
                # Explicit field order excludes iteration order, slot and run ID.
                changes.update(_json([row[k] for k in ("path", "kind", "size", "mtime", "ctime",
                                                        "mode", "inode", "was", "prior")]) + b"\n")
        for row in db.execute("""SELECT v.path,v.kind,v.digest FROM versions v WHERE v.end IS NULL
                AND NOT EXISTS (SELECT 1 FROM scan s WHERE s.path=v.path AND s.kind=v.kind)
                ORDER BY v.path"""):
            self._tick()
            counts["deleted"] += row["kind"]
            changes.update(_json(["deleted", *row]) + b"\n")
        previous_files = counts["changed"] + counts["unchanged"] + counts["deleted"]
        # The private database lives alongside the old catalog until commit.
        pages = db.execute("PRAGMA page_count").fetchone()[0]
        size = db.execute("PRAGMA page_size").fetchone()[0]
        prior = sum(Path(file).stat().st_size for _, name, file in db.execute("PRAGMA database_list")
                    if name == "old")
        margin = 1024**2 + items * 1024 + (items - files) * block + pages * size * 2 + prior
        return dict(bytes=total, transfer=transfer, transfer_files=counts["added"] + counts["changed"],
                    files=files, items=items, largest=largest, required=allocated + margin,
                    previous_files=previous_files, changeset=changes.hexdigest(), **counts)

    def _copy(self, source, src, dest, dst, meta, expected=None, progress=None, readback=None):
        """Stream once from the source and verify the bytes read back independently."""
        digest = hashlib.sha256()
        with _io_path(source.path / src):
            with source.file(src, source=expected is None) as inp:
                before = os.fstat(inp.fileno())
                if expected is None:
                    _require(_meta(before) == meta, f"Source changed: {src}")
                _require(before.st_size == meta[1], f"File size changed: {src}")
                with _io_path(dest.path / dst), dest.file(dst, write=True) as out:
                    while True:
                        with _io_path(source.path / src):
                            chunk = inp.read(_BLOCK)
                        if not chunk:
                            break
                        _require(out.tell() + len(chunk) <= before.st_size, f"File grew during copy: {src}")
                        self._tick()
                        digest.update(chunk)
                        out.write(chunk)
                        if progress:
                            progress(len(chunk))
                    if out.tell() != before.st_size:
                        raise OSError(errno.EIO, "Incomplete file read", str(source.path / src))
                    out.flush()
                    _set_mtime(out.fileno(), meta[2])
                    written = _meta(os.fstat(out.fileno()))
                _require(_meta(os.fstat(inp.fileno())) == _meta(before), f"File changed: {src}")
        actual = digest.hexdigest()
        _require(expected is None or expected == actual, f"Backup file checksum mismatch: {src}")
        with _io_path(dest.path / dst), dest.file(dst) as stream:
            _require(_meta(os.fstat(stream.fileno())) == written, f"Copied file replaced: {src}")
            _require(_digest(stream, self._tick, readback=readback) == actual, f"Copied file checksum mismatch: {src}")
            _require(_meta(os.fstat(stream.fileno())) == written, f"Copied file changed: {src}")
            if expected is not None:
                # Grant exactly the saved permissions only after verifying the copy.
                os.fchmod(stream.fileno(), meta[4])
        return actual, _payload(written)

    @staticmethod
    def _stage(w, slot):
        return f"Katalog/{w['token']}.stage/{w['token']}-{slot}"

    def _scan_file(self, w):
        token = w["token"]
        scan = self.catalog / (token + ".scan")
        _require(self._hash("Katalog/" + scan.name) == w["scan"])
        return scan

    def _rescan(self, db, source):
        count = 0
        for rel, meta in source.walk(self._ignored):
            self._tick()
            prior = db.execute("SELECT " + _COLUMNS + " FROM scan WHERE path=?", (rel,)).fetchone()
            _require(prior is not None and _row_meta(prior) == meta, f"Source changed: {rel}")
            count += 1
        _require(count == self._stats["items"], "Source changed during backup.")

    def _prepared_work(self, state):
        w = state and state["work"]
        _require(w and w["token"] == self._prepared and w["phase"] == "prepared",
                 "Prepare the file backup first.")
        return w

    def preflight_read(self):
        """Check candidate bytes before sacrificing any history to free space."""
        w = self._prepared_work(self._state())
        source = self._prepared_source()
        with _db(self._scan_file(w)) as db:
            for row in db.execute("SELECT * FROM scan WHERE dirty=1 AND kind=1 ORDER BY slot"):
                self._tick()
                path = row["path"]
                meta = _row_meta(row)
                try:
                    with source.file(path, source=True) as stream:
                        _require(_meta(os.fstat(stream.fileno())) == meta, f"Source changed: {path}")
                        length = 0
                        while block := stream.read(_BLOCK):
                            self._tick()
                            length += len(block)
                        _require(length == row["size"] and _meta(os.fstat(stream.fileno())) == meta,
                                 f"Source changed: {path}")
                except OSError as exc:
                    exc.filename = str(source.path / path)
                    raise
            self._rescan(db, source)

    def _prepare_database(self, state, w, source):
        token = w["token"]
        scan = self._scan_file(w)
        path = self._db_copy(state["active"], token)
        with _db(path, True, existing=True) as db:
            db.execute("ATTACH ? AS plan", (_uri(scan),))
            seq = w["seq"] = db.execute("SELECT IFNULL(MAX(seq),0)+1 FROM runs").fetchone()[0]
            db.execute("INSERT INTO runs VALUES(?,?,?)", (seq, w["id"], w["stamp"]))
            db.execute("""UPDATE versions SET end=?, location=CASE WHEN kind=1 THEN ? ||
                CASE WHEN EXISTS (SELECT 1 FROM plan.scan s WHERE s.path=versions.path AND s.kind=1)
                     THEN 'Zmenene/' ELSE 'Smazane/' END || path END WHERE end IS NULL AND NOT EXISTS
                (SELECT 1 FROM plan.scan s WHERE s.path=versions.path AND s.dirty=0)""",
                       (seq, "Historie/" + w["stamp"] + "/"))
            db.execute(f"""INSERT INTO versions(path,first,{_COLUMNS},slot)
                SELECT path,?,{_COLUMNS},slot FROM plan.scan WHERE dirty=1""", (seq,))
            self.tree.mkdir(f"Katalog/{token}.stage")
            need = self._stats["transfer"]
            total_files = self._stats["transfer_files"]
            done = files_done = 0
            last = 0.0
            measure = getattr(self.log, "measure", None)

            def sample():
                nonlocal measure
                if measure is not None:
                    try:
                        measure("processed", done, need, files_done=files_done, total_files=total_files,
                                force=files_done == total_files)
                    except Exception:
                        # A failed progress observer must not abort a verified backup.
                        measure = None

            def progress(amount):
                nonlocal done, last
                done += amount
                sample()
                now = time.monotonic()
                if now >= last or done == need:
                    self.log(f"Copying files: {done} / {need} bytes", int(85 * done / max(1, need)))
                    last = now + 2

            sample()
            for row in db.execute("SELECT * FROM scan WHERE dirty=1 AND kind=1 ORDER BY slot"):
                self._tick()
                digest, payload = self._copy(source, row["path"], self.tree, self._stage(w, row["slot"]),
                                             _row_meta(row), progress=progress)
                db.execute("UPDATE versions SET digest=?,payload=? WHERE path=? AND first=?",
                           (digest, payload, row["path"], seq))
                # Count a file only after independent read-back, even when it
                # was empty and there were no byte progress callbacks at all.
                files_done += 1
                sample()
            # Rewalk before moving a single old file. A missing, changed, or
            # unreadable subtree is not evidence that the user deleted it.
            self._rescan(db, source)
        # rename() changes ctime. Preserve the exact inverse operations in
        # the now expendable scan database before updating the private
        # catalog with the post-rename fingerprints. An interrupted catalog
        # write can then be discarded without trusting its contents.
        with _db(self._scan_file(w), True, existing=True) as undo:
            undo.execute("DROP TABLE main.scan")
            undo.execute("DROP TABLE IF EXISTS main.versions")
            undo.execute("""CREATE TABLE versions(
                path TEXT, first INTEGER, end INTEGER, kind INTEGER, location TEXT,
                digest TEXT, slot INTEGER, PRIMARY KEY(path,first)) WITHOUT ROWID""")
            undo.execute("ATTACH ? AS candidate", (_uri(path),))
            undo.execute("""INSERT INTO main.versions SELECT path,first,end,kind,location,digest,slot
                            FROM candidate.versions WHERE first=? OR end=?""", (seq, seq))
        w["undo"] = self._hash("Katalog/" + scan.name)
        w["new"] = self._ref(token)

    def _move_payload(self, db, row, src, dst, *, staged=False):
        before = self.tree.info(src)
        _regular(before, src)
        _require(before.st_size == row["size"], f"Backup file size changed: {src}")
        if staged:
            _require(_payload(_meta(before)) == row["payload"], f"Staged file changed: {src}")
        else:
            _require(self._hash(src) == row["digest"], f"Current file changed: {src}")
        self.tree.move(src, dst, parents=not staged)
        after = self.tree.info(dst)
        _require(os.path.samestat(before, after) and before.st_size == after.st_size
                 and before.st_mtime_ns == after.st_mtime_ns, f"Moved file changed: {dst}")
        db.execute("UPDATE versions SET payload=? WHERE path=? AND first=?",
                   (_payload(_meta(after)), row["path"], row["first"]))

    def _phase(self, state, label):
        self.tree.flush()
        state["work"]["phase"] = label
        self._save(state)

    @staticmethod
    def _dirs(db, seq, new, create):
        flag, opposite = ("first", "end") if new else ("end", "first")
        order = "ASC" if create else "DESC"
        return db.execute(f"""SELECT path FROM versions v WHERE {flag}=? AND kind=0 AND
            NOT EXISTS (SELECT 1 FROM versions p WHERE p.path=v.path AND p.{opposite}=? AND p.kind=0)
            ORDER BY path {order}""", (seq, seq))

    def apply(self):
        state = self._state()
        w = self._prepared_work(state)
        try:
            _require(not state["retirement"], "Finish the previous cleanup first.")
            _require(shutil.disk_usage(self.root).free >= self._stats["required"],
                     "Insufficient space for the staged backup.")
            self._prepare_database(state, w, self._prepared_source())
            for name in ("Aktualni", "Historie"):
                with self.tree.directory(name, create=True):
                    pass
            self._phase(state, "move")
            seq = w["seq"]
            with _db(self._check(w["new"]), True, existing=True) as db:
                for row in db.execute("SELECT * FROM versions WHERE end=? AND kind=1", (seq,)):
                    self._tick()
                    current = "Aktualni/" + row["path"]
                    self._move_payload(db, row, current, row["location"])
                for row in self._dirs(db, seq, False, False):
                    self._tick()
                    self.tree.remove("Aktualni/" + row[0], directory=True)
                self._phase(state, "new")
                for row in self._dirs(db, seq, True, True):
                    self._tick()
                    self.tree.mkdir("Aktualni/" + row[0])
                for row in db.execute("SELECT * FROM versions WHERE first=? AND kind=1", (seq,)):
                    self._tick()
                    self._move_payload(db, row, self._stage(w, row["slot"]),
                                       "Aktualni/" + row["path"], staged=True)
                self._live(None, pending=db)
            w["new"] = self._ref(w["token"])
            self._phase(state, "published")
        except Exception as error:
            self._recover_error(error)
            raise

    def _trim(self, location):
        """Remove empty history parents only. Never descend into foreign data."""
        path = location.rpartition("/")[0]
        while path.startswith("Historie/"):
            try:
                self.tree.remove(path, directory=True)
            except OSError as exc:
                if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                    raise
                break
            path = path.rpartition("/")[0]

    def _rollback(self, state):
        w = state["work"]
        seq = w["seq"]
        if "undo" in w:
            path = self.catalog / (w["token"] + ".scan")
            _require(self._hash("Katalog/" + path.name) == w["undo"], "Invalid rollback journal.")
        else:
            path = self._check(w["new"])
        with _db(path) as db:
            if w["phase"] in ("new", "published"):
                # Returning the new files to staging makes this step repeatable
                # even if a second power failure interrupts the rollback.
                with self.tree.directory(f"Katalog/{w['token']}.stage", create=True):
                    pass
                for row in db.execute("SELECT * FROM versions WHERE first=? AND kind=1", (seq,)):
                    self._tick()
                    staged = self._stage(w, row["slot"])
                    if not self.tree.exists(staged):
                        current = "Aktualni/" + row["path"]
                        # A lost staging entry may never have made it into
                        # Aktualni. There is then no new file to move aside.
                        # The previous revision is still checked below.
                        if not self.tree.exists(current):
                            continue
                        _require(self._hash(current) == row["digest"],
                                 f"Unrecognized file during rollback: {current}")
                        self.tree.move(current, staged)
                for row in self._dirs(db, seq, True, False):
                    self._tick()
                    self.tree.remove("Aktualni/" + row[0], directory=True)
                self._phase(state, "move")
            for row in self._dirs(db, seq, False, True):
                self._tick()
                with self.tree.directory("Aktualni/" + row[0], create=True):
                    pass
            for row in db.execute("SELECT * FROM versions WHERE end=? AND kind=1", (seq,)):
                self._tick()
                current = "Aktualni/" + row["path"]
                location = row["location"]
                if self.tree.exists(location):
                    _require(self._hash(location) == row["digest"], f"History changed: {location}")
                    self.tree.move(location, current)
                else:
                    _require(self.tree.exists(current), f"Previous backup file missing: {current}")
                self._trim(location)
        self._phase(state, "abort")

    def _cleanup_work(self, state):
        w = state["work"]
        token = w["token"]
        _require(_RUN.fullmatch(token))
        stage = f"Katalog/{token}.stage"
        if self.tree.exists(stage):
            with self.tree.directory(stage) as fd, os.scandir(fd) as entries:
                for entry in entries:
                    self._tick()
                    _require(re.fullmatch(token + r"-[1-9]\d*", entry.name),
                             "Unexpected file in staging folder.")
                    self.tree.remove(stage + "/" + entry.name)
            self.tree.remove(stage, directory=True)
        self.tree.remove(f"Katalog/{token}.scan")
        discard = w.get("old") if w["phase"] == "commit" else {"token": token}
        if discard:
            _require(not state["active"] or discard["token"] != state["active"]["token"])
            self.tree.remove(f"Katalog/{discard['token']}.sqlite")
        self.tree.flush()
        state["work"] = None
        self._save(state)

    def recover(self, committed: set[str]):
        """Publish only if the caller's signed, multi-drive generation exists."""
        state = self._state()
        if not state:
            return
        if state["retirement"]:
            self._finish_retire(state)
        w = state["work"]
        if not w:
            return
        if w["phase"] not in ("commit", "abort"):
            if w["id"] in committed:
                _require(w["phase"] == "published", "Incomplete signed file backup.")
                self._check(w["new"])
                w["old"] = state["active"]
                state["active"] = w["new"]
                self._phase(state, "commit")
            elif w["phase"] in ("move", "new", "published"):
                self._rollback(state)
            else:
                _require(w["phase"] in ("scan", "prepared"))
        self._cleanup_work(state)

    def _finish_retire(self, state):
        r = state["retirement"]
        if r["phase"] == "build":
            discard = r["token"]
        else:
            _require(r["phase"] == "cleanup")
            discard = r["old"]["token"]
            with _db(self._check(state["active"])) as db:
                for location, digest in db.execute("SELECT location,digest FROM garbage"):
                    self._tick()
                    _require(location.startswith("Historie/"))
                    if self.tree.exists(location):
                        _require(self._hash(location) == digest, f"History changed: {location}")
                        self.tree.remove(location)
                    self._trim(location)
        _require(discard != state["active"]["token"])
        self.tree.remove(f"Katalog/{discard}.sqlite")
        self.tree.flush()
        state["retirement"] = None
        self._save(state)

    def retire(self, run_id, keep: set[str]):
        """Drop only unreferenced revisions, never the source's latest generation."""
        state = self._state()
        _require(state and state["active"] and not state["retirement"])
        _require(not state["work"] or state["work"]["phase"] == "prepared")
        _require(run_id not in keep and _RUN.fullmatch(run_id), "Protected backup generation.")
        with _db(self._check(state["active"])) as db:
            found = db.execute("SELECT seq FROM runs WHERE id=?", (run_id,)).fetchone()
            if not found:
                return
            _require(found[0] != db.execute("SELECT max(seq) FROM runs").fetchone()[0],
                     "The last backup is protected.")
        token = secrets.token_hex(16)
        r = state["retirement"] = dict(phase="build", token=token)
        self._save(state)
        path = self._db_copy(state["active"], token)
        with _db(path, True, existing=True) as db:
            db.execute("DELETE FROM runs WHERE id=?", (run_id,))
            # A revision can be shared by non-consecutive retained generations.
            # Only gaps in the entire set of surviving intervals may be freed.
            orphan = """end IS NOT NULL AND NOT EXISTS
                (SELECT 1 FROM runs r WHERE r.seq>=v.first AND r.seq<v.end)"""
            db.execute("CREATE TABLE garbage AS SELECT location,digest FROM versions v "
                       "WHERE kind=1 AND " + orphan)
            db.execute("DELETE FROM versions AS v WHERE " + orphan)
        r.update(phase="cleanup", old=state["active"])
        state["active"] = self._ref(token)
        self._save(state)
        self._finish_retire(state)

    @staticmethod
    def _location(row):
        return row["location"] or "Aktualni/" + row["path"]

    def verify_catalog(self, run_id):
        """Check the authenticated database and membership, without opening payloads."""
        with self._open(run_id):
            pass

    def _kept(self, ids):
        """Yield each necessary physical revision once across all selected runs."""
        if not ids:
            return
        with self._open(next(iter(ids))) as (db, _):
            seqs = sorted(self._generation(db, run) for run in ids)
            fingerprint = "payload" if self._has_payload(db) else "NULL AS payload"
            for row in db.execute(f"SELECT path,first,end,kind,location,size,digest,{fingerprint} FROM versions"):
                self._tick()
                index = bisect_left(seqs, row["first"])
                if index == len(seqs) or (row["end"] is not None and seqs[index] >= row["end"]):
                    continue
                yield row

    def kept_size(self, ids):
        size = count = 0
        for row in self._kept(ids):
            if row["kind"]:
                size += row["size"]
                count += 1
        return size, count

    def validate_kept(self, ids: set[str], *, read_data=False, progress=None):
        """Check each necessary payload once, even when shared by many runs."""
        for row in self._kept(ids):
            location = self._location(row)
            if row["kind"]:
                st = self.tree.info(location)
                _regular(st, location)
                _require(st.st_size == row["size"], f"Backup file size changed: {location}")
                if read_data or _payload(_meta(st)) != row["payload"]:
                    _require(self._hash(location, progress=progress) == row["digest"],
                             f"Backup file checksum mismatch: {location}")
                    if progress:
                        progress.complete()
            elif row["end"] is None:
                with self.tree.directory(location):
                    pass

    def verify(self, run_id):
        self.validate_kept({run_id}, read_data=True)

    def sample(self, run_id):
        """Restore a bounded random selection without writing on either drive."""
        self._tick(True)
        limit = min(_SAMPLE_LIMIT, shutil.disk_usage(_SAMPLE_DIR).free - _SAMPLE_RESERVE)
        _require(limit > 0, "Not enough temporary space for a test restore.")
        selected = []
        with self._open(run_id) as (db, seq):
            # Reservoir sampling is uniform, uses constant space, and avoids
            # sorting hundreds of thousands of catalog rows by a random key.
            rows = db.execute("""SELECT * FROM versions WHERE kind=1 AND first<=?
                AND (end IS NULL OR end>?) AND size BETWEEN 1 AND ?""", (seq, seq, limit))
            for seen, row in enumerate(rows, 1):
                self._tick()
                if seen <= _SAMPLE_COUNT:
                    selected.append(row)
                else:
                    index = secrets.randbelow(seen)
                    if index < _SAMPLE_COUNT:
                        selected[index] = row
            if not selected and str(self.source) in localfolders.ROOTS:
                if db.execute("""SELECT 1 FROM versions WHERE kind=1 AND first<=?
                        AND (end IS NULL OR end>?) LIMIT 1""", (seq, seq)).fetchone() is None:
                    return dict(files=0, bytes=0)
        _require(selected, "No nonempty file fits the test restore limit.")
        total = 0
        for row in selected:
            self._tick(True)
            _require(shutil.disk_usage(_SAMPLE_DIR).free >= row["size"] + _SAMPLE_RESERVE,
                     "Not enough temporary space for a test restore.")
            _require(isinstance(row["digest"], str) and re.fullmatch("[a-f0-9]{64}", row["digest"]))
            # TemporaryFile uses O_TMPFILE or immediately unlinks its name on
            # Linux. Even a process exit cannot leave a named copy of user data.
            with tempfile.TemporaryFile(dir=_SAMPLE_DIR, buffering=0) as stream:
                _require(os.fstat(stream.fileno()).st_nlink == 0, "Unsafe test restore workspace.")
                self._copy(self.tree, self._location(row), _SampleTarget(stream), "sample",
                           _row_meta(row), expected=row["digest"])
            total += row["size"]
        self._tick(True)
        return dict(files=len(selected), bytes=total)

    def estimate(self, run_id, block, *, include_files=False):
        _require(type(block) is int and block > 0, "Invalid destination block size.")
        with self._open(run_id) as (db, seq):
            total = allocated = items = largest = files = 0
            for row in self._rows(db, seq):
                self._tick()
                size = row["size"]
                total += size
                allocated += ((size + block - 1) // block * block) if row["kind"] else block
                items += 1
                files += int(bool(row["kind"]))
                largest = max(size, largest)
            estimate = dict(bytes=total, allocated=allocated, items=items, largest=largest)
            if include_files:
                estimate["files"] = files
            return estimate

    def restore(self, run_id, out: Path, *, progress=None):
        """Materialize one generation from the target alone, without replacing files."""
        target = _Tree(out)
        _require(not (target.path.is_relative_to(self.root) or self.root.is_relative_to(target.path)),
                 "Restore and backup folders overlap.")
        with target.directory() as fd:
            existing = os.listdir(fd)
        _require(not existing or existing == ["lost+found"], "Restore folder must be empty.")
        if existing:
            with target.directory("lost+found") as fd:
                _require(not os.listdir(fd), "Restore folder must be empty.")
        with self._open(run_id) as (db, seq):
            for row in self._rows(db, seq):
                self._tick()
                path = row["path"]
                if row["kind"]:
                    self._copy(self.tree, self._location(row), target, path,
                               _row_meta(row), expected=row["digest"],
                               progress=progress.advance if progress else None,
                               readback=progress.readback if progress else None)
                    if progress:
                        progress.complete()
                elif path not in existing:
                    target.mkdir(path)
            # Apply directory times and permissions after writing their children.
            for row in db.execute("""SELECT path,mode,mtime FROM versions WHERE kind=0 AND
                    first<=? AND (end IS NULL OR end>?) ORDER BY path DESC""", (seq, seq)):
                self._tick()
                with target.directory(row["path"]) as fd:
                    _set_mtime(fd, _read_time(row["mtime"]))
                    os.fchmod(fd, row["mode"])
            target.flush()
