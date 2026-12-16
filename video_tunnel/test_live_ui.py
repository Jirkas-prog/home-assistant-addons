import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import activity
import computers
import monitor
import webui


class LiveUi(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.core = SimpleNamespace(LOCK=threading.Lock(), managed=lambda slug: self.folder / slug)
        self.peer = dict(address="192.168.1.23:5050", secret="test-key")
        self.book = dict(peers={"pc": self.peer}, plans={"main": {"order": ["pc"]}})
        self.main = self.folder / "main"
        self.main.mkdir()

    def recording(self):
        rec = activity.Recording(self.main, "pc", "clip.mp4", 17, lambda: "/media/private/clip.mp4")
        self.addCleanup(rec.close)
        self.assertIsNotNone(rec.db)
        rec.update(3)
        return rec

    def test_disconnect_does_not_hide_fresh_local_progress_or_invent_availability(self):
        reading = {"videos": [{"position": 11}]}
        with patch.object(monitor.live, "snapshot", return_value={"pc": {
                "state": "stale", "healthy": False, "retrying": True, "activityStale": True}}):
            row = webui.live_status(self.book, lambda book: {"pc": reading})["pc"]
        self.assertEqual(row["activity"], reading)
        self.assertFalse(row["activityStale"])
        self.assertEqual(row["state"], "stale")
        self.assertTrue(row["retrying"])
        self.assertFalse(row["healthy"])
        self.assertNotIn("ready", row)

    def test_live_gap_never_relabels_cached_data_as_fresh_and_completion_does_clear(self):
        live = monitor.Monitor()
        live.remember("pc", (self.peer["address"], self.peer["secret"]), time.monotonic(),
                      {"state": "connected", "ready": True}, {"videos": [{"id": "previous"}]})
        with patch.object(monitor, "live", live):
            for failed in (Mock(return_value={}), Mock(side_effect=sqlite3.OperationalError("locked")),
                           Mock(side_effect=OSError("unavailable"))):
                row = webui.live_status(self.book, failed)["pc"]
                self.assertTrue(row["healthy"])
                self.assertTrue(row["activityStale"])
                self.assertNotIn("activity", row)
            row = webui.live_status(self.book, lambda book: {"pc": {"videos": []}})["pc"]
            self.assertFalse(row["activityStale"])
            self.assertEqual(row["activity"]["videos"], [])
        self.assertEqual(live.snapshot(self.book["peers"])["pc"]["activity"]["videos"][0]["id"], "previous")

    def test_compact_is_scoped_to_live_fields_with_no_history_or_paths(self):
        rec = self.recording()
        mappings = webui.path_mappings({"windows_paths": [{"source": "/media", "destination": "W:/"}]})
        full = webui.conversions(self.core, self.book, mappings)["main"]
        compact = webui.conversions(self.core, self.book, mappings, compact=True)["main"]
        fields = ("id", "name", "duration", "position", "elapsed", "eta", "peer", "skipping", "canSkip")
        self.assertEqual(set(compact), {"videos", "waiting", "completedLastHour"})
        self.assertEqual(compact["completedLastHour"], 0)
        self.assertEqual(set(compact["videos"][0]), set(fields))
        self.assertEqual(compact["videos"][0]["id"], rec.id)
        self.assertEqual(compact["videos"][0]["position"], 3)
        self.assertEqual(compact["videos"][0]["canSkip"], full["videos"][0]["canSkip"])
        self.assertNotIn("private", json.dumps(compact))
        self.assertEqual(full["videos"][0]["windows_path"], r"W:\private\clip.mp4")
        self.assertIn("history", full)
        rec.update(17, "done")
        self.assertEqual(webui.conversions(self.core, self.book, mappings, compact=True)["main"],
                         {"videos": [], "waiting": [], "completedLastHour": 1})

    def test_completed_last_hour_includes_all_devices_without_history_cap_or_extrapolation(self):
        rec = self.recording()
        now = time.time()
        with rec.db:
            rec.db.executemany("INSERT INTO work VALUES (?,?,?,?,?)", [
                ("pc", now-5, now-1, 2, 1)] * 201 + [
                ("@local", now-4000, now, 10, 1), ("former-pc", now-3700, now-3599, 8, 1),
                ("pc", now-4000, now-3600, 20, 1), ("pc", now, now+1, 1, 1),
                ("pc", now-10, now-1, 1, 0)])
        with patch.object(activity.time, "time", return_value=now), \
                patch.object(activity, "history_rows", side_effect=AssertionError("history read")):
            row = webui.conversions(self.core, self.book, [], compact=True)["main"]
        self.assertEqual(row["completedLastHour"], 203)

    def test_waiters_are_visible_to_the_offloading_page_only_and_do_not_affect_progress(self):
        rec = self.recording()
        with activity.Waiting(self.main, "queued.mp4") as item:
            item.update("AtCapacity", [{"id":"pc","name":"PC","reason":"EncoderExit:1","tries":2,"detail":"EncoderInit",
                                        "secret":"sensitive","path":"/media/private"}], peer="pc")
            full = webui.conversions(self.core, self.book, [])["main"]
            with patch.object(activity, "history_rows", side_effect=AssertionError("history read")):
                compact = webui.conversions(self.core, self.book, [], compact=True)["main"]
            for value in (full, compact):
                self.assertEqual([row["id"] for row in value["videos"]], [rec.id])
                self.assertEqual([row["id"] for row in value["waiting"]], [item.id])
                pending = value["waiting"][0]
                self.assertEqual(set(pending), {"id","name","elapsed","reason","peer","failures"})
                self.assertEqual((pending["name"],pending["peer"],pending["reason"]), ("queued.mp4","pc","AtCapacity"))
                self.assertEqual(pending["failures"], [{"id":"pc","name":"PC","reason":"EncoderExit:1",
                                                        "tries":2,"detail":"EncoderInit"}])
            self.assertNotIn("sensitive", json.dumps(compact))
            self.assertNotIn("private", json.dumps(compact))
            self.assertEqual(activity.running_counts(self.main), {"pc":1})
            self.assertFalse(activity.request_skip([self.main],item.id))
            self.assertNotIn("queued.mp4", json.dumps(activity.snapshots([self.main], ["@local","pc"])))
        self.assertEqual(webui.conversions(self.core, self.book, [], compact=True)["main"]["waiting"], [])

    def test_older_router_keeps_running_metrics_without_reporting_false_waiting_count(self):
        rec = self.recording()
        rec.db.execute("DROP TABLE waiting")
        for compact in (True, False):
            view = webui.conversions(self.core, self.book, [], compact=compact)["main"]
            self.assertIsNone(view["waiting"])
            self.assertEqual([v["id"] for v in view["videos"]], [rec.id])
        with activity.Waiting(self.main, "next.mp4") as item:
            item.update("SoloBusy")
            view = webui.conversions(self.core, self.book, [], compact=True)["main"]
            self.assertEqual([v["id"] for v in view["waiting"]], [item.id])

    def test_fresh_setup_is_idle_then_disappearing_db_is_stale_until_recovery(self):
        def compact():
            return webui.conversions(self.core, self.book, [], compact=True)["main"]
        self.assertEqual(compact(), {"videos": [], "waiting": [], "completedLastHour": 0})
        rec = self.recording()
        rec.close()
        self.assertEqual(compact()["videos"][0]["id"], rec.id)
        path = self.main / activity.DB
        moved = path.rename(self.main / "away")
        self.assertEqual(compact(), {"stale": True})
        self.assertEqual(activity.snapshots([self.main], ["pc"]), {})
        moved.rename(path)
        self.assertEqual(compact()["videos"][0]["id"], rec.id)

    def test_plan_failures_do_not_blank_other_computers_or_block_first_pairing(self):
        rec = self.recording()
        self.book["peers"].update({key: {} for key in ("fresh", "busy", "missing")})
        for key in ("fresh", "busy", "missing"):
            self.book["plans"][key] = {"order": [key]}
            (self.folder / key).mkdir()
        (self.folder / "busy" / "last.json").write_text("{}")
        self.book["plans"]["missing"]["order"].append("pc")
        self.core.managed = lambda slug: None if slug == "missing" else self.folder / slug
        with patch.object(webui, "ThreadingHTTPServer"), patch.object(computers, "initialize"), \
                patch.object(threading, "Thread") as thread, patch.object(webui.Path, "exists", return_value=False):
            webui.serve(self.core)
            readings = next(c.kwargs["args"][1] for c in thread.call_args_list
                            if c.kwargs["target"] == monitor.live.run)
        result = readings(self.book)
        self.assertEqual(result["pc"]["videos"][0]["id"], rec.id)
        self.assertEqual(result["fresh"]["videos"], [])
        self.assertNotIn("missing", result)
        self.assertNotIn("busy", result)
        views = webui.conversions(self.core, self.book, [], compact=True)
        self.assertEqual(views["main"]["videos"][0]["id"], rec.id)
        self.assertEqual(views["missing"], {"stale": True})
        self.assertEqual(views["busy"], {"stale": True})

    def test_corrupt_attempts_neither_hide_progress_nor_expand_history_audience(self):
        job = self.recording()
        activity.save_result(self.main, "private.mp4", "PC", "pc", time.monotonic(), 400, 200, "Done", [])
        for raw in ("not json", "null", "{}", '[[], 0, {"id": []}]'):
            with job.db:
                job.db.execute("UPDATE history SET attempts=?", (raw,))
            rows = activity.snapshots([self.main], ["pc", "other"])
            self.assertEqual(rows["pc"]["videos"][0]["id"], job.id)
            self.assertEqual(rows["pc"]["history"][0]["attempts"], [])
            self.assertEqual(rows["other"]["history"], [])

    def test_capacity_is_reported_without_starting_an_extra_test_job(self):
        self.peer.update(limit=4, drain=False)
        with patch.object(computers, "registry", return_value=self.book), \
                patch.object(monitor, "poll", return_value={"state":"connected","ready":True,"jobs":4}), \
                patch("encoder_check.verify") as encode:
            for action in ("probePeer", "samplePeer"):
                result = webui.handle(self.core, {"action":action,"id":"pc"})
                self.assertEqual(result, {"message":"reachableFull","jobs":4,"limit":4})
            encode.assert_not_called()

    def test_explicit_pause_precedes_full_and_idle_states(self):
        reading = {"state":"connected","ready":False,"jobs":4}
        self.assertEqual(computers.admission({"limit":4,"drain":True},reading), {"message":"reachableDrained"})
        self.assertEqual(computers.admission({"limit":4},reading)["message"],"reachableFull")
        self.assertEqual(computers.admission({"limit":5},reading)["message"],"reachablePaused")
        self.assertEqual(computers.admission({"limit":5},dict(reading,ready=True))["message"],"reachable")

    def test_probe_snapshots_under_lock_and_releases_it_before_network_io(self):
        def registry():
            self.assertTrue(self.core.LOCK.locked())
            return self.book
        def remote(peer):
            self.assertFalse(self.core.LOCK.locked())
            self.assertIsNot(peer, self.peer)
            self.assertEqual(peer, self.peer)
            return {"state": "connected", "ready": False}
        with patch.object(computers, "registry", side_effect=registry), patch.object(monitor, "poll", side_effect=remote):
            result = webui.handle(self.core, {"action": "probePeer", "id": "pc"})
        self.assertEqual(result, {"message": "reachablePaused"})
        self.assertFalse(self.core.LOCK.locked())
