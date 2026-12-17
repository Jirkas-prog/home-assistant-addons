import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import route


class RouteHealth(unittest.TestCase):
    def test_ffmpeg_counters_and_end_marker_are_independent(self):
        state = route.Progress([])
        state.read(io.BytesIO(b"frame=750\nout_time_us=30000000\ntotal_size=4567\nprogress=continue\n"))
        self.assertEqual((state.frames, state.position, state.written, state.ended), (750, 30, 4567, False))
        state.read(io.BytesIO(b"frame=750\ntotal_size=N/A\nprogress=end\r\n"))
        self.assertEqual((state.frames, state.position, state.written, state.ended), (750, 30, 4567, True))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "source.mp4"
        self.source.write_bytes(b"untouched")
        self.dest = self.root / "encoded-video" / "output.mp4"
        self.dest.parent.mkdir()
        self.dest.write_bytes(b"old")
        self.peer = dict(address="100.85.0.4:5050", secret="test", id="pc")
        self.endpoint = ("100.85.0.4", 5050)
        self.progress = SimpleNamespace(position=0)

    def test_only_consecutive_failed_checks_without_progress_can_abort(self):
        health = route.TransferHealth(self.endpoint, 3.25)
        with patch.object(route.socket, "create_connection", side_effect=TimeoutError) as connect:
            # First sighting of a nonempty output, then one missed probe.
            self.assertFalse(health.disconnected(self.progress, self.dest))
            self.assertFalse(health.disconnected(self.progress, self.dest))
            self.progress.position += 0.1
            self.assertFalse(health.disconnected(self.progress, self.dest))
            self.assertFalse(health.disconnected(self.progress, self.dest))
            self.dest.write_bytes(b"growing")
            self.assertFalse(health.disconnected(self.progress, self.dest))
            self.assertFalse(health.disconnected(self.progress, self.dest))
            self.assertTrue(health.disconnected(self.progress, self.dest))
            self.assertEqual(connect.call_count, 4)
            connect.assert_called_with(self.endpoint, timeout=3.25)

    def test_progress_during_a_slow_probe_and_a_success_reset_failures(self):
        health = route.TransferHealth(self.endpoint, 3.25)
        self.dest.write_bytes(b"")
        def delayed(*args, **kwargs):
            self.dest.write_bytes(b"new")
            raise TimeoutError
        with patch.object(route.socket, "create_connection") as connect:
            connect.side_effect = TimeoutError
            self.assertFalse(health.disconnected(self.progress, self.dest))
            connect.side_effect = delayed
            self.assertFalse(health.disconnected(self.progress, self.dest))
            connect.side_effect = [TimeoutError, MagicMock(), TimeoutError, TimeoutError]
            for expected in [False, False, False, True]:
                self.assertEqual(health.disconnected(self.progress, self.dest), expected)

    def encode(self, state="connected", ready=True, idle_checks=0, skip=False, online=False):
        args = ["-i", str(self.source), "-c:v", "libx264", str(self.dest)]
        process = MagicMock()
        process.poll.return_value = None
        clock = [0]
        def wait(timeout=None):
            nonlocal idle_checks
            if process.kill.called:
                process.poll.return_value = -9
                return -9
            if idle_checks:
                idle_checks -= 1
                clock[0] += 16
                raise subprocess.TimeoutExpired("client", timeout)
            stage = next(self.dest.parent.glob(".video-tunnel-*.mp4"))
            stage.write_bytes(b"1234ftyp" + b"0"*32)
            process.poll.return_value = 0
            return 0
        process.wait.side_effect = wait
        self.process = process
        self.connect = MagicMock(side_effect=TimeoutError if idle_checks and not online else None)
        self.rec = MagicMock()
        self.rec.skipped.return_value = skip
        with patch.object(route.monitor, "poll", return_value={"state": state, "ready": ready}), \
                patch.object(route.socket, "create_connection", self.connect), \
                patch.object(route, "signal"), patch.object(route, "video_duration", return_value=30), \
                patch.object(route.time, "monotonic", side_effect=lambda: clock[0]), \
                patch.object(route.Progress, "start"), patch.object(route.activity, "Recording", return_value=self.rec), \
                patch.object(route.subprocess, "Popen", return_value=process) as popen:
            self.popen = popen
            return route.encode_peer(self.peer, args, args, lambda: str(self.source))

    def test_signed_ready_needs_no_duplicate_probe_and_legacy_uses_vpn_budget(self):
        self.assertIsNone(self.encode())
        self.connect.assert_not_called()
        self.popen.assert_called_once()
        self.assertEqual(self.dest.read_bytes()[4:8], b"ftyp")
        self.assertIsNone(self.encode("unsupported"))
        self.connect.assert_called_once_with(self.endpoint, timeout=route.monitor.budgets(self.endpoint[0])[0])

    def test_no_encoder_or_probe_after_denial(self):
        for state, ready, result in [("unverified", True, "AuthenticationFailed"),
                                     ("connected", False, "NotAccepting"), ("offline", True, "Offline")]:
            self.assertEqual(self.encode(state, ready), result)
            self.connect.assert_not_called()
            self.popen.assert_not_called()

    def test_failed_checks_abort_only_stalled_transfer_and_keep_prior_output(self):
        self.assertEqual(self.encode(idle_checks=2), "ConnectionLost")
        self.assertEqual(self.connect.call_count, 2)
        self.process.kill.assert_called_once()
        self.assertEqual(self.dest.read_bytes(), b"old")
        self.assertEqual(list(self.dest.parent.glob(".video-tunnel-*.mp4")), [])

    def test_user_skip_takes_precedence_over_probe(self):
        with self.assertRaises(route.Skipped):
            self.encode(idle_checks=2, skip=True)
        self.connect.assert_not_called()
        self.assertEqual(self.dest.read_bytes(), b"old")

    def test_confirmed_stall_stops_only_own_client_and_preserves_output(self):
        with patch.object(route.sys, "platform", "linux"), patch.object(route.TransferGuard, "stalled", return_value=True):
            self.assertEqual(self.encode(idle_checks=1, online=True), "TransferStalled")
        self.process.kill.assert_called_once()
        self.assertEqual(self.dest.read_bytes(), b"old")
        self.assertEqual(self.source.read_bytes(), b"untouched")
        self.assertEqual(list(self.dest.parent.glob(".video-tunnel-*.mp4")), [])

    def test_skip_arriving_during_stall_confirmation_wins(self):
        def skipped(*_):
            self.rec.skipped.return_value = True
            return True
        with patch.object(route.sys, "platform", "linux"), patch.object(route.TransferGuard, "stalled", side_effect=skipped):
            with self.assertRaises(route.Skipped):
                self.encode(idle_checks=1, online=True)
        self.assertEqual(self.dest.read_bytes(), b"old")


class TransferGuardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.peer = dict(id="pc", limit=2)
        self.plan = dict(version=3, enabled=True, peers=[self.peer], localLimit=1,
                         videoGuard=dict(enabled=True, retryStalled=True, minutes=1))
        self.save()
        self.clock = 0
        self.guard = route.TransferGuard(self.peer, (), (), {"failed"})
        self.args = ["-i", "test.mp4", "-c:v", "h264", "/media/encoded-video/out.mp4"]
        self.patch(route, "ROOT", self.root)
        self.patch(route.time, "monotonic", lambda: self.clock)
        self.sample = self.patch(route, "transfer_sample", MagicMock(return_value=(123,)))
        self.ready = dict(state="connected", ready=True, jobs=1)
        self.poll = self.patch(route.monitor, "poll", MagicMock(return_value=self.ready))
        self.probe = self.patch(route, "alternative_available", MagicMock(return_value=True))

    def patch(self, obj, name, value):
        handle = patch.object(obj, name, value)
        self.addCleanup(handle.stop)
        return handle.start()

    def save(self):
        (self.root / "peer.json").write_text(json.dumps(self.plan))

    def check(self, now):
        self.clock = now
        return self.guard.stalled(None, None, self.args)

    def watch(self, start=0, end=300):
        for now in range(start, end, 15):
            self.assertFalse(self.check(now), now)

    def test_full_encoder_accumulates_time_but_two_ready_checks_and_spare_required(self):
        self.poll.return_value = dict(state="connected", ready=False, jobs=2)
        self.watch(end=330)
        self.assertEqual(self.guard.waiting, "VerifyEncoder")
        self.probe.assert_not_called()
        self.poll.return_value = self.ready
        self.probe.return_value = False
        self.assertFalse(self.check(330))
        self.assertEqual(self.guard.waiting, "NeedAlternative")
        self.probe.return_value = True
        self.poll.reset_mock()
        self.assertTrue(self.check(345))
        self.assertIsNone(self.guard.waiting)
        self.assertEqual(self.poll.call_count, 2)
        self.probe.assert_called_with(self.args, {"pc", "failed"})

    def test_disabled_setting_and_live_changes_reset_the_interval(self):
        self.watch()
        self.plan["videoGuard"]["enabled"] = False
        self.save()
        self.assertFalse(self.check(300))
        self.plan["videoGuard"].update(enabled=True, retryStalled=False)
        self.save()
        self.assertFalse(self.check(315))
        self.plan["videoGuard"].update(retryStalled=True, minutes=6)
        self.save()
        self.watch(330,690)
        self.assertTrue(self.check(690))

    def test_gaps_errors_pause_and_changed_offsets_reset_evidence(self):
        self.watch()
        self.assertFalse(self.check(345))
        self.watch(360,645)
        self.sample.return_value = (124,)
        self.watch(645,945)
        self.sample.side_effect = PermissionError
        self.assertFalse(self.check(945))
        self.sample.side_effect = None
        self.watch(960,1260)
        self.poll.return_value = dict(state="connected", ready=False, jobs=1)
        self.assertFalse(self.check(1260))
        self.poll.return_value = self.ready
        self.watch(1275,1575)
        self.assertTrue(self.check(1575))

    def test_progress_or_lost_readiness_during_recheck_prevents_intervention(self):
        self.watch()
        self.sample.side_effect = [(123,), (124,)]
        self.assertFalse(self.check(300))
        self.sample.side_effect = None
        self.watch(315,615)
        self.poll.side_effect = [self.ready, dict(state="offline")]
        self.assertFalse(self.check(615))

    def test_alternative_respects_capacity_priority_and_drain(self):
        (self.root / "capacity.lock").touch()
        self.plan.update(localLimit=0, peers=[self.peer, dict(id="other", limit=2)])
        self.save()
        self.assertTrue(route.probe_alternative(self.args, {"pc"}))
        self.assertFalse(route.probe_alternative(self.args, {"pc", "other"}))
        self.poll.return_value = dict(state="connected", ready=True, jobs=2)
        self.assertFalse(route.probe_alternative(self.args, {"pc"}))
        self.plan["peers"][1]["drain"] = True
        self.save()
        self.poll.return_value = self.ready
        self.assertFalse(route.probe_alternative(self.args, {"pc"}))

    def test_local_slot_cannot_be_its_own_alternative(self):
        (self.root / "capacity.lock").touch()
        self.poll.return_value = dict(state="offline")
        self.assertFalse(route.probe_alternative(self.args, {"@local"}))
        self.poll.return_value = self.ready
        self.assertTrue(route.probe_alternative(self.args, {"@local"}))
        self.guard = route.TransferGuard(None, (), (), {"failed"})
        self.watch()
        self.assertTrue(self.check(300))
        self.probe.assert_called_with(self.args, {"@local", "failed"})


