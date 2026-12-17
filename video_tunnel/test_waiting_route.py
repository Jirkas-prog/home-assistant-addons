"""Scheduler integration tests. No network, real encoders or production queue."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import route


class RoutingTests(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name)
        self.source = self.root / "source.mp4"
        self.source.write_bytes(b"input")
        self.out = self.root / "encoded-video" / "sample.mp4"
        self.out.parent.mkdir()
        self.out.write_bytes(b"previous")
        self.args = ["-i", str(self.source), "-c:v", "h264", "-threads", "2",
                     "-maxrate", "2500k", str(self.out)]
        self.peer = dict(id="pc", name="Computer", codec="vaapi")
        self.cfg = dict(enabled=True, peers=[self.peer], localLimit=0)
        self.now = 100
        self.waits = []
        for obj, key, value in [(route, "ROOT", self.root),
                                (route.time, "monotonic", lambda: self.now),
                                (route.time, "sleep", self.pause)]:
            p = patch.object(obj, key, value)
            p.start()
            self.addCleanup(p.stop)

    def pause(self, seconds):
        self.now += seconds
        self.assertLess(self.now, 4000)
        with closing(sqlite3.connect(self.root / "activity.sqlite3")) as db:
            self.waits.extend(db.execute("SELECT reason,failures FROM waiting"))

    def simulate(self, answers):
        (self.root / "peer.json").write_text(json.dumps(self.cfg))
        with patch.object(route, "encode_peer", side_effect=answers) as encode:
            result = route.main(self.args)
        with closing(sqlite3.connect(self.root / "activity.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM waiting").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM running").fetchone()[0], 0)
            self.result, data = db.execute("SELECT result,attempts FROM history").fetchone()
            self.failures = json.loads(data)
        self.assertEqual(self.source.read_bytes(), b"input")
        self.assertEqual(self.out.read_bytes(), b"previous")
        self.calls = [c.args[0]["id"] for c in encode.call_args_list]
        return result

    def test_vaapi_input_thread_limit_preserves_output_and_other_encoders(self):
        for extra in ([], ["-threads:v", "0"], ["-threads", "4"]):
            args = extra+self.args
            gpu = route.remote_args(args, "vaapi")
            inp, output = gpu[:gpu.index("-i")], gpu[gpu.index("-i"):]
            self.assertEqual(inp[-1], "1")
            self.assertEqual(sum(flag.startswith("-threads") for flag in inp), 1)
            self.assertEqual(output[output.index("-threads")+1], "2")
            self.assertEqual(output[output.index("-b:v")+1], "2500k")
            for other in ("nvenc", "x264"):
                self.assertEqual(route.remote_args(args, other)[:len(extra)+1], extra+["-i"])

    def test_error_retry_after_service_restart_and_transient_probes(self):
        self.assertIsNone(self.simulate([route.EncoderFailure("EncoderExit:1","ConnectionLost"),
                                         "Offline", "AtCapacity", None]))
        self.assertEqual(self.result, "Done")
        self.assertEqual(len(self.calls), 4)
        self.assertGreaterEqual(self.now, 100+route.ENCODER_RETRY_SECONDS+10+3)
        self.assertIn("Retrying", [row[0] for row in self.waits])
        self.assertEqual(self.failures[0]["detail"], "ConnectionLost")
        self.assertEqual(self.failures[0]["tries"], 1)

    def test_never_retry_twice_on_same_computer(self):
        self.assertEqual(self.simulate(["EncoderExit:1", "EncoderExit:1"]), 75)
        self.assertEqual(self.calls, ["pc", "pc"])
        self.assertEqual(self.result, "EncoderExit:1")
        self.assertEqual(self.failures[0]["tries"], 2)

    def test_ready_alternative_starts_immediately(self):
        self.cfg["peers"].append(dict(id="other", name="Other"))
        self.assertIsNone(self.simulate(["EncoderExit:1", None]))
        self.assertEqual(self.calls, ["pc","other"])
        self.assertFalse(self.waits)

    def test_fresh_admission_yields_once_without_delaying_the_handoff_probe(self):
        self.cfg.update(version=3,videoGuard=dict(enabled=True,retryStalled=True,minutes=1))
        (self.root/"capacity.lock").touch()
        with patch.object(route.activity.Waiting, "give_priority", side_effect=lambda: self.now < 120):
            self.assertIsNone(self.simulate([None]))
            self.assertEqual(self.now,120)
            self.assertEqual({row[0] for row in self.waits},{"RecoveryPriority"})
            with patch.object(route.monitor, "poll", return_value=dict(state="connected",ready=True,jobs=0)):
                self.assertTrue(route.probe_alternative(self.args,{"old"}))
            self.assertEqual(self.now,120)
            self.cfg["videoGuard"]["enabled"]=False
            self.assertIsNone(self.simulate([None]))
            self.assertEqual(self.now,120)

    def test_stalled_transfer_only_moves_to_a_different_encoder(self):
        self.cfg["peers"].append(dict(id="old", name="Old"))
        def encode(peer, command, args, location, excluded, waiting):
            if peer["id"] == "pc":
                self.now += 1800
                self.cfg["peers"][1] = dict(id="other", name="Other")
                (self.root / "peer.json").write_text(json.dumps(self.cfg))
                return "TransferStalled"
            self.assertEqual(excluded, {"pc"})
            if self.now == 1900:
                return "AtCapacity"
        self.assertIsNone(self.simulate(encode))
        self.assertEqual(self.result, "Done")
        self.assertEqual(self.calls, ["pc", "other", "other"])
        self.assertEqual(self.failures[0]["reason"], "TransferStalled")
        self.assertEqual(self.failures[0]["tries"], 1)

    def test_draining_device_is_not_contacted_and_explains_fallback(self):
        self.peer["drain"] = True
        self.cfg["peers"].append(dict(id="other", name="Other"))
        self.assertIsNone(self.simulate([None]))
        self.assertEqual(self.calls, ["other"])
        self.assertEqual(self.failures[0]["reason"], "Draining")

    def test_offline_laptop_does_not_fail_jobs_while_other_computer_is_busy(self):
        self.cfg["peers"].append(dict(id="hp", name="Desktop"))
        def dispatch(peer, *args):
            if peer["id"] == "pc":
                return "Offline"
            return "AtCapacity" if self.now < 700 else None
        self.assertIsNone(self.simulate(dispatch))
        self.assertEqual(self.now, 700)
        self.assertEqual(self.calls[-1], "hp")
        self.assertEqual({row[0] for row in self.waits}, {"AtCapacity"})
        self.assertEqual(self.result, "Done")
        self.assertEqual(self.failures, [dict(id="pc", name="Computer", reason="Offline")])

    def test_lost_transfer_skips_unreachable_pc_and_uses_available_fallback(self):
        self.cfg.update(version=3, localLimit=1, solo=["@local"], policy="outage")
        (self.root/"capacity.lock").touch()
        with patch.object(route, "local_video", return_value=0) as local:
            self.assertEqual(self.simulate(["ConnectionLost"]), 0)
        local.assert_called_once()
        self.assertEqual(self.calls, ["pc"])
        self.assertEqual(self.result, "Done")
        self.assertFalse(self.waits)

    def test_only_encoder_returns_after_outage_without_burning_retries(self):
        self.assertIsNone(self.simulate(["Offline"]*36 + [None]))
        self.assertEqual(self.now, 460)
        self.assertEqual(self.result, "Done")
        self.assertEqual({row[0] for row in self.waits}, {"Offline"})
        self.assertNotIn("tries", self.failures[0])

    def test_plan_edit_and_handoff_priority_during_extended_outage(self):
        self.cfg.update(version=3,videoGuard=dict(enabled=True,retryStalled=True))
        (self.root/"capacity.lock").touch()
        def pause(seconds):
            self.pause(seconds)
            if self.now == 410:
                self.cfg["peers"] = [dict(id="other", name="Other")]
                (self.root/"peer.json").write_text(json.dumps(self.cfg))
        with patch.object(route.time, "sleep", side_effect=pause), \
                patch.object(route.activity.Waiting, "give_priority", side_effect=lambda: 410 <= self.now < 430):
            self.assertIsNone(self.simulate(lambda peer, *_: "Offline" if peer["id"]=="pc" else None))
        self.assertEqual(self.now, 430)
        self.assertEqual(self.calls[-1], "other")
        self.assertIn("RecoveryPriority", [row[0] for row in self.waits])

    def test_permanent_rejection_is_not_a_capacity_wait(self):
        self.assertEqual(self.simulate(["AuthenticationFailed"]), 75)
        self.assertEqual(self.result, "AuthenticationFailed")
        self.assertFalse(self.waits)

    def test_missing_source_skips_all_devices_and_next_video_runs(self):
        self.cfg.update(localLimit=1)
        (self.root / "peer.json").write_text(json.dumps(self.cfg))
        missing = [*self.args]
        missing[1] = str(self.root / "gone.mp4")
        with patch.object(route, "encode_peer", return_value=None) as remote, \
                patch.object(route, "local_video") as local, patch.object(route, "skip_result") as skip:
            self.assertEqual(route.main(missing), 75)
            remote.assert_not_called()
            local.assert_not_called()
            skip.assert_not_called()
            self.assertEqual(self.now, 100)
            self.assertIsNone(route.main(self.args))
            remote.assert_called_once()
        self.assertEqual(self.out.read_bytes(), b"previous")
        with closing(sqlite3.connect(self.root / "activity.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT name,result FROM history ORDER BY id").fetchall(),
                             [("gone.mp4", "SourceMissing"), ("source.mp4", "Done")])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM waiting").fetchone()[0], 0)

    def test_missing_directories_are_not_a_deleted_video(self):
        for index, path, expected in (
                (1, self.root / "unmounted" / "source.mp4", "SourceUnavailable"),
                (-1, self.out.parent / "missing" / "out.mp4", "DestinationUnavailable")):
            args = self.args.copy()
            args[index] = str(path)
            with self.subTest(path=path), patch.object(route, "local_video") as local:
                self.assertEqual(route.main(args), 75)
                self.assertEqual(json.loads((self.root / "last.json").read_text())["reason"], expected)
                local.assert_not_called()

    def test_source_disappears_during_capacity_wait(self):
        self.peer["drain"] = True
        (self.root / "peer.json").write_text(json.dumps(self.cfg))
        def wait(seconds):
            self.pause(seconds)
            if self.source.exists():
                self.source.unlink()
        with patch.object(route.time, "sleep", side_effect=wait), patch.object(route, "encode_peer") as encode:
            self.assertEqual(route.main(self.args), 75)
        self.assertGreater(self.now, 101)
        self.assertLessEqual(self.now, 130)
        encode.assert_not_called()
        self.assertEqual(json.loads((self.root / "last.json").read_text())["reason"], "SourceMissing")
        self.assertEqual(self.out.read_bytes(), b"previous")
        with closing(sqlite3.connect(self.root / "activity.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM waiting").fetchone()[0], 0)

    def test_source_disappears_during_remote_probe_without_fallback(self):
        self.cfg.update(localLimit=1)
        self.cfg["peers"].append(dict(id="other", name="Other"))
        (self.root / "peer.json").write_text(json.dumps(self.cfg))
        def gone(*args):
            self.source.unlink()
            self.source.open("rb")
        with patch.object(route, "encode_peer", side_effect=gone) as remote, \
                patch.object(route, "local_video") as local:
            self.assertEqual(route.main(self.args), 75)
            remote.assert_called_once()
            local.assert_not_called()
        self.assertEqual(json.loads((self.root / "last.json").read_text())["reason"], "SourceMissing")

    def test_quickly_released_slot_checks_source_before_dispatch(self):
        self.peer["drain"] = True
        plan = self.root / "peer.json"
        plan.write_text(json.dumps(self.cfg))
        def resume(seconds):
            self.pause(seconds)
            self.source.unlink()
            self.peer["drain"] = False
            plan.write_text(json.dumps(self.cfg))
        with patch.object(route.time, "sleep", side_effect=resume), patch.object(route, "encode_peer") as remote:
            self.assertEqual(route.main(self.args), 75)
            remote.assert_not_called()
        self.assertEqual(self.now, 101)
        self.assertEqual(json.loads((self.root / "last.json").read_text())["reason"], "SourceMissing")

    def test_missing_encoder_binaries_are_not_missing_sources(self):
        self.assertEqual(self.simulate([FileNotFoundError(2, "missing", str(self.root / "client"))]), 75)
        self.assertEqual(self.result, "ClientMissing")
        (self.root / "peer.json").write_text('{"enabled":false}')
        with patch.object(route, "local_video", side_effect=FileNotFoundError(2, "missing", route.LOCAL)):
            self.assertNotEqual(route.main(self.args), 0)
        with closing(sqlite3.connect(self.root / "activity.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT result FROM history ORDER BY id DESC").fetchone()[0],
                             "LocalEncoderMissing")

    def test_long_encode_still_gets_one_retry(self):
        def encode(*args):
            if self.now == 100:
                self.now += 1800
                return "InvalidOutput"
        self.assertIsNone(self.simulate(encode))
        self.assertEqual(self.calls, ["pc","pc"])
        self.assertEqual(self.result, "Done")


if __name__ == "__main__":
    unittest.main()
