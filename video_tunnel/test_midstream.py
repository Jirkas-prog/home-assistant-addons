"""Linux router integration with real descriptor motion and a simulated clock."""
import json
import os
import select
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import route


# Reopen the inherited handles as the tunnel client does. A separate pipe
# acknowledges each IO operation before the router samples the real /proc tree.
CLIENT = r"""
import os,sys
if 'VIDEO_TUNNEL_INPUT_FD' in os.environ:
    src = os.open('/proc/self/fd/' + os.environ['VIDEO_TUNNEL_INPUT_FD'], os.O_RDONLY)
    dst = os.open('/proc/self/fd/' + os.environ['VIDEO_TUNNEL_OUTPUT_FD'], os.O_WRONLY)
else:
    src = os.open(sys.argv[sys.argv.index('-i')+1], os.O_RDONLY)
    dst = os.open(sys.argv[-1], os.O_WRONLY | os.O_CREAT, 0o600)
assert os.read(src, 4) == b'orig'
if os.environ.get('FFMPEG_OVER_IP_CLIENT_ADDRESS', '').endswith(':5051'):
    os.write(dst, b'0000ftyp' + b'final' * 12)
    print('frame=1500\nout_time_us=60000000\nprogress=end', flush=True)
else:
    os.write(dst, b'0000ftyp' + b'partial' * 10)
    print('frame=750\nout_time_us=30000000\nprogress=continue', flush=True)
    while True:
        os.write(int(os.environ['TEST_ACK']), b'.')
        command = os.read(0, 1)
        if command == b'r':
            assert os.read(src, 4) == b'inal'
        elif command == b'w':
            os.write(dst, b'next packet')
        elif command == b's':
            os.lseek(dst, 12, os.SEEK_SET)
        else:
            break
"""


@unittest.skipUnless(sys.platform == "linux", "requires Linux child fdinfo")
class MidstreamRecovery(unittest.TestCase):
    def test_motion_resets_timer_then_only_stalled_client_is_replaced(self):
        self.handoff(local=False)

    def test_midstream_local_attempt_moves_to_remote_only_once(self):
        self.handoff(local=True)

    def handoff(self, local):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        root = Path(area.name)
        source = root / "input.mp4"
        source.write_bytes(b"original" * 100)
        output = root / "encoded-video" / "output.mp4"
        output.parent.mkdir()
        output.write_bytes(b"previous output")
        for name in ("route.py", "activity.py", "capacity.py"):
            (root / name).write_bytes(Path(route.__file__).with_name(name).read_bytes())
        (root / "monitor.py").write_text(
            "def poll(peer): return dict(state='connected', ready=True, jobs=0)\n")
        client = root / "client"
        client.write_text("#!" + sys.executable + "\n" + CLIENT)
        client.chmod(0o700)
        ffmpeg = root / "ffmpeg"
        ffmpeg.symlink_to(client)
        (root / "capacity.lock").touch()
        peers = [dict(id=key, name=key, address=f"127.0.0.1:{port}", secret="test", limit=2)
                 for key, port in (("primary", 5050), ("spare", 5051))]
        plan = dict(version=3, enabled=True, peers=peers, localLimit=0,
                    videoGuard=dict(enabled=True, retryStalled=True, minutes=5))
        if local:
            plan.update(peers=peers[1:], localPosition=1, localLimit=1)
        (root / "peer.json").write_text(json.dumps(plan))
        args = ["-i", str(source), "-c:v", "h264", str(output)]
        now = 0
        clients = []
        popen = subprocess.Popen
        ack, notify = os.pipe()
        self.addCleanup(os.close, ack)
        self.addCleanup(os.close, notify)

        def acknowledge():
            self.assertTrue(select.select([ack], [], [], 5)[0], "test client did not acknowledge IO")
            self.assertEqual(os.read(ack, 1), b".")

        def launch(argv, *extra, **options):
            if Path(argv[0]) not in (client, ffmpeg):
                # The actual independent scheduler probe must see the first
                # client's live reservation and the spare's free capacity.
                return popen(argv, *extra, **options)
            self.assertEqual(output.read_bytes(), b"previous output")
            self.assertEqual(source.read_bytes(), b"original" * 100)
            if clients:
                self.assertEqual(len(clients), 1)
                self.assertEqual(clients[0].returncode, -signal.SIGTERM if local else -signal.SIGKILL)
                self.assertTrue(options["env"]["FFMPEG_OVER_IP_CLIENT_ADDRESS"].endswith(":5051"))
                self.assertGreaterEqual(now, 735 + 300)
                clients.append(popen(argv, *extra, **options))
                return clients[-1]
            if local:
                self.assertEqual(Path(argv[0]), ffmpeg)
                options.update(env={}, close_fds=True, pass_fds=())
            else:
                self.assertTrue(options["env"]["FFMPEG_OVER_IP_CLIENT_ADDRESS"].endswith(":5050"))
            options["pass_fds"] += (notify,)
            options["env"]["TEST_ACK"] = str(notify)
            proc = popen(argv, *extra, stdin=subprocess.PIPE, **options)
            clients.append(proc)
            self.addCleanup(proc.stdin.close)
            wait = proc.wait

            def tick(timeout=None):
                nonlocal now
                if timeout != 2 or proc.poll() is not None:
                    return wait(timeout=5)
                if not now:
                    acknowledge()
                now += 15
                self.assertLessEqual(now, 1200, "router never detected the stalled transfer")
                # Frame and media time stay fixed. Only input position, then
                # output data, then an in-place seek prove continuing work.
                command = {255: b"r", 495: b"w", 735: b"s"}.get(now)
                if command:
                    proc.stdin.write(command)
                    proc.stdin.flush()
                    acknowledge()
                raise subprocess.TimeoutExpired(argv, timeout)

            proc.wait = tick
            return proc

        ready = dict(state="connected", ready=True, jobs=1)
        with patch.object(route, "ROOT", root), patch.object(route, "LOCAL", str(ffmpeg)), \
                patch.object(route, "__file__", str(root / "route.py")), \
                patch.object(route, "time", wraps=time) as clock, patch.object(route, "video_duration", return_value=60), \
                patch.object(route.monitor, "poll", return_value=ready), patch.object(route.socket, "create_connection"), \
                patch.object(route.subprocess, "Popen", side_effect=launch):
            clock.monotonic.side_effect = lambda: now
            clock.sleep.side_effect = AssertionError("unexpected wait for an encoder")
            self.assertIsNone(route.main(args))
        self.assertEqual(len(clients), 2)
        self.assertEqual(clients[1].returncode, 0)
        self.assertEqual(output.read_bytes(), b"0000ftyp" + b"final" * 12)
        self.assertEqual(source.read_bytes(), b"original" * 100)
        self.assertEqual(list(output.parent.iterdir()), [output])
        with closing(sqlite3.connect(root / route.activity.DB)) as db:
            self.assertEqual(db.execute("SELECT peer,result FROM history").fetchall(), [("spare", "Done")])
            attempts = json.loads(db.execute("SELECT attempts FROM history").fetchone()[0])
            original = "@local" if local else "primary"
            self.assertEqual([(a["id"], a["reason"]) for a in attempts], [(original, "TransferStalled")])
            self.assertEqual(db.execute("SELECT count(*) FROM running").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT sum(media) FROM work WHERE peer=?", (original,)).fetchone()[0], 30)
            self.assertEqual(db.execute("SELECT sum(completed) FROM work").fetchone()[0], 1)
