"""Priority, failover and process-level exclusion for grouped video routes."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing, contextmanager, ExitStack
from pathlib import Path
from unittest.mock import patch

import capacity
import route


ARGS = ["-i", "test.mp4", "-c:v", "h264", "/media/encoded-video/out.mp4"]


class Waiting(Exception):
    pass


class GroupRouting(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name)
        self.args = ARGS.copy()
        self.args[1] = str(self.root / "test.mp4")
        self.args[-1] = str(self.root / "encoded-video" / "out.mp4")
        Path(self.args[1]).write_bytes(b"input")
        Path(self.args[-1]).parent.mkdir()
        self.lock = self.root / "capacity.lock"
        self.lock.touch()
        self.config = dict(version=3, enabled=True, localLimit=1, policy="overflow",
                           peers=[dict(id="a", limit=1), dict(id="b", limit=2)],
                           solo=["b", "@local"])
        change = patch.object(route, "ROOT", self.root)
        change.start()
        self.addCleanup(change.stop)
        self.write()

    def write(self, **updates):
        self.config.update(updates)
        (self.root / "peer.json").write_text(json.dumps(self.config))

    def select(self, retry=None, full=None, args=ARGS):
        with patch.object(route, "time", wraps=route.time) as clock:
            clock.sleep.side_effect = Waiting
            with closing(route.slots(args, retry or {}, full)) as candidates:
                try:
                    peer, _ = next(candidates)
                except Waiting:
                    return "wait"
                return peer["id"] if peer else "@local"

    @contextmanager
    def worker(self, key, solo=False, root=None):
        program = """
import sys
from contextlib import nullcontext
from pathlib import Path
from capacity import reserve, elect_solo
path, key = Path(sys.argv[1]), sys.argv[2]
group = elect_solo(path / "solo.lock", key) if sys.argv[3] == "True" else nullcontext(True)
with group as selected:
    if not selected:
        print("rejected", flush=True)
    else:
        with reserve(path / "capacity.lock", key, 8) as slot:
            print("acquired" if slot else "full", flush=True)
            if slot:
                sys.stdin.read(1)