@unittest.skipUnless(sys.platform == "linux", "requires Linux child fdinfo")
class TransferDescriptors(unittest.TestCase):
    def test_isolated_probe_obeys_and_preserves_a_real_reservation(self):
        from capacity import reserve
        args = ["-i", "test.mp4", "-c:v", "h264", "/media/encoded-video/out.mp4"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("route.py", "activity.py", "capacity.py"):
                (root / name).write_bytes(Path(route.__file__).with_name(name).read_bytes())
            (root / "monitor.py").write_text(
                "def poll(peer): return dict(state='connected', ready=True, jobs=0)\n")
            (root / "peer.json").write_text(json.dumps(
                dict(version=3, enabled=True, peers=[dict(id="spare", limit=1)], localLimit=0)))
            lock = root / "capacity.lock"
            lock.touch()
            with patch.object(route, "__file__", str(root / "route.py")):
                self.assertTrue(route.alternative_available(args, {"pc"}))
                with reserve(lock, "spare", 1) as held:
                    self.assertTrue(held)
                    for _ in range(2):
                        self.assertFalse(route.alternative_available(args, {"pc"}))
                self.assertTrue(route.alternative_available(args, {"pc"}))

    def test_reopened_fd_moves_while_inherited_descriptors_stay_at_zero(self):
        code = """
import os,sys
with open('/proc/self/fd/' + sys.argv[1], 'rb', buffering=0) as src:
    for line in sys.stdin:
        print(src.read(1), flush=True)
"""
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "in", Path(tmp) / "out"
            src.write_bytes(b"input")
            dst.touch()
            ids = route.file_id(src.stat()), route.file_id(dst.stat())
            progress = route.Progress([])
            with src.open("rb") as source, dst.open("r+b") as output, \
                    subprocess.Popen([sys.executable, "-B", "-c", code, str(source.fileno())],
                                     pass_fds=(source.fileno(), output.fileno()),
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
                try:
                    def sample():
                        proc.stdin.write(b"next\n")
                        proc.stdin.flush()
                        self.assertTrue(proc.stdout.readline())
                        return route.transfer_sample(proc, (src, dst), ids, progress)
                    initial = sample()
                    self.assertIsNotNone(initial)
                    self.assertNotEqual(initial, sample())
                    self.assertEqual(source.tell(), 0)
                    def current():
                        return route.transfer_sample(proc, (src, dst), ids, progress)
                    baseline = current()
                    for field, value in (("frames", 10), ("position", 0.1), ("written", 64)):
                        setattr(progress, field, value)
                        after = current()
                        self.assertIsNotNone(after)
                        self.assertNotEqual(baseline, after)
                        baseline = after
                    dst.write_bytes(b"data")
                    after = current()
                    self.assertIsNotNone(after)
                    self.assertNotEqual(after, baseline)
                    before = dst.stat()
                    os.utime(dst, ns=(before.st_atime_ns, before.st_mtime_ns + 1000000000))
                    self.assertNotEqual(current(), after)
                    progress.ended = True
                    self.assertIsNone(current())
                finally:
                    proc.stdin.close()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
