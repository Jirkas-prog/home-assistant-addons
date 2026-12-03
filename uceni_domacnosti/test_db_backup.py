import io
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from db_backup import send_database


class DownloadHandler:
    def __init__(self):
        self.headers = {}
        self.wfile = io.BytesIO()

    def send_response(self, status):
        self.status = status

    def send_header(self, name, value):
        self.headers[name] = value

    def end_headers(self):
        pass


class DatabaseDownloadTest(unittest.TestCase):
    def test_download_includes_committed_wal_and_excludes_unfinished_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            live = Path(directory) / "live.sqlite"
            class App:
                def connect(self):
                    return sqlite3.connect(live)

            with closing(sqlite3.connect(live)) as writer:
                writer.execute("PRAGMA journal_mode=WAL")
                writer.execute("CREATE TABLE messages (text TEXT)")
                writer.execute("INSERT INTO messages VALUES ('confirmed')")
                writer.commit()
                writer.execute("INSERT INTO messages VALUES ('in progress')")
                handler = DownloadHandler()
                send_database(handler, App())
                writer.rollback()

            restored = Path(directory) / "download.sqlite"
            restored.write_bytes(handler.wfile.getvalue())
            self.assertEqual(handler.status, 200)
            self.assertEqual(handler.headers["Cache-Control"], "no-store")
            self.assertEqual(int(handler.headers["Content-Length"]), restored.stat().st_size)
            self.assertTrue(handler.headers["Content-Disposition"].endswith('.sqlite"'))
            with closing(sqlite3.connect(restored)) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
                self.assertEqual(db.execute("SELECT text FROM messages").fetchall(), [("confirmed",)])
