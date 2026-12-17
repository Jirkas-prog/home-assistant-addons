import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import activity
import route


class RemoteDiagnostics(unittest.TestCase):
    def test_only_allowlisted_categories_and_specific_diagnoses_win(self):
        examples = {
            "Authentication": b"Authentication failed",
            "Capacity": b"Server busy",
            "OutOfMemory": b"Cannot allocate memory",
            "Timeout": b"dial tcp: i/o timeout",
            "Refused": b"connection refused",
            "ConnectionLost": b"read: connection reset by peer",
            "VaapiDevice": b"Failed to initialise VAAPI connection",
            "InvalidInput": b"moov atom not found",
            "InputOutput": b"Input/output error",
            "UnsupportedFormat": b"No usable encoding profile found",
            "FilterFailed": b"Error reinitializing filters!",
            "EncoderInit": b"Error while opening encoder",
            "EncoderFailed": b"Conversion failed!",
        }
        self.assertEqual(set(examples) | {"InvalidOutput", "NoDiagnostic", "TransferStalled"}, activity.FAILURE_DETAILS)
        for expected, line in examples.items():
            with self.subTest(expected=expected), patch.object(route, "_notify") as notify:
                # Split the diagnostic in the middle of a read and omit the terminal newline.
                data = b"Conversion failed!\n".ljust(8189) + line + b": secret /private/path"
                progress = route.Progress([])
                progress.read(io.BytesIO(data), remote=True, diagnostic=True)
                result = progress.failure("EncoderExit:1")
                self.assertEqual(result, "EncoderExit:1")
                self.assertEqual(result.detail, expected)
                self.assertEqual(json.dumps(result), '"EncoderExit:1"')
                self.assertNotIn("secret", str(notify.call_args))
                self.assertNotIn("/private", str(notify.call_args))

    def test_multiplexed_progress_has_a_single_reader_and_no_raw_diagnostics(self):
        p = route.Progress(["-progress", "pipe:2"])
        p.forward = io.BytesIO()
        data = (b"secret /private/path\nout_time_us=2250000\nspeed= 1.24x\n"
                b"progress=secret\nframe=4 secret\nConversion failed!\nprogress=end\n")
        with patch.object(route, "_notify") as notify:
            p.start(SimpleNamespace(stderr=io.BytesIO(data)), remote=True)
            result = p.failure("EncoderExit:1")
            self.assertIsNone(p.reader)
            self.assertFalse(p.error_reader.is_alive())
            self.assertEqual((p.position, result.detail), (2.25, "EncoderFailed"))
            self.assertEqual([call.args[1] for call in notify.call_args_list], [
                b"out_time_us=2250000\n", b"speed= 1.24x\n", b"progress=end\n",
                b"Immich Expander: EncoderExit:1 (EncoderFailed)\n"])

    def test_no_diagnostic_or_external_progress_destination(self):
        p = route.Progress(["-progress", "/dev/null"])
        with patch.object(route, "_notify") as notify:
            p.start(SimpleNamespace(stderr=io.BytesIO(b"out_time_us=22\nprivate data")), remote=True)
            self.assertEqual(p.failure("EncoderExit:-9").detail, "NoDiagnostic")
            self.assertEqual(p.failure("InvalidOutput").detail, "InvalidOutput")
            self.assertEqual(p.failure("ConnectionLost").detail, "ConnectionLost")
            self.assertEqual(p.position, 0)
            self.assertNotIn("private", str(notify.call_args_list))

    def test_saturated_parent_output_is_never_waited_on(self):
        with patch("select.select", return_value=([], [], [])) as ready, \
             patch.object(route.os, "write") as write:
            route._notify(SimpleNamespace(fileno=lambda: 18), b"progress=end\n")
            ready.assert_called_once_with([], [18], [], 0)
            write.assert_not_called()

    def test_concurrent_large_pipes_drain_without_retaining_diagnostic_text(self):
        script = """
import sys
for _ in range(32):
    sys.stderr.buffer.write(b"z" * 32768)
    sys.stdout.buffer.write(b"y" * 32768)
sys.stderr.buffer.write(b"Failed to open /dev/dri/renderD128")
sys.stdout.buffer.write(b"\\nout_time_us=1250000\\nprogress=end\\n")
"""
        p = route.Progress([])
        with subprocess.Popen([sys.executable, "-I", "-c", script],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            try:
                p.start(proc, remote=True)
                self.assertEqual(proc.wait(timeout=10), 0)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                for reader in (p.reader, p.error_reader):
                    reader.join(timeout=2)
                    self.assertFalse(reader.is_alive())
        self.assertEqual(p.position, 1.25)
        self.assertFalse(any(isinstance(value, bytes) for value in vars(p).values()))
        with patch.object(route, "_notify"):
            self.assertEqual(p.failure("EncoderExit:1").detail, "VaapiDevice")

    def test_encode_peer_reports_safe_detail_and_preserves_previous_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, dest = Path(tmp) / "original.mp4", Path(tmp) / "preview.mp4"
            source.write_bytes(b"source")
            dest.write_bytes(b"previous")
            args = ["-i", str(source), "-c:v", "h264", str(dest)]
            peer = dict(address="192.0.2.1:5050", secret="test", id="device")
            client = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO(b"Permission denied: /private"))
            client.wait.return_value = client.poll.return_value = 1
            with patch.object(route, "signal"), patch.object(route, "video_duration", return_value=2), \
                 patch.object(route.monitor, "poll", return_value={"state":"connected", "ready":True}), \
                 patch.object(route.activity, "Recording") as recording, \
                 patch.object(route.subprocess, "Popen", return_value=client) as popen, \
                 patch.object(route, "_notify") as notify:
                recording.return_value.skipped.return_value = False
                reason = route.encode_peer(peer, args, args, lambda: str(source))
                self.assertEqual((reason, reason.detail), ("EncoderExit:1", "InputOutput"))
                self.assertEqual(popen.call_args.kwargs["stderr"], subprocess.PIPE)
                self.assertNotIn("/private", str(notify.call_args_list))
                self.assertEqual(dest.read_bytes(), b"previous")
                self.assertEqual(set(Path(tmp).iterdir()), {source, dest})


if __name__ == "__main__":
    unittest.main()
