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

    def test_draining_device_is_not_contacted_and_explains_fallback(self):
        self.peer["drain"] = True
        self.cfg["peers"].append(dict(id="other", name="Other"))
        self.assertIsNone(self.simulate([None]))
        self.assertEqual(self.calls, ["other"])
        self.assertEqual(self.failures[0]["reason"], "Draining")

    def test_wait_timeout_releases_slot_without_marking_success(self):
        with patch.object(route, "MAX_QUEUE_WAIT", 12):
            self.assertEqual(self.simulate(["AtCapacity"]*4), 75)
        self.assertEqual(self.result, "WaitTimeout")
        self.assertEqual(self.now, 112)

    def test_time_spent_encoding_does_not_consume_wait_budget(self):
        def encode(*args):
            if self.now == 100:
                self.now += 1800
                return "InvalidOutput"
        self.assertIsNone(self.simulate(encode))
        self.assertEqual(self.calls, ["pc","pc"])
        self.assertEqual(self.result, "Done")


if __name__ == "__main__":
    unittest.main()
