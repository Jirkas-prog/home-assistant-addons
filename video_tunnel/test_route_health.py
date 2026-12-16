import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import route


class RouteHealth(unittest.TestCase):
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

    def encode(self, state="connected", ready=True, idle_checks=0, skip=False):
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
        self.connect = MagicMock(side_effect=TimeoutError if idle_checks else None)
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


if __name__ == "__main__":
    unittest.main()