"""
        with subprocess.Popen([sys.executable, "-B", "-c", program, str(root or self.root), key, str(solo)],
                              cwd=Path(__file__).parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
            try:
                self.assertEqual(p.stdout.readline().strip(), b"acquired")
                yield p
            finally:
                p.stdin.close()
                p.wait(timeout=5)

    def test_fill_parallel_then_only_first_solo_and_wait_if_full(self):
        self.assertEqual(self.select(), "a")
        with self.worker("a"):
            self.assertEqual(self.select(), "b")
            with self.worker("b", True):
                self.assertEqual(self.select(), "b")
                with self.worker("b", True):
                    self.assertEqual(self.select(), "wait")
                self.assertEqual(self.select(), "b")
        self.assertEqual(self.select(), "a")

    def test_parallel_priority_skips_full_top_but_outage_never_overflows(self):
        self.write(solo=["@local"], policy="outage")
        with self.worker("a"):
            self.assertEqual(self.select(), "b")
            with self.worker("b"), self.worker("b"):
                self.assertEqual(self.select(), "wait")
            self.assertEqual(self.select(retry={"b": float("inf")}), "wait")
        retry = {"a": route.time.monotonic()+10, "b": float("inf")}
        self.assertEqual(self.select(retry), "@local")
        self.assertEqual(self.select(args=[*ARGS[:3],"hevc",ARGS[-1]]), "@local")

    def test_offline_or_paused_first_solo_fails_over_not_when_full(self):
        self.write(solo=["a", "b", "@local"])
        self.assertEqual(self.select(retry={"a": route.time.monotonic()+10}), "b")
        self.assertEqual(self.select(full={"a": route.time.monotonic()+10}), "wait")
        self.config["peers"][0]["drain"] = True
        self.write()
        self.assertEqual(self.select(), "b")
        with patch.object(route, "encode_peer", side_effect=["Offline"]) as encode, \
                patch.object(route, "local_video", return_value=0):
            self.assertEqual(route.main(self.args), 0)
            self.assertEqual(encode.call_args.args[0]["id"], "b")

    def test_offline_probe_shared_across_jobs_preserves_outage_fallback(self):
        pc = self.config["peers"][0]
        pc.update(address="example.invalid:5050", secret="example-only")
        self.write(policy="outage")
        with patch.object(route.monitor, "poll", return_value=dict(state="offline")):
            self.assertEqual(route.encode_peer(pc, [], self.args, lambda: None), "Offline")
        self.assertEqual(self.select(), "b")
        with self.worker("b", True), self.worker("b", True):
            self.assertEqual(self.select(), "wait")
        with patch.object(route.monitor, "poll", return_value=dict(state="connected", jobs=1, ready=False)):
            self.assertEqual(route.poll_encoder(pc)["state"], "connected")
        self.assertEqual(self.select(), "a")

    def test_external_pc_busy_report_preserves_rank_and_policy(self):
        self.write(policy="outage")
        with patch.object(route.monitor, "poll", return_value=dict(state="connected", ready=False, jobs=1)), \
                patch.object(route, "time", wraps=route.time) as clock:
            clock.sleep.side_effect = Waiting
            with self.assertRaises(Waiting):
                route.main(self.args)
            self.assertEqual(route.monitor.poll.call_count, 1)
        self.assertEqual(self.select(full={"a": route.time.monotonic()+10}), "wait")
        self.write(policy="overflow")
        self.assertEqual(self.select(full={"a": route.time.monotonic()+10}), "b")

    def test_current_solo_owner_survives_reorder_removal_and_abnormal_exit(self):
        self.write(solo=["a", "b", "@local"])
        with self.worker("b", True) as b:
            self.assertEqual(self.select(), "b")
            self.write(peers=[dict(id="a")], solo=["a", "@local"])
            self.assertEqual(self.select(), "wait")
            b.kill()
            b.wait(timeout=5)
            self.assertEqual(self.select(), "a")

    def test_global_capacity_and_per_installation_election_are_independent(self):
        second = self.root / "other"
        second.mkdir()
        os.link(self.lock, second / "capacity.lock")
        with self.worker("a", True, second):
            self.assertEqual(self.select(), "b")
            self.write(solo=["a", "b", "@local"])
            self.assertEqual(self.select(), "wait")

    def test_local_can_lead_either_list_or_be_disabled(self):
        self.write(localPosition=1, solo=["b"])
        self.assertEqual(self.select(), "@local")
        with self.worker("@local"):
            self.assertEqual(self.select(), "a")
        self.write(solo=["@local","a","b"])
        with self.worker("@local", True):
            self.assertEqual(self.select(), "wait")
        self.write(localLimit=0)
        self.assertEqual(self.select(), "a")
        self.write(enabled=False,localLimit=1)
        self.assertEqual(self.select(), "@local")

    def test_election_contention_waits_and_never_uses_another_device(self):
        self.write(solo=["a", "b", "@local"])
        with patch.object(capacity, "lock_byte", return_value=False) as lock:
            self.assertEqual(self.select(), "wait")
            lock.assert_called_once()

    def test_simultaneous_workers_elect_a_single_device(self):
        program = """
import sys
from pathlib import Path
from capacity import elect_solo
print("ready", flush=True)
sys.stdin.readline()
with elect_solo(Path(sys.argv[1]), sys.argv[2]) as selected:
    print(sys.argv[2] if selected else "wait", flush=True)
    sys.stdin.readline()
"""
        with ExitStack() as stack:
            workers = [stack.enter_context(subprocess.Popen(
                [sys.executable, "-B", "-c", program, str(self.root / "solo.lock"), device],
                cwd=Path(__file__).parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE))
                for device in ("a", "b", "a", "b")]
            try:
                for p in workers:
                    self.assertEqual(p.stdout.readline().strip(), b"ready")
                for p in workers:
                    p.stdin.write(b"start\n")
                    p.stdin.flush()
                owners = {p.stdout.readline().strip() for p in workers} - {b"wait"}
                self.assertIn(owners, ({b"a"}, {b"b"}))
            finally:
                for p in workers:
                    p.stdin.close()
                    p.wait(timeout=5)

    def test_election_refuses_a_hard_link_to_other_data(self):
        other = self.root / "unrelated"
        other.write_bytes(b"X" * 32)
        os.link(other, self.root / "solo.lock")
        with self.assertRaises(OSError):
            with capacity.elect_solo(self.root / "solo.lock", "a"):
                self.fail("Unexpected admission")
        self.assertEqual(other.read_bytes(), b"X" * 32)


if __name__ == "__main__":
    unittest.main()
