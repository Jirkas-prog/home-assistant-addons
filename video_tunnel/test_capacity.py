import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import threading

import capacity
import computers
import queue_limit
import route
import studio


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
                # Only intercept the router's wait. Popen.wait(timeout) also sleeps
                # while reaping the helper process on Unix.
                with patch.object(route,"time",wraps=route.time) as clock:
                    clock.sleep.side_effect = release_pi
                    with contextlib.closing(route.slots(args,{})) as candidates:
                        self.assertEqual(next(candidates),(None,None))
                    clock.sleep.assert_called_once_with(1)

    def test_local_priority_obeys_shared_capacity_and_never_uses_a_disabled_slot(self):
        args=["-i","a.mp4","-c:v","h264","/data/encoded-video/out.mp4"]
        cfg=dict(version=3,enabled=True,peers=[{"id":"a"},{"id":"b"}],localLimit=1)
        def first(**overrides):
            (self.root/"peer.json").write_text(json.dumps(dict(cfg,**overrides)))
            with contextlib.closing(route.slots(args,{})) as candidates:
                peer,_=next(candidates)
                return peer["id"] if peer else "@local"
        with patch.object(route,"ROOT",self.root):
            self.assertEqual(first(),"a")
            self.assertEqual(first(localPosition=0),"a")
            self.assertEqual(first(localPosition=1),"@local")
            self.assertEqual(first(localPosition=1,localLimit=0),"a")
            self.assertEqual(first(localPosition=2,enabled=False),"@local")
            args[3]="hevc"
            self.assertEqual(first(localPosition=2),"@local")
            with self.assertRaisesRegex(RuntimeError,"No compatible encoder"):
                first(localPosition=1,localLimit=0)
            args[3]="h264"
            with self.worker("@local",1):
                self.assertEqual(first(localPosition=1),"a")
                self.assertEqual(first(localPosition=1,localLimit=2),"@local")
            with self.worker("a",1):
                self.assertEqual(first(localPosition=2),"@local")
                self.assertEqual(first(localPosition=0),"b")
                self.assertEqual(first(localPosition=2,localLimit=0),"b")

    def test_waiting_job_reads_new_priority_when_capacity_becomes_available(self):
        args=["-i","a.mp4","-c:v","h264","/data/encoded-video/out.mp4"]
        path=self.root/"peer.json"
        cfg=dict(version=3,enabled=True,peers=[{"id":"a"}],localLimit=1)
        path.write_text(json.dumps(cfg))
        with patch.object(route,"ROOT",self.root), self.worker("a",1), self.worker("@local",1):
            def reconfigure(_):
                # Both become eligible on the same retry, and priority flips.
                cfg.update(localPosition=1,localLimit=2,peers=[{"id":"a","limit":2}])
                path.write_text(json.dumps(cfg))
            with patch.object(route,"time",wraps=route.time) as clock:
                clock.sleep.side_effect=reconfigure
                with contextlib.closing(route.slots(args,{})) as candidates:
                    self.assertEqual(next(candidates),(None,None))
                clock.sleep.assert_called_once_with(1)

    def test_queue_sum_and_only_video_config_updated(self):
        peers={"a":{"limit":2},"b":{"limit":3,"drain":True}}
        plan={"order":["a","b"],"enabled":True,"localLimit":1}
        self.assertEqual(computers.total_slots(plan,peers),6)
        self.assertEqual(computers.total_slots(dict(plan,localPosition=1),peers),6)
        self.assertEqual(computers.total_slots(dict(plan,enabled=False),peers),1)
        cfg={"job":{"videoConversion":{"concurrency":1},"smartSearch":{"concurrency":2}},"ffmpeg":{"crf":26}}
        with patch.object(queue_limit,"request",return_value=cfg) as request:
            queue_limit.update("instance",{},cfg,6)
            self.assertEqual(request.call_args_list[0].args[3],{
                "job":{"videoConversion":{"concurrency":6},"smartSearch":{"concurrency":2}},"ffmpeg":{"crf":26}})
            request.reset_mock()
            queue_limit.update("instance",{},cfg,6)
            request.assert_not_called()

    def test_readonly_persists_across_sync_and_disconnect(self):
        slug="example_immich"
        core=SimpleNamespace(LOCK=threading.Lock(),targets=lambda:[slug])
        cfg={"job":{"videoConversion":{"concurrency":7}}}
        with patch.object(studio,"ROOT",self.root), patch.object(queue_limit,"request",return_value=cfg) as api:
            studio.write("computers",{"peers":{},"plans":{slug:{"order":[],"enabled":False,"localLimit":3}}})
            studio.write("queue-connections",{slug:{"port":8080,"key":"fixture","original":1,"last":7}})
            queue_limit.allow(slug,False)
            queue_limit.sync(core)
            self.assertEqual(queue_limit.states[slug]["actual"],7)
            self.assertEqual(queue_limit.states[slug]["status"],"readonly")
            api.assert_called_once()
            api.reset_mock()
            queue_limit.disconnect(slug)
            api.assert_not_called()

    def test_invalid_replacement_preserves_key_and_scope(self):
        slug="example_immich"
        prior={slug:{"key":"previous-fixture","port":8080,"original":2}}
        with patch.object(studio,"ROOT",self.root), patch.object(queue_limit,"request",return_value={"permissions":["all"]}):
            studio.write("queue-connections",prior)
            with self.assertRaisesRegex(ValueError,"queuePermissions"):
                queue_limit.connect(slug,8080,"replacement-fixture")
            self.assertEqual(studio.read("queue-connections",{}),prior)

    def test_wizard_verifies_replacement_before_retiring_old_key_and_logs_out(self):
        slug="example_immich"
        old="00000000-0000-4000-8000-000000000001"
        new="00000000-0000-4000-8000-000000000002"
        calls=[]
        def fake_api(slug,port,headers,method,path,body=None):
            calls.append((method,path))
            if path=="auth/login": return {"accessToken":"session"}
            if path=="api-keys": return {"id":new,"secret":"replacement-fixture"}
            if path=="api-keys/me": return {"id":new,"permissions":sorted(queue_limit.PERMISSIONS)}
            if path=="admin/config": return {"job":{"videoConversion":{"concurrency":3}}}
        with patch.object(studio,"ROOT",self.root),patch.object(queue_limit,"api",side_effect=fake_api):
            studio.write("queue-connections",{slug:{"id":old,"original":1,"last":3}})
            self.assertEqual(queue_limit.generate(slug,8080,"user","credential"),"queueKeyReady")
            self.assertEqual(calls[-3:],[("GET","admin/config"),("DELETE","api-keys/"+old),("POST","auth/logout")])
            self.assertEqual(studio.read("queue-connections",{})[slug]["id"],new)
