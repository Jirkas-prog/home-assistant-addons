import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("recovery",Path(__file__).with_name("postgres-recovery.py"))
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

def sample():
    return dict(epoch=1800000,pid=200,limit=4,paused=False,waiting=91386,up=True,video_busy=False,rows=[
        [str(j),"AssetGenerateThumbnails","1799900",json.dumps({"id":str(guard.uuid.UUID(int=j))}),None,25000]
        for j in (167406,167407,167408,167409)])

class Recovery(unittest.TestCase):
    def setUp(self):
        self.s = sample()
        self.watch = guard.Watch()

    def feed(self):
        for t in range(0,901,60):
            result=self.watch.observe(self.s,t)
        return result

    def test_backup_incident(self):
        self.assertEqual(self.feed(),"candidate")

    def test_video_defers_repair(self):
        self.s["video_busy"]=True
        self.assertEqual(self.feed(),"video-busy")
        self.s["video_busy"]=False
        self.assertEqual(self.watch.observe(self.s,960),"candidate")

    def test_healthy_slow_job_or_pause_is_left_alone(self):
        for change in (dict(paused=True),dict(waiting=0),dict(up=False),dict(limit=8)):
            self.assertIsNone(guard.signature(dict(sample(),**change)))
        self.s["rows"][0][2]="2100000"
        self.assertIsNone(guard.signature(self.s))
        self.s=sample()
        self.s["rows"][0][-1]=-2
        self.assertIsNone(guard.signature(self.s))

    def test_new_attempt_progress_or_observation_gap_resets_clock(self):
        self.feed()
        self.s["rows"][0][4]="new progress"
        self.assertEqual(self.watch.observe(self.s,960),"observing")
        self.assertEqual(self.watch.observe(self.s,2400),"observing")

    def test_event_history_must_cover_the_window(self):
        with patch.object(guard,"redis",side_effect=[[["1002-0",[]]]]):
            self.assertFalse(guard.quiet_history(1000))
        with patch.object(guard,"redis",side_effect=[[["900-0",[]]],[["1100-0",["event","completed"]]]]):
            self.assertFalse(guard.quiet_history(1000))
        with patch.object(guard,"redis",side_effect=[[["900-0",[]]],[["1100-0",["event","added"]]]]):
            self.assertTrue(guard.quiet_history(1000))

    def test_one_action_per_db_start_and_verify_actual_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            for attr,val in (("RECEIPT",Path(tmp)/"receipt"),("STATUS",Path(tmp)/"status")):
                c=patch.object(guard,attr,val); c.start();self.addCleanup(c.stop)
            with patch.object(guard,"snapshot",return_value=self.s),patch.object(guard.time,"monotonic",return_value=960), \
                 patch.object(guard,"quiet_history",return_value=True),patch.object(guard,"safe_sources",return_value=True), \
                 patch.object(guard,"control_mode",return_value="on"), \
                 patch.object(guard,"backup_running",return_value=True) as backup,patch.object(guard,"run") as action:
                self.feed()
                guard.tick(self.watch,{},"on")
                self.assertFalse(action.called)
                backup.return_value=False
                receipt=guard.tick(self.watch,{},"on")
                action.assert_called_once()
                self.assertIn('exec s6-svc -r "$1"',action.call_args.args[5])
                stored=json.loads(guard.RECEIPT.read_text())
                self.assertEqual(stored,receipt)
                self.s["pid"]+=1
                with patch.object(guard,"completion_after",return_value=False):
                    self.assertFalse(guard.tick(guard.Watch(),stored,"on")["verified"])
                with patch.object(guard,"completion_after",return_value=True):
                    self.assertTrue(guard.tick(guard.Watch(),stored,"on")["verified"])
                action.assert_called_once()

    def test_ui_can_prevent_restart_while_monitoring_continues(self):
        for mode,expected in (("off","monitor-only"),("unavailable","control-unavailable")):
            with patch.object(guard,"snapshot",return_value=self.s),patch.object(guard,"run") as action, \
                 patch.object(guard,"atomic_json") as save,patch.object(guard.time,"monotonic",return_value=960):
                self.feed()
                guard.tick(self.watch,{},mode)
                self.assertEqual(save.call_args.args[1]["state"],expected)
                action.assert_not_called()

    def test_heartbeat_includes_policy_and_receipt(self):
        with patch.object(guard,"report") as api:
            guard.publish({"state":"recovered"},{"at":3,"verified_at":4},"on")
            attrs=api.call_args.args[1]
            self.assertEqual((attrs["last_attempt"],attrs["verified_at"],attrs["mode"]),(3,4,"on"))

if __name__=="__main__":
    unittest.main()
