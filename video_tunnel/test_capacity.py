import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import capacity
import computers
import queue_limit
import route


class ParallelEncoders(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name)
        self.file = self.root / "capacity.lock"
        self.file.touch()

    @contextlib.contextmanager
    def worker(self, device, limit):
        program = """
import sys
from pathlib import Path
from capacity import reserve
with reserve(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])) as got:
    print(int(got), flush=True)
    if got: sys.stdin.read(1)
"""
        with subprocess.Popen([sys.executable, "-c", program, str(self.file), device, str(limit)],
                              cwd=Path(__file__).parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
            try:
                self.assertEqual(p.stdout.readline().strip(), b"1")
                yield p
            finally:
                p.stdin.close()
                p.wait(timeout=5)

    def test_device_limit_shared_across_paths_and_released_after_exit(self):
        other = self.root / "another-immich.lock"
        os.link(self.file,other)
        with self.worker("pc", 2) as first, self.worker("pc", 2):
            with capacity.reserve(other,"pc",2) as available:
                self.assertFalse(available)
            with capacity.reserve(other,"another-device",1) as available:
                self.assertTrue(available)
            first.kill()
            first.wait(timeout=5)
            with capacity.reserve(other,"pc",1) as available:
                self.assertFalse(available)
        with capacity.reserve(other,"pc",1) as available:
            self.assertTrue(available)

    def test_full_devices_dispatch_next_or_wait_for_capacity(self):
        args=["-i","a.mp4","-c:v","h264","/data/encoded-video/out.mp4"]
        peers=[{"id":"a","limit":1},{"id":"b","limit":1}]
        (self.root/"peer.json").write_text(json.dumps(dict(version=3,enabled=True,peers=peers,localLimit=1)))
        with patch.object(route,"ROOT",self.root), self.worker("a",1):
            with contextlib.closing(route.slots(args,{})) as candidates:
                self.assertEqual(next(candidates)[0]["id"],"b")
            with self.worker("b",1), self.worker("@local",1) as pi:
                def release_pi(_):
                    pi.kill()
                    pi.wait(timeout=5)
                with patch.object(route.time,"sleep",side_effect=release_pi) as waited:
                    with contextlib.closing(route.slots(args,{})) as candidates:
                        self.assertEqual(next(candidates),(None,None))
                    waited.assert_called_once()

    def test_queue_sum_and_only_video_config_updated(self):
        peers={"a":{"limit":2},"b":{"limit":3,"drain":True}}
        plan={"order":["a","b"],"enabled":True,"localLimit":1}
        self.assertEqual(computers.total_slots(plan,peers),6)
        self.assertEqual(computers.total_slots(dict(plan,enabled=False),peers),1)
        cfg={"job":{"videoConversion":{"concurrency":1},"smartSearch":{"concurrency":2}},"ffmpeg":{"crf":26}}
        with patch.object(queue_limit,"request",return_value=cfg) as request:
            queue_limit.update("instance",{},cfg,6)
            self.assertEqual(request.call_args_list[0].args[3],{
                "job":{"videoConversion":{"concurrency":6},"smartSearch":{"concurrency":2}},"ffmpeg":{"crf":26}})
            request.reset_mock()
            queue_limit.update("instance",{},cfg,6)
            request.assert_not_called()
