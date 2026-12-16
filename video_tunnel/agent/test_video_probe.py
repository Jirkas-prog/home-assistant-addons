import datetime
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import video_probe as probe


A = "12345678-9abc-4def-b012-3456789abcde"
B = "87654321-abcd-4ef0-8321-fedcba987654"
DEST = "/media/encoded-video/ab/cd/" + A + ".mp4"
ROUTE = ["python3", "/config/video-tunnel/route.py", "-i", "/private/family recording.MOV",
         "-c:v", "h264", DEST]
CLIENT = ["/config/video-tunnel/client", "-i", "/input.mp4", "/output.mp4"]
STAGED = ["ffmpeg", "-i", "video", "/media/encoded-video/.video-tunnel-demo/output.mp4"]
START = int(datetime.datetime.fromisoformat("2025-01-02T03:04:05+00:00").timestamp())*1000


def job(index="12", asset=A, marker=None):
    return [index, "AssetEncodeVideo", str(START), json.dumps({"id": asset}), "0", 26000, marker]


def log(asset=A, stamp="2025-01-02T03:04:05.001000000Z"):
    return (stamp + " \x1b[32m[Nest] 201 - LOG\x1b[39m "
            "\x1b[33m[Microservices:MediaService]\x1b[39m "
            "\x1b[32mSuccessfully encoded " + asset + "\x1b[39m").encode()


class VideoProbe(unittest.TestCase):
    def processes(self, *commands, parents=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i, args in enumerate(commands):
                directory = root / str(810000 + i)
                directory.mkdir()
                (directory / "cmdline").write_bytes(b"\0".join(v.encode() for v in args) + b"\0")
                parent = (parents or {}).get(i, 1)
                (directory / "stat").write_text(f"{directory.name} (video ) process) S {parent} 1 1")
            return probe._encoders(root)

    def test_waiting_and_probing_routers_are_protected_but_not_encoding(self):
        for parent in (ROUTE, ROUTE[1:]):
            self.assertEqual(self.processes(parent), (True, set(), {A}))
            self.assertEqual(self.processes(parent, ["ffprobe", "-i", DEST], parents={1:810000}),
                             (True, set(), {A}))
            self.assertEqual(self.processes(parent, CLIENT), (True, set(), {A}))

    def test_only_the_router_with_an_encoder_child_is_matched(self):
        for child in (CLIENT, STAGED):
            waiting = [*ROUTE[:-1], DEST.replace(A, B)]
            self.assertEqual(self.processes(child, waiting, ROUTE, parents={0:810002}),
                             (True, {A}, {B}))
            self.assertEqual(self.processes(ROUTE, child, parents={1:810000}),
                             (True, {A}, set()))

    def test_direct_and_legacy_ffmpeg_are_still_matched(self):
        direct = ["/usr/bin/ffmpeg", *ROUTE[2:]]
        self.assertEqual(self.processes(direct), (True, {A}, set()))
        self.assertEqual(self.processes(ROUTE, direct, parents={1:810000}), (True, {A}, set()))

    def test_unmatched_and_staged_encoders_remain_busy(self):
        for cmd in (CLIENT, STAGED,
                    ["python3", "/config/video-tunnel/route.py", "-i", "video", "unknown.mp4"],
                    ["ffmpeg", "-i", DEST, "output.jpg"]):
            self.assertEqual(self.processes(cmd), (True, set(), set()))
        self.assertEqual(self.processes(["node", "route.py", "-i", DEST, "output.jpg"]),
                         (False, set(), set()))

    def test_unreadable_process_is_not_an_idle_worker(self):
        with patch.object(Path, "read_bytes", side_effect=PermissionError()):
            with self.assertRaises(PermissionError):
                self.processes(["ffmpeg", "-i", "input", DEST])

    def test_child_exit_during_scan_still_blocks_a_restart(self):
        raw = b"\0".join(v.encode() for v in CLIENT) + b"\0"
        with patch.object(Path, "read_bytes", side_effect=[raw, ProcessLookupError()]):
            self.assertEqual(self.processes(CLIENT), (True, set(), set()))
        with patch.object(Path, "read_bytes", side_effect=[raw, b"invalid"]):
            with self.assertRaises(ValueError):
                self.processes(CLIENT)

    def test_active_rows_are_matched_by_asset_and_keep_attempt_identity(self):
        a, b = job(), job("13", B)
        b[4:6] = [None, -1]
        s = probe._parse([1, 150, 2, [a, b]], 777, True, {A}, {B})
        self.assertEqual((s["paused"], s["waiting"], s["unknown"], s["busy"], s["pid"]),
                         (True, 150, 0, True, 777))
        self.assertEqual(s["rows"], [
            dict(id="12", asset=A, started=START, progress="0", locked=True, matched=True, routing=False),
            dict(id="13", asset=B, started=START, progress="", locked=False, matched=False, routing=True)])

    def test_skip_missing_data_duplicate_and_overflow_never_look_idle(self):
        for row in (job(marker="skipped"), job("batch"), job("10", "bad"), [],
                    ["1", "AssetEncodeVideo", "0", "{}", None, -1, None],
                    ["2", "AssetEncodeVideoQueueAll", "123", "{}", None, 2345, None]):
            s = probe._parse([0, 0, 1, [row]], 1, False, set())
            self.assertEqual((s["unknown"], s["rows"]), (1, []))
        for duplicate in (job("13"), job("12", B)):
            s = probe._parse([0, 0, 3, [job(), duplicate]], 1, False, set())
            self.assertEqual((s["unknown"], s["rows"]), (3, []))

    def test_queue_is_sampled_once_with_readonly_lua_and_stable_pid(self):
        with patch.object(probe, "_worker", side_effect=[800, 801]), \
             patch.object(probe.subprocess, "check_output", return_value=b"[0,5,0,[]]") as query, \
             patch.object(probe, "_encoders", return_value=(False, set(), set())):
            with self.assertRaises(ValueError):
                probe._inside()
            query.assert_called_once()
            self.assertEqual(query.call_args.args[0][:3], ["redis-cli", "--json", "EVAL_RO"])

    def test_proof_must_be_full_current_and_in_the_correct_logger(self):
        rows = [dict(id="13", asset=A, started=START), dict(id="16", asset=B, started=START)]
        invalid = [log(stamp="2025-01-02T03:04:04.999000000Z"), log(A[:10]),
                   log(stamp="2099-01-01T00:00:00.001000000Z"), log(A+"f"),
                   log().replace(b"MediaService", b"StorageService"),
                   log().replace(b"Successfully encoded", b"Transcoding video")]
        with patch.object(probe, "_logs", side_effect=lambda *args: (v for v in [*invalid, log(B)])) as read:
            self.assertEqual(probe.success_ids("demo", rows), {"16"})
            read.assert_called_once_with("demo", START//1000)
        with patch.object(probe, "_logs", side_effect=lambda *args: (v for v in [log(), log(B)])):
            self.assertEqual(probe.success_ids("demo", rows), {"13", "16"})

    def test_no_query_for_empty_or_ambiguous_evidence(self):
        row = dict(id="13", asset=A, started=START)
        with patch.object(probe, "_logs") as read:
            self.assertEqual(probe.success_ids("demo", []), set())
            self.assertEqual(probe.success_ids("demo", [row, dict(row, id="15")]), set())
            read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
