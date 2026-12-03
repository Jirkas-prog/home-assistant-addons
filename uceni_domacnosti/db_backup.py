"""Download a consistent SQLite snapshot through the existing admin ingress."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from shutil import copyfileobj
import sqlite3
from tempfile import TemporaryDirectory


def send_database(handler, app):
    with TemporaryDirectory(prefix="teaching-backup-") as directory:
        path = Path(directory) / "knowledge.sqlite"
        with closing(app.connect()) as source, closing(sqlite3.connect(path)) as destination:
            source.backup(destination, pages=128)
        name = datetime.now(timezone.utc).strftime("naucit-domacnost-%Y%m%d-%H%M%SZ.sqlite")
        with path.open("rb") as snapshot:
            handler.send_response(200)
            handler.send_header("Content-Type", "application/vnd.sqlite3")
            handler.send_header("Content-Disposition", f'attachment; filename="{name}"')
            handler.send_header("Content-Length", str(path.stat().st_size))
            handler.send_header("Cache-Control", "no-store")
            handler.send_header("X-Content-Type-Options", "nosniff")
            handler.end_headers()
            try:
                copyfileobj(snapshot, handler.wfile, length=64 * 1024)
            except (BrokenPipeError, ConnectionResetError):
                # The browser can cancel after the headers to switch to a direct download.
                return
