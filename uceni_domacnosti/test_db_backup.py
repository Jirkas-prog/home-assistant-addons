import io
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from db_backup import MANUAL_NAME, ManualBackup, send_database
from learning import Learning
from rules import TeachingError
from test_learning import MockCore, example_options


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
    def test_disconnect_removes_temporary_database_and_closes_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            class App:
                def connect(self):
                    db = sqlite3.connect(":memory:")
                    db.execute("CREATE TABLE example (name TEXT)")
                    return db

            class Disconnected:
                def write(self, data):
                    raise BrokenPipeError()

            handler = DownloadHandler()
            handler.wfile = Disconnected()
            create_temp = tempfile.TemporaryDirectory
            with patch("db_backup.TemporaryDirectory", lambda **options: create_temp(dir=directory, **options)):
                send_database(handler, App())
            self.assertEqual(list(Path(directory).iterdir()), [])
            self.assertEqual(handler.status, 200)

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


class StoredBackupTest(unittest.TestCase):
    def setUp(self):
        private=tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.root=Path(private.name)
        self.core=MockCore()
        self.app=Learning(self.root/"learning.sqlite",example_options(),self.core)
        self.store=ManualBackup(self.app)

    def test_create_update_and_reopen_use_the_metadata_of_the_stored_snapshot(self):
        self.assertEqual(self.store.status(),{"backup":None})
        with self.assertRaises(TeachingError):
            self.store.download(DownloadHandler())
        first=self.store.save({"previous":None})["backup"]
        self.assertEqual((first["revision"],first["records"]),(0,0))
        p=self.app.chat({"text":self.app.state()["example"],"base_revision":0},True)["proposal"]
        self.app.confirm({"base_revision":0,"proposal_id":p["id"]})
        self.assertEqual(ManualBackup(self.app).status()["backup"],first)
        path=self.root/"backups"/MANUAL_NAME
        self.assertEqual(first["size"],path.stat().st_size)
        if os.name=="posix":
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
        download=DownloadHandler()
        self.store.download(download)
        self.assertEqual(download.wfile.getvalue(),path.read_bytes())
        self.assertEqual(download.headers["Content-Disposition"],'attachment; filename="knowledge-manual.sqlite"')
        with self.assertRaises(TeachingError) as err:
            self.store.save({"previous":None})
        self.assertEqual(err.exception.status,409)
        updated=self.store.save({"previous":first["id"]})["backup"]
        self.assertNotEqual(first["id"],updated["id"])
        self.assertEqual((updated["revision"],updated["records"]),(1,1))
        reopened=ManualBackup(Learning(self.root/"learning.sqlite",example_options(),self.core))
        self.assertEqual(reopened.status()["backup"],updated)
        self.assertEqual(list(path.parent.iterdir()),[path])
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(),[("ok",)])
            self.assertEqual(db.execute("SELECT name FROM learned_records").fetchone()[0],p["rule"]["name"])
        self.assertEqual(self.core.writes,["POST"])

    def test_failed_checks_or_atomic_replace_preserve_old_copy_and_remove_temporary_files(self):
        first=self.store.save({"previous":None})["backup"]
        original=self.store.path.read_bytes()
        failures=["db_backup.os.replace","db_backup.os.fsync"]
        if os.name=="posix":
            failures.append("db_backup.sync_directory")
        for target in failures:
            with self.subTest(target=target),patch(target,side_effect=OSError("storage failure")),self.assertRaises(OSError):
                self.store.save({"previous":first["id"]})
            self.assertEqual(self.store.path.read_bytes(),original)
            self.assertEqual(list(self.store.path.parent.iterdir()),[self.store.path])
            self.assertEqual(self.store.status()["backup"],first)
        # A previous process may have stopped before it could unlink its unfinished copy.
        self.store.path.with_suffix(".pending").write_bytes(b"unfinished snapshot")
        restored=self.store.save({"previous":first["id"]})
        self.assertEqual(restored["backup"]["revision"],0)
        self.assertEqual(list(self.store.path.parent.iterdir()),[self.store.path])

    def test_foreign_key_damage_cannot_overwrite_a_good_copy(self):
        first=self.store.save({"previous":None})["backup"]
        original=self.store.path.read_bytes()
        with closing(sqlite3.connect(self.app.path)) as db,db:
            db.execute("INSERT INTO record_lights VALUES('missing','light_1','on',0)")
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(),("ok",))
        with self.assertRaises(sqlite3.DatabaseError):
            self.store.save({"previous":first["id"]})
        self.assertEqual(self.store.path.read_bytes(),original)
        self.assertEqual(self.store.status()["backup"],first)

    def test_duplicate_concurrent_save_fails_without_blocking_normal_app_reads(self):
        started,release=threading.Event(),threading.Event()
        original=self.app.connect
        def delayed():
            started.set()
            if not release.wait(5):
                raise TimeoutError()
            return original()
        result=[]
        with patch.object(self.app,"connect",side_effect=delayed):
            worker=threading.Thread(target=lambda:result.append(self.store.save({"previous":None})))
            worker.start()
            try:
                self.assertTrue(started.wait(5))
                with self.assertRaises(TeachingError) as err:
                    self.store.save({"previous":None})
                self.assertEqual(err.exception.status,409)
                with closing(original()) as source:
                    self.assertEqual(source.execute("SELECT COUNT(*) FROM versions").fetchone()[0],0)
            finally:
                release.set()
                worker.join(10)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(result),1)
        self.assertEqual(self.store.status(),result[0])

    def test_only_the_fixed_location_and_reviewed_version_can_be_requested(self):
        for body in ({},{"previous":31},{"previous":None,"file":"another.sqlite"}):
            with self.subTest(body=body),self.assertRaises(ValueError):
                self.store.save(body)
        self.assertFalse(self.store.path.exists())
