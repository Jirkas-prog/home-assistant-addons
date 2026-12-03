"""Download a consistent SQLite snapshot through the existing admin ingress."""
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
from shutil import copyfileobj
import sqlite3
from tempfile import TemporaryDirectory
from threading import Lock

from rules import TeachingError


MANUAL_NAME = "knowledge-manual.sqlite"


def sync_directory(path):
    if os.name == "posix":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def send_sqlite(handler, snapshot, name):
    handler.send_response(200)
    handler.send_header("Content-Type", "application/vnd.sqlite3")
    handler.send_header("Content-Disposition", f'attachment; filename="{name}"')
    handler.send_header("Content-Length", str(os.fstat(snapshot.fileno()).st_size))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    try:
        copyfileobj(snapshot, handler.wfile, length=64 * 1024)
    except (BrokenPipeError, ConnectionResetError):
        return


def send_database(handler, app):
    with TemporaryDirectory(prefix="teaching-backup-") as directory:
        path = Path(directory) / "knowledge.sqlite"
        with closing(app.connect()) as source, closing(sqlite3.connect(path)) as destination:
            source.backup(destination, pages=128)
        name = datetime.now(timezone.utc).strftime("naucit-domacnost-%Y%m%d-%H%M%SZ.sqlite")
        with path.open("rb") as snapshot:
            send_sqlite(handler, snapshot, name)


class ManualBackup:
    def __init__(self, app):
        self.app = app
        self.path = Path(app.path).parent / "backups" / MANUAL_NAME
        self.lock = Lock()

    @staticmethod
    def describe(path):
        stat = path.stat()
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
            revision = db.execute("SELECT COALESCE(MAX(rev),0) FROM versions").fetchone()[0]
            count = db.execute("SELECT COUNT(*) FROM learned_records").fetchone()[0]
        return {"id":f"{stat.st_ino:x}-{stat.st_mtime_ns:x}", "path":"/data/backups/"+MANUAL_NAME,
                "created_at":datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                "size":stat.st_size, "revision":revision, "records":count}

    def current(self):
        try:
            return self.describe(self.path)
        except FileNotFoundError:
            return None

    def status(self):
        with self.lock:
            return {"backup":self.current()}

    @staticmethod
    def clear_temporary(path):
        for suffix in ("", "-journal", "-shm", "-wal"):
            Path(str(path)+suffix).unlink(missing_ok=True)

    def publish(self, verified, existing):
        if os.name != "posix":
            os.replace(verified, self.path)
            return
        # A hard link keeps the previous inode available if persisting the rename fails.
        prior = self.path.with_suffix(".previous")
        prior.unlink(missing_ok=True)
        if existing:
            os.link(self.path, prior)
        try:
            os.replace(verified, self.path)
        except OSError:
            prior.unlink(missing_ok=True)
            raise
        try:
            sync_directory(self.path.parent)
        except OSError:
            if existing:
                os.replace(prior, self.path)
            else:
                self.path.unlink()
            sync_directory(self.path.parent)
            raise
        prior.unlink(missing_ok=True)

    def save(self, body):
        if set(body)!={"previous"} or body["previous"] is not None and not isinstance(body["previous"],str):
            raise ValueError("Invalid manual backup request")
        if not self.lock.acquire(blocking=False):
            raise TeachingError("Ukládání právě probíhá. Obnovte stav kopie.", "A backup is in progress. Refresh its status.",409)
        try:
            current = self.current()
            if body["previous"] != (current or {}).get("id"):
                raise TeachingError("Uložená kopie se mezitím změnila. Obnovte její stav.",
                                    "The stored copy has changed. Refresh its status.",409)
            if not self.path.parent.exists():
                self.path.parent.mkdir(mode=0o700)
                sync_directory(self.path.parent.parent)
            # Only this app writes the fixed temporary file, including after an interrupted restart.
            temporary = self.path.with_suffix(".pending")
            self.clear_temporary(temporary)
            fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
            try:
                with closing(self.app.connect()) as source, closing(sqlite3.connect(temporary)) as destination:
                    source.backup(destination, pages=128)
                    destination.execute("PRAGMA journal_mode=DELETE")
                    if destination.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                        raise sqlite3.DatabaseError("Snapshot integrity check failed")
                    if destination.execute("PRAGMA foreign_key_check").fetchone() is not None:
                        raise sqlite3.DatabaseError("Snapshot contains broken references")
                with temporary.open("r+b") as file:
                    os.fsync(file.fileno())
                info = self.describe(temporary)
                self.publish(temporary, current is not None)
                return {"backup": info}
            finally:
                self.clear_temporary(temporary)
        finally:
            self.lock.release()

    def download(self, handler):
        with self.lock:
            try:
                snapshot = self.path.open("rb")
            except FileNotFoundError:
                raise TeachingError("Uložená kopie zatím neexistuje.", "No stored copy exists yet.",404) from None
        with snapshot:
            send_sqlite(handler, snapshot, MANUAL_NAME)
