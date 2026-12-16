import json
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import activity
import computers
import monitor
import queue_limit
import studio
import webui


class SummaryApi(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "main_immich"
        self.folder.mkdir()
        self.book = {"peers": {"pc": {"address": "192.168.1.2:5050", "secret": "PRIVATE"}},
                     "plans": {"main_immich": {"order": ["pc"]}}}
        self.core = SimpleNamespace(managed=Mock(side_effect=lambda slug: self.root / slug))
        for context in (patch.object(studio, "ROOT", self.root / "settings"),
                        patch.object(computers, "registry", return_value=self.book),
                        patch.object(queue_limit, "states", {}), patch.object(monitor, "live", monitor.Monitor())):
            context.start()
            self.addCleanup(context.stop)
        # Exercise the actual dispatch without creating any listeners or worker threads.
        with patch.object(webui, "ThreadingHTTPServer") as http, patch.object(webui.threading, "Thread"), \
                patch.object(computers, "initialize"), patch.object(Path, "exists", return_value=False):
            webui.serve(self.core)
            handler = http.call_args.args[1]
        self.request = handler.__new__(handler)
        self.request.client_address = ("172.30.32.2", 1234)
        self.request.json = lambda status, value: (status, value)
        self.request.send_error = lambda status: (status, None)

    def get(self, path, status=200):
        self.request.path = path
        code, result = self.request.do_GET()
        self.assertEqual(code, status)
        return result

    def job(self, peer, name="PRIVATE.mp4"):
        rec = activity.Recording(self.folder, peer, name, 25, lambda: "/media/PRIVATE/" + name)
        self.addCleanup(rec.close)
        self.assertIsNotNone(rec.db)
        return rec

    def test_summary_reads_only_counts_and_projects_safe_metadata(self):
        local = self.job("@local")
        for _ in range(3):
            self.job("pc")
        self.job("PRIVATE-unknown-peer")
        expired = self.job("pc")
        with expired.db:
            expired.db.execute("UPDATE running SET seen=0 WHERE id=?", (expired.id,))
        queue_limit.states["main_immich"] = {"actual": 6, "reason": "PRIVATE"}
        studio.write("settings", {"guards": {"retry": {"enabled": True, "minutes": 9}},
                                  "scripts": {"rule": {"name": "Rotation", "interval": 12, "enabled": True,
                                                       "params": {"PRIVATE": 1}, "code": "PRIVATE",
                                                       "description": "PRIVATE"},
                                              "new": {"name": "New", "enabled": False, "interval": 1}}})
        studio.write("results", {"rule": {"ok": False, "at": 54, "output": "PRIVATE"}, "deleted": {"at": 51}})
        studio.write("agent-retry", {"seen": 1234, "state": "normal", "mode": "on", "count": 3,
                                     "minutes": 5, "events": ["PRIVATE"], "error": "PRIVATE"})
        monitor.live.remember("pc", ("192.168.1.2:5050", "PRIVATE"), time.monotonic(),
                              {"state": "connected", "jobs": 3, "ready": True, "rttMs": 420},
                              {"videos": [{"name": "PRIVATE", "id": local.id}]})
        queries = []
        connect = sqlite3.connect
        def trace(*args, **kwargs):
            db = connect(*args, **kwargs)
            db.set_trace_callback(queries.append)
            return db
        with patch.object(activity, "snapshots", side_effect=AssertionError("full snapshot")), \
                patch.object(sqlite3, "connect", side_effect=trace):
            data = self.get("/api/summary")
        self.assertEqual(len(queries), 1)
        self.assertIn("SELECT peer,COUNT(*) FROM running", queries[0])
        self.assertEqual(set(data), {"peers", "limits", "encoders", "guards", "scripts"})
        self.assertEqual(data["limits"], {"main_immich": 6})
        self.assertEqual(data["encoders"]["main_immich"], {"counts": {"@local": 1, "pc": 3}})
        self.assertTrue(data["peers"]["pc"]["healthy"])
        self.assertEqual(data["peers"]["pc"]["rttMs"], 420)
        self.assertNotIn("activity", data["peers"]["pc"])
        self.assertEqual(data["guards"]["retry"]["minutes"], 9)
        self.assertEqual(data["guards"]["retry"]["count"], 3)
        self.assertEqual(data["guards"]["retry"]["seen"], 1234)
        self.assertFalse(data["guards"]["recovery"]["enabled"])
        self.assertIsNone(data["guards"]["recovery"]["state"])
        self.assertEqual(data["scripts"]["rule"],
                         {"name": "Rotation", "enabled": True, "interval": 12, "at": 54, "ok": False})
        self.assertIsNone(data["scripts"]["new"]["at"])
        self.assertIsNone(data["scripts"]["new"]["ok"])
        self.assertNotIn("deleted", data["scripts"])
        self.assertNotIn("PRIVATE", json.dumps(data))
        self.assertNotIn(local.id, json.dumps(data))

    def test_local_detail_excludes_remote_jobs_history_and_rolling_totals(self):
        with patch.object(activity.time, "time", return_value=100):
            local = self.job("@local", "local.mp4")
            remote = self.job("pc", "remote.mp4")
        with patch.object(activity.time, "time", return_value=110):
            local.update(5)
            remote.update(20)
            for peer in ("@local", "pc"):
                activity.save_result(self.folder, peer + ".mp4", "engine", peer, time.monotonic(),
                                     50, 25, "Done", [])
            view = self.get("/api/local?slug=main_immich")
            aggregate = self.get("/api/conversions")["main_immich"]
        self.assertEqual(set(view), {"videos", "averages", "coverage", "history"})
        self.assertEqual([v["name"] for v in view["videos"]], ["local.mp4"])
        self.assertEqual([row["name"] for row in view["history"]], ["@local.mp4"])
        self.assertEqual(view["coverage"], 10)
        self.assertEqual(view["averages"][0]["realtime"], .5)
        self.assertEqual(len(aggregate["videos"]), 2)
        self.assertEqual(len(aggregate["history"]), 2)

    def test_old_schema_and_stale_instances_are_independent(self):
        with closing(sqlite3.connect(self.folder / activity.DB)) as db:
            db.executescript("""
                CREATE TABLE peers (id TEXT, since REAL);
                CREATE TABLE running (id TEXT, peer TEXT, name TEXT, duration REAL, position REAL, seen REAL);
                CREATE TABLE work (peer TEXT, start REAL, end REAL, media REAL, completed INTEGER);
                INSERT INTO peers VALUES ('@local', 60);
                INSERT INTO running VALUES ('test', '@local', 'old.mp4', 15, 2, 75);
                INSERT INTO work VALUES ('@local', 60, 75, 2, 0);
            """)
        self.book["plans"]["missing_immich"] = {"order": []}
        with patch.object(activity.time, "time", return_value=100):
            data = self.get("/api/summary")
            view = self.get("/api/local?slug=main_immich")
        self.assertEqual(data["encoders"]["main_immich"], {"counts": {"@local": 1}})
        self.assertEqual(data["encoders"]["missing_immich"], {"stale": True})
        self.assertIsNone(data["limits"]["main_immich"])
        self.assertEqual(view["history"], [])
        self.assertIsNone(view["videos"][0]["eta"])
        self.assertFalse(view["videos"][0]["canSkip"])
        self.assertEqual(self.get("/api/local?slug=missing_immich"), {"stale": True})

    def test_fresh_install_idle_and_later_unreadable_is_stale(self):
        self.assertEqual(self.get("/api/summary")["encoders"]["main_immich"], {"counts": {}})
        self.assertEqual(self.get("/api/local?slug=main_immich")["videos"], [])
        self.job("pc").close()
        self.get("/api/summary")
        (self.folder / activity.DB).rename(self.folder / "lost")
        self.assertEqual(self.get("/api/summary")["encoders"]["main_immich"], {"stale": True})
        self.assertEqual(self.get("/api/local?slug=main_immich"), {"stale": True})

    def test_slug_validation_and_ingress_gate_run_before_any_folder_access(self):
        for query in ("", "slug=", "slug=main_immich&slug=other", "slug=unknown_immich", "slug=..%2Fetc"):
            self.assertEqual(self.get("/api/local?" + query, 400), {"error": "invalid"})
        self.request.client_address = ("127.0.0.1", 1)
        self.get("/api/local?slug=main_immich", 403)
        self.get("/api/summary", 403)
        self.core.managed.assert_not_called()
