import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import sqlite3
from contextlib import closing
import unittest
from pathlib import Path
from unittest.mock import patch

import activity
import route
import webui


class ActivityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def start(self, pc, name, duration, at):
        with patch("activity.time.time", return_value=at):
            job = activity.Recording(self.folder, pc, name, duration)
        self.assertIsNotNone(job.db)
        self.addCleanup(job.close)
        return job

    def write(self, job, position, at, outcome=None):
        with patch("activity.time.time", return_value=at):
            job.update(position, outcome)

    def test_offline_cooldown_shared_only_by_the_same_pairing(self):
        peer = dict(id="paired-device", address="192.0.2.5:5050", secret="test pairing credential")
        child = """
import activity, json, sys
from pathlib import Path
activity.time.time = lambda: 1000
activity.time.monotonic = lambda: 250
activity.mark_offline(Path(sys.argv[1]), json.load(sys.stdin))
"""
        self.assertEqual(activity.offline_seconds(self.folder, peer), 0)
        self.assertFalse((self.folder / activity.DB).exists())
        subprocess.run([sys.executable, "-B", "-c", child, str(self.folder)], cwd=Path(__file__).parent,
                       input=json.dumps(peer), text=True, check=True, timeout=15)
        raw = (self.folder / activity.DB).read_bytes()
        for value in peer.values():
            self.assertNotIn(value.encode(), raw)
        with patch.object(activity, "time") as clock:
            clock.time.return_value, clock.monotonic.return_value = 1004.5, 254.5
            for field in peer:
                replaced = dict(peer, **{field: "different"})
                self.assertEqual(activity.offline_seconds(self.folder, replaced), 0)
                activity.clear_offline(self.folder, replaced)
            self.assertEqual(activity.offline_seconds(self.folder, dict(peer, limit=2)), 10.5)
            clock.time.return_value, clock.monotonic.return_value = 1015, 265
            self.assertEqual(activity.offline_seconds(self.folder, peer), 0)
            activity.mark_offline(self.folder, peer)
            self.assertEqual(activity.offline_seconds(self.folder, peer), 15)
            activity.clear_offline(self.folder, peer)
            self.assertEqual(activity.offline_seconds(self.folder, peer), 0)

    def test_offline_cooldown_fails_open_on_uncertain_clocks_and_db_locks(self):
        peer = dict(id="pc", address="192.0.2.6:5050", secret="test")
        with patch.object(activity, "time") as clock:
            clock.time.return_value, clock.monotonic.return_value = 1000, 250
            activity.mark_offline(self.folder, peer)
            for wall, tick in [(999, 251), (1001, 0), (1010, 251), (float("nan"), 252)]:
                clock.time.return_value, clock.monotonic.return_value = wall, tick
                self.assertEqual(activity.offline_seconds(self.folder, peer), 0)
            clock.time.side_effect = OSError("clock unavailable")
            self.assertEqual(activity.offline_seconds(self.folder, peer), 0)
            clock.time.side_effect = None
            clock.time.return_value, clock.monotonic.return_value = 1002, 252
            self.assertEqual(activity.offline_seconds(self.folder, peer), 13)
            with closing(sqlite3.connect(self.folder / activity.DB)) as db:
                db.execute("BEGIN EXCLUSIVE")
                self.assertEqual(activity.offline_seconds(self.folder, peer), 0)
                activity.mark_offline(self.folder, peer)
                activity.clear_offline(self.folder, peer)
            self.assertEqual(activity.offline_seconds(self.folder, peer), 13)
            self.assertEqual(activity.offline_seconds(self.folder, {}), 0)

    def test_handoff_priority_expires_and_clears_on_progress(self):
        job=self.start("pc", "clip.mp4", 60, 100)
        def view(at):
            return activity.snapshots([self.folder], ["@local"], at, all_videos=True)["@local"]["videos"][0]
        with patch.object(activity.time, "time") as clock, activity.Waiting(self.folder,"next.mp4") as waiting:
            clock.return_value=100
            self.assertFalse(waiting.give_priority())
            job.handoff("NeedAlternative")
            self.assertTrue(waiting.give_priority())
            self.assertEqual(view(100)["handoff"],"NeedAlternative")
            clock.return_value=119
            job.handoff("VerifyEncoder")
            self.assertTrue(waiting.give_priority())
            clock.return_value=120
            self.assertFalse(waiting.give_priority())
            self.assertEqual(view(120)["handoff"],"VerifyEncoder")
            clock.return_value=160
            self.assertFalse(waiting.give_priority())
            clock.return_value=401
            job.update(0)
            job.handoff("NeedAlternative")
            self.assertTrue(waiting.give_priority())
            job.update(0.01)
            self.assertFalse(waiting.give_priority())
            self.assertNotIn("handoff",view(401))
            job.handoff("NeedAlternative")
            job.update(0.01, "aborted")
            self.assertFalse(waiting.give_priority())

    def test_waiting_heartbeats_do_not_count_as_work_and_expire_on_crash(self):
        def view(now):
            return activity.snapshots([self.folder], ["@local"], now, all_videos=True)["@local"]
        with patch.object(activity.time, "time") as clock, activity.Waiting(self.folder,"queued.mp4") as wait:
            clock.return_value=100
            wait.update("SoloBusy")
            clock.return_value=103
            wait.update("SoloBusy")
            self.assertEqual(wait.db.execute("SELECT seen FROM waiting").fetchone()[0],100)
            wait.update("OutageOnly")
            self.assertEqual(wait.db.execute("SELECT seen FROM waiting").fetchone()[0],103)
            clock.return_value=111
            wait.update("OutageOnly")
            row=view(112)
            self.assertEqual((row["videos"], row["history"], row["averages"]), ([], [], []))
            self.assertEqual((row["waiting"][0]["elapsed"],row["waiting"][0]["reason"]), (12,"OutageOnly"))
            self.assertEqual(view(99)["waiting"], [])
            self.assertEqual(view(112+activity.WAIT_EXPIRY)["waiting"], [])
            wait.clear()
            self.assertEqual(view(112)["waiting"], [])
            clock.return_value=115
            wait.update("Retrying")
            self.assertEqual(view(116)["waiting"][0]["elapsed"],16)
        self.assertEqual(view(116)["waiting"], [])

    def test_waiter_survives_transient_db_failure_and_cleans_up_on_exception(self):
        with self.assertRaisesRegex(RuntimeError, "cancel"):
            with activity.Waiting(self.folder, "queued.mp4") as wait:
                with patch.object(activity.sqlite3, "connect", side_effect=sqlite3.OperationalError("locked")):
                    wait.update("Offline")
                wait.update("AtCapacity")
                self.assertEqual(wait.db.execute("SELECT COUNT(*) FROM waiting").fetchone()[0],1)
                raise RuntimeError("cancel")
        self.assertEqual(activity.snapshots([self.folder], ["@local"], all_videos=True)["@local"]["waiting"], [])

    def test_wait_timeout_keeps_safe_attempt_details_without_counting_a_completion(self):
        attempts=[dict(id="pc",name="PC",reason="ConnectionLost",detail="Timeout",tries=2,
                       secret="sensitive",address="hidden",path="/private"),
                  dict(id="other",reason="Offline",detail="password=/private",tries=False)]
        with patch.object(activity.time,"monotonic",return_value=125):
            activity.save_result(self.folder,"pending.mp4","Immich Expander",None,100,500,None,
                                 "WaitTimeout",attempts,"/media/pending.mp4")
        views=activity.snapshots([self.folder], ["@local","pc","unrelated"])
        row=views["@local"]["history"][0]
        self.assertEqual((row["elapsed"],row["result"]), (25,"WaitTimeout"))
        self.assertEqual(row["attempts"],[dict(id="pc",name="PC",reason="ConnectionLost",detail="Timeout",tries=2),
                                           dict(id="other",reason="Offline")])
        self.assertEqual(views["@local"]["averages"],[])
        self.assertIsNone(views["pc"]["history"][0]["source_path"])
        self.assertEqual(views["unrelated"]["history"],[])
        with closing(sqlite3.connect(self.folder/activity.DB)) as db:
            raw=db.execute("SELECT attempts FROM history").fetchone()[0]
        self.assertNotIn("private",raw)
        self.assertNotIn("sensitive",raw)

    def test_exact_source_path_live_history_and_previous_database(self):
        source="/media/archive/Family/Žluťoučký kůň & 1.mp4"
        moved="/media/archive/Other/Žluťoučký kůň & 1.mp4"
        mappings=webui.path_mappings({"windows_paths":[{"source":"/media/archive","destination":"M:/"}]})
        path=source
        job=activity.Recording(self.folder,"pc","clip.mp4",15,lambda:path)
        self.addCleanup(job.close)
        def view(peer="pc"):
            return activity.snapshots([self.folder],[peer],mappings=mappings)[peer]
        self.assertEqual(view()["videos"][0]["source_path"],source)
        self.assertEqual(view()["videos"][0]["windows_path"],"M:\\Family\\Žluťoučký kůň & 1.mp4")
        for invalid in ["/media/archive2/x.mp4","/media/archive/../outside/x","/media/archive/dir\\x.mp4"]:
            self.assertIsNone(activity.windows_path(invalid,mappings))
        path=moved
        job.update(5)
        self.assertEqual(view()["videos"][0]["source_path"],moved)
        job.update(15,"done")
        activity.save_result(self.folder,"clip.mp4","PC","pc",time.monotonic(),100,60,"Done",[{"id":"other"}],moved)
        self.assertEqual(view()["history"][0]["source_path"],moved)
        self.assertIsNone(view("other")["history"][0]["source_path"])
        self.assertEqual(job.db.execute("SELECT COUNT(*) FROM source_paths").fetchone()[0],1)
        job.close()
        with closing(sqlite3.connect(self.folder/activity.DB)) as db:
            db.execute("DROP TABLE source_paths")
        self.assertIsNone(view()["history"][0]["source_path"])

    @unittest.skipUnless(hasattr(os,"O_PATH"), "requires Linux open-file tracking")
    def test_location_follows_inode_on_rename_and_unlink(self):
        src=self.folder/"movie.mp4"
        src.touch()
        with route.original_location(src) as current:
            dest=src.rename(self.folder/"moved.mp4")
            src.touch()
            self.assertEqual(current(),str(dest.resolve()))
            dest.unlink()
            self.assertIsNone(current())

    def test_per_video_and_window_edges(self):
        a = self.start("pc", "First.mp4", 300, 1000)
        b = self.start("pc", "Second.mp4", None, 1000)
        self.write(a, 100, 1050)
        self.write(b, 40, 1050)
        read = activity.snapshots([self.folder], ["pc", "other"], 1050)
        self.assertEqual(len(read["pc"]["videos"]), 2)
        self.assertEqual(read["other"]["averages"], [])
        self.write(a, 200, 1100, "done")
        self.write(b, 50, 1100, "aborted")
        a.close()
        b.close()
        read = activity.snapshots([self.folder], ["pc"], 1130)["pc"]
        self.assertEqual(read["videos"], [])
        self.assertEqual([r["minutes"] for r in read["averages"]], [1,5,10,30,60])
        last_minute = read["averages"][0]
        self.assertEqual(last_minute["per_min"], 1.)
        self.assertAlmostEqual(last_minute["realtime"], (100+10)*.6/60)
        self.assertAlmostEqual(read["averages"][1]["per_min"], 60/130)
        self.assertEqual(activity.snapshots([self.folder], ["pc"], 4700)["pc"]["averages"][-1]["realtime"], 0)

    def test_skip_is_scoped_to_one_live_recording(self):
        a = self.start("first", "same.mp4", 10, 100)
        b = self.start("second", "same.mp4", 10, 100)
        with patch("activity.time.time", return_value=101):
            self.assertFalse(activity.request_skip([self.folder], a.id, peer="second"))
            self.assertTrue(activity.request_skip([self.folder], a.id, peer="first"))
            self.assertTrue(activity.request_skip([self.folder], a.id))
            videos = activity.snapshots([self.folder], ["@local"], all_videos=True)["@local"]["videos"]
            self.assertEqual({v["peer"]:v["skipping"] for v in videos}, {"first":True,"second":False})
            self.assertTrue(a.skipped(finish=True))
            self.assertFalse(activity.request_skip([self.folder], a.id))
            self.assertFalse(b.skipped())
        with patch("activity.time.time", return_value=200):
            self.assertFalse(activity.request_skip([self.folder], b.id))

    def test_skip_does_not_try_another_encoder_or_publish_local_partial(self):
        src, dest = self.folder/"source.mp4", self.folder/"encoded-video"/"output.mp4"
        dest.parent.mkdir()
        src.write_bytes(b"original")
        dest.write_bytes(b"prior output")
        args = ["-i",str(src),"-c:v","libx264",str(dest)]
        def skipped_local(argv, source, location, dest, excluded):
            Path(argv[-1]).write_bytes(b"partial")
            raise route.Skipped()
        with patch.object(route,"ROOT",self.folder), patch.object(route,"local_staged",side_effect=skipped_local) as local:
            self.assertEqual(route.main(args),125)
            (self.folder/"peer.json").write_text('{"enabled":true,"peers":[{"id":"pc"},{"id":"other"}]}')
            with patch.object(route,"encode_peer",side_effect=route.Skipped) as remote:
                self.assertEqual(route.main(args),125)
                self.assertEqual(remote.call_count,1)
            self.assertEqual(local.call_count,1)
        self.assertEqual(list(dest.parent.iterdir()),[dest])
        self.assertEqual((src.read_bytes(),dest.read_bytes()),(b"original",b"prior output"))
        self.assertTrue(all(row["result"]=="Skipped" for row in activity.snapshots([self.folder],["@local"])["@local"]["history"]))

    def test_local_publish_failure_cannot_increment_the_hourly_total(self):
        dest = self.folder/"output.mp4"
        (self.folder/"source.mp4").write_bytes(b"input")
        with patch.object(route, "ROOT", self.folder), patch.object(route, "video_duration", return_value=10), \
                patch.object(route.Progress, "start"), patch.object(subprocess, "Popen") as process:
            process.return_value.wait.return_value = 0
            # FFmpeg reports success, but the staged output is missing.
            with self.assertRaises(FileNotFoundError):
                route.local_video(["-i", "source.mp4", str(dest)], self.folder/"source.mp4", None)
        snapshot = activity.snapshots([self.folder], ["@local"], all_videos=True, compact=True)["@local"]
        self.assertEqual(snapshot["completedLastHour"], 0)
        self.assertEqual(snapshot["videos"], [])

    def test_elapsed_eta_are_per_job_and_expire_on_stall(self):
        slow=self.start("pc","slow.mp4",120,100)
        fast=self.start("pc","fast.mp4",120,100)
        self.write(slow,5,105)
        self.write(fast,20,105)
        read={v["name"]:v for v in activity.snapshots([self.folder],["pc"],105)["pc"]["videos"]}
        self.assertEqual(read["slow.mp4"]["elapsed"],5)
        self.assertEqual(read["slow.mp4"]["eta"],115)
        self.assertEqual(read["fast.mp4"]["eta"],25)
        self.assertIsNone(activity.snapshots([self.folder],["pc"],116)["pc"]["videos"][0]["eta"])

    def test_eta_needs_a_full_second_of_media_even_after_initial_delay(self):
        job = self.start("pc", "short.mp4", 17, 100)
        def video(now):
            return activity.snapshots([self.folder], ["pc"], now)["pc"]["videos"][0]
        self.write(job, 0.1, 119)
        self.assertIsNone(video(119)["eta"])
        self.assertEqual(video(119)["position"], 0.1)
        with job.db:
            job.db.execute("UPDATE timing SET eta=3226 WHERE id=?", (job.id,))
        self.assertIsNone(video(120)["eta"])  # Mixed-version router during a live upgrade.
        self.write(job, 1, 120)
        self.assertEqual(video(120)["eta"], 320)
        self.write(job, 1.1, 151)
        self.assertIsNone(video(151)["eta"])  # Only 0.1 second advanced in the rolling window.
        self.write(job, 3, 152)
        self.assertAlmostEqual(video(152)["eta"], 224)

    def test_skip_poll_defers_on_contention_but_finish_must_confirm(self):
        job = self.start("pc", "clip.mp4", 60, 100)
        job.db.execute("PRAGMA busy_timeout = 1")
        with closing(sqlite3.connect(self.folder / activity.DB)) as writer:
            writer.execute("BEGIN EXCLUSIVE")
            writer.execute("UPDATE skip_control SET requested=1 WHERE id=?", (job.id,))
            route.check_skip(job)
            with self.assertRaises(sqlite3.OperationalError):
                job.skipped(finish=True)
            writer.commit()
        with self.assertRaises(route.Skipped):
            route.check_skip(job)
        self.assertTrue(job.skipped(finish=True))
        self.assertFalse(job.skipped(finish=True))

    def test_skip_poll_does_not_hide_unrelated_database_errors(self):
        job = self.start("pc", "clip.mp4", 60, 100)
        job.db.execute("DROP TABLE skip_control")
        with self.assertRaises(sqlite3.OperationalError):
            job.skipped()

    def test_database_lock_is_distinct_from_a_completed_job(self):
        job = self.start("pc", "video.mp4", 17, 100)
        with patch.object(activity.sqlite3, "connect", side_effect=sqlite3.OperationalError("locked")):
            self.assertEqual(activity.snapshots([self.folder], ["pc"], 101), {})
        self.write(job, 17, 105, "done")
        for all_videos, peer in [(False, "pc"), (True, "@local")]:
            views = activity.snapshots([self.folder], [peer], 106, all_videos=all_videos)
            self.assertEqual(views[peer]["videos"], [])

    def test_history_is_persistent_and_only_shared_with_involved_computers(self):
        with patch("activity.time.monotonic",return_value=125):
            activity.save_result(self.folder,"family.mp4","Raspberry Pi","@local",100,500,125,
                                 "Done",[{"name":"Notebook","id":"pc","reason":"Offline"}])
        read=activity.snapshots([self.folder],["pc","other","@local"])
        result=read["pc"]["history"][0]
        self.assertEqual((result["engine"],result["elapsed"],result["input_bytes"],result["output_bytes"]),
                         ("Raspberry Pi",25,500,125))
        self.assertEqual(read["other"]["history"],[])
        self.assertEqual(result,read["@local"]["history"][0])

    @unittest.skipUnless(os.environ.get("EXPANDER_TEST_FFMPEG"), "set EXPANDER_TEST_FFMPEG to test the real local encoder")
    def test_local_fallback_records_actual_mp4_size_and_reason(self):
        ffmpeg=os.environ["EXPANDER_TEST_FFMPEG"]
        source=self.folder/"clip.mp4"
        out=self.folder/"encoded-video"/"web.mp4"
        out.parent.mkdir()
        (self.folder/"peer.json").write_text('{"enabled":true,"peers":[{"id":"pc","name":"Notebook","drain":true}]}')
        subprocess.run([ffmpeg,"-v","error","-f","lavfi","-i","color=size=64x64:rate=5","-t","1",str(source)],check=True)
        with patch.object(route,"LOCAL",ffmpeg),patch.object(route,"ROOT",self.folder):
            self.assertEqual(route.main(["-v","error","-i",str(source),"-c:v","libx264",str(out)]),0)
        row=activity.snapshots([self.folder],["pc"])["pc"]["history"][0]
        self.assertEqual(row["engine"],"Raspberry Pi")
        self.assertEqual(row["attempts"][0]["reason"],"Draining")
        self.assertEqual(row["input_bytes"],source.stat().st_size)
        self.assertEqual(row["output_bytes"],out.stat().st_size)
        self.assertGreater(row["output_bytes"],32)
        self.assertEqual(activity.snapshots([self.folder], ["@local"], all_videos=True, compact=True)
                         ["@local"]["completedLastHour"], 1)

    @unittest.skipUnless(os.environ.get("EXPANDER_TEST_FFMPEG"), "requires FFmpeg")
    def test_skip_live_ffmpeg_and_encode_next_clip(self):
        ffmpeg=os.environ["EXPANDER_TEST_FFMPEG"]
        source=self.folder/"source.mp4"
        dest=self.folder/"encoded-video"/"first.mp4"
        dest.parent.mkdir()
        subprocess.run([ffmpeg,"-v","error","-f","lavfi","-i","color=size=64x64:rate=5",
                        "-t","10","-c:v","libx264",str(source)],check=True)
        accepted=threading.Event()
        def click():
            end=time.monotonic()+8
            while time.monotonic()<end:
                view=activity.snapshots([self.folder],["@local"])
                videos=view.get("@local",{}).get("videos",[])
                if videos and activity.request_skip([self.folder],videos[0]["id"]):
                    accepted.set()
                    break
                time.sleep(.05)
        user=threading.Thread(target=click)
        user.start()
        args=["-v","error","-i",str(source),"-c:v","libx264"]
        with patch.object(route,"LOCAL",ffmpeg),patch.object(route,"ROOT",self.folder):
            try:
                self.assertEqual(route.main(["-re",*args,str(dest)]),125)
            finally:
                user.join()
            self.assertTrue(accepted.is_set())
            self.assertFalse(dest.exists())
            following=dest.with_name("next.mp4")
            self.assertEqual(route.main([*args,str(following)]),0)
            self.assertGreater(following.stat().st_size,32)
        self.assertEqual([x["result"] for x in activity.snapshots([self.folder],["@local"])["@local"]["history"]],["Done","Skipped"])
        self.assertEqual(activity.snapshots([self.folder], ["@local"], all_videos=True, compact=True)
                         ["@local"]["completedLastHour"], 1)

    def test_failed_or_stale_job_never_counts_as_complete(self):
        job = self.start("pc", "unreadable.mkv", None, 10)
        self.write(job, 0, 20)
        read = activity.snapshots([self.folder], ["pc"], 80)["pc"]
        self.assertEqual(read["videos"], [])
        self.assertEqual(read["averages"][0]["per_min"], 0)

    def test_keep_existing_progress_destination_and_forward_exact_bytes(self):
        args = ["-progress", "pipe:2", "-i", "/input.mp4"]
        p = route.Progress(args)
        self.assertEqual(p.stream, "stderr")
        p.forward = io.BytesIO()
        data = b"out_time_us=N/A\nout_time_us=2250000\nout_time_us=1700000\nprogress=end\n"
        p.read(io.BufferedReader(io.BytesIO(data)))
        self.assertEqual(p.position, 2.25)
        self.assertEqual(p.forward.getvalue(), data)
        args = []
        self.assertEqual(route.Progress(args).stream, "stdout")
        self.assertEqual(args, ["-progress", "pipe:1"])
