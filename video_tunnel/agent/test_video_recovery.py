"""Exercise the actual watchdog state machine without Docker, Redis or a live hold."""
import json
import subprocess
import unittest
from copy import deepcopy
from unittest.mock import patch

import video_recovery as guard


def job(index=12, matched=False):
    return dict(id=str(index), asset=f"12345678-9abc-4def-b012-{index:012d}", started=1000+index,
                locked=True, matched=matched, progress="0")


def sample():
    return dict(pid=500, paused=False, waiting=100, busy=False, unknown=0, rows=[job()])


class VideoWatch(unittest.TestCase):
    def setUp(self):
        for name in ("time", "backup_running", "policy", "snapshot", "success_ids", "restart",
                     "report", "save", "Drain", "command", "run", "outputs", "interrupted"):
            change = patch.object(guard, name)
            change.start()
            self.addCleanup(change.stop)
        self.settings = {"enabled": True, "minutes": 15}
        self.s = sample()
        self.watch = guard.Watch("test_immich", {})
        self.saved = []
        guard.save.side_effect = lambda receipt: self.saved.append(deepcopy(receipt))
        guard.policy.return_value = self.settings
        guard.snapshot.return_value = self.s
        guard.backup_running.return_value = False
        guard.success_ids.side_effect = lambda unit, rows: {r["id"] for r in rows}
        guard.outputs.return_value = {}
        guard.interrupted.return_value = {}
        self.hold = guard.Drain.return_value
        self.hold.reply.return_value = b"held"
        self.hold.check.return_value = True
        guard.command.side_effect = lambda unit, op, token: [op, token]
        self.events = []
        self.cleanup = "released"
        guard.run.side_effect = self.run_probe

    def run_probe(self, *args):
        if args[0] == "cleanup":
            return self.cleanup
        if "s6-svstat" in args:
            return "true true 501"
        if "XREVRANGE" in args:
            return json.dumps(self.events)
        self.fail(f"Unexpected command: {args}")

    def tick(self, elapsed):
        guard.time.monotonic.return_value = elapsed
        guard.time.time.return_value = 1700000000 + elapsed
        return self.watch.tick()

    def before_threshold(self):
        for t in range(0, 900, 60):
            self.assertEqual(self.tick(t)["state"], "observing")
        guard.Drain.assert_not_called()

    def start_hold(self):
        self.before_threshold()
        result = self.tick(900)
        self.assertEqual(result["state"], "draining")
        self.assertEqual(result["poll_seconds"], guard.DRAIN_POLL)
        self.assertIn("owner", self.saved[-1])
        guard.Drain.assert_called_once_with("test_immich", self.saved[-1]["owner"])
        self.s["paused"] = True
        guard.restart.assert_not_called()

    def test_only_the_proven_attempt_needs_to_stall_while_others_advance(self):
        self.s.update(busy=True)
        for t in range(0, 901, 60):
            self.s["rows"] = [job(), job(40+t, matched=True)]
            self.s["waiting"] -= 1
            r = self.tick(t)
            self.assertEqual((r["active"], r["matched"], r["jobs"], r["observed_seconds"]),
                             (2, 1, "12", t))
        self.assertEqual(r["state"], "draining")
        guard.success_ids.assert_called_once_with("test_immich", [job()])
        self.s["paused"] = True
        self.assertEqual(self.tick(915)["state"], "draining")
        self.s["rows"] = [job()]  # An unmatched client is still flushing its output.
        self.assertEqual(self.tick(930)["state"], "draining")
        guard.restart.assert_not_called()
        self.hold.close.assert_not_called()

    def test_active_encoder_or_missing_completion_log_never_suffices(self):
        self.s["rows"][0]["matched"] = True
        self.s["busy"] = True
        for t in range(0, 960, 60):
            self.assertEqual(self.tick(t)["state"], "normal")
        guard.success_ids.assert_not_called()
        self.s.update(rows=[job()], busy=False)
        guard.success_ids.side_effect = None
        guard.success_ids.return_value = set()
        for t in range(960, 2160, 60):
            self.assertEqual(self.tick(t)["suspects"], 0)
        guard.success_ids.return_value = {"12"}
        self.assertEqual(self.tick(2160)["observed_seconds"], 0)
        guard.Drain.assert_not_called()
        guard.restart.assert_not_called()

    def test_one_minute_requires_a_second_unchanged_observation(self):
        self.settings["minutes"] = 1
        self.assertEqual(self.tick(0)["state"], "observing")
        self.assertEqual(self.tick(59)["state"], "observing")
        guard.Drain.assert_not_called()
        self.assertEqual(self.tick(60)["state"], "draining")
        guard.restart.assert_not_called()

    def test_unproven_siblings_do_not_occupy_the_queue_during_a_futile_drain(self):
        self.s["rows"] += [job(13), job(14), job(15, matched=True)]
        guard.success_ids.side_effect = lambda *_: {"12"}
        self.before_threshold()
        self.assertEqual(self.tick(900)["state"], "awaiting-evidence")
        guard.Drain.assert_not_called()
        guard.interrupted.return_value = {"13":[123,1,2,3,4], "14":[123,1,3,4,5]}
        for t in range(960, 1860, 60):
            state = self.tick(t)
            self.assertEqual((state["state"], state["via_database"]), ("awaiting-evidence", 2))
        guard.Drain.assert_not_called()
        self.assertEqual(self.tick(1860)["state"], "draining")
        self.s.update(paused=True, busy=True)
        self.assertEqual(self.tick(1875)["state"], "draining")
        guard.restart.assert_not_called()
        self.s.update(busy=False, rows=self.s["rows"][:3])
        self.assertEqual(self.tick(1890)["state"], "verifying")
        guard.restart.assert_called_once_with("test_immich", 500, 3)

    def test_source_disappearance_and_epoch_change_prevent_database_recovery(self):
        guard.success_ids.side_effect = lambda *_: set()
        guard.interrupted.return_value = {"12":[123,1,2,3,4]}
        self.before_threshold()
        guard.interrupted.return_value = {"12":[124,1,2,3,4]}
        self.assertEqual(self.tick(900)["observed_seconds"], 0)
        guard.interrupted.return_value = {}
        self.assertEqual(self.tick(960)["suspects"], 0)
        guard.Drain.assert_not_called()
        guard.restart.assert_not_called()

    def test_routing_is_not_encoding_or_a_stalled_attempt(self):
        self.s.update(busy=True, rows=[job(i, matched=True) for i in range(5)] +
                      [dict(job(i), routing=True) for i in (12, 13)])
        for t in range(0, 1201, 60):
            r = self.tick(t)
            self.assertEqual((r["active"], r["matched"], r["routing"], r["suspects"]),
                             (7, 5, 2, 0))
        guard.success_ids.assert_not_called()
        guard.outputs.assert_not_called()
        guard.Drain.assert_not_called()
        guard.restart.assert_not_called()

    def test_router_reappearance_discards_proof_and_prevents_restart(self):
        self.before_threshold()
        self.s["rows"][0]["routing"] = True
        self.assertEqual(self.tick(900)["suspects"], 0)
        self.assertFalse(guard.idle(dict(self.s, paused=True), {guard.attempt(self.s, job())}))
        self.s["rows"][0]["routing"] = False
        self.assertEqual(self.tick(960)["observed_seconds"], 0)
        guard.Drain.assert_not_called()
        guard.restart.assert_not_called()

    def test_router_during_an_owned_pause_releases_hold_without_restart(self):
        self.start_hold()
        self.s.update(busy=True, rows=[dict(job(), routing=True)])
        self.assertEqual(self.tick(915)["state"], "changed")
        self.hold.close.assert_called_once()
        guard.restart.assert_not_called()

    def test_progress_pid_asset_new_attempt_or_monitoring_gap_reset_the_timer(self):
        for edit in ("progress", "pid", "asset", "started", "gap", "locked", "matched"):
            with self.subTest(edit=edit):
                self.watch = guard.Watch("test_immich", {})
                self.s.update(sample())
                self.before_threshold()
                row = self.s["rows"][0]
                if edit == "pid":
                    self.s["pid"] += 1
                elif edit == "gap":
                    self.assertEqual(self.tick(1200)["observed_seconds"], 0)
                    continue
                else:
                    row[edit] = dict(progress="50", asset=job(50)["asset"], started=2000,
                                     locked=False, matched=True)[edit]
                self.assertEqual(self.tick(900)["observed_seconds"], 0)
        guard.Drain.assert_not_called()

    def test_manual_pause_resets_observation_and_never_resumes_the_queue(self):
        self.before_threshold()
        self.s["paused"] = True
        self.assertEqual(self.tick(900)["state"], "paused")
        self.s["paused"] = False
        self.assertEqual(self.tick(960)["observed_seconds"], 0)
        guard.Drain.assert_not_called()
        guard.run.assert_not_called()

    def test_stable_output_survives_log_retry_intervals_and_drain(self):
        guard.success_ids.side_effect = lambda *_: set()
        guard.outputs.return_value = {"12": [1,2,1000,3000]}
        self.start_hold()
        self.s["busy"] = True
        for t in range(915, 1216, 15):
            report = self.tick(t)
            self.assertEqual((report["state"], report["observed_seconds"]), ("draining", t))
        guard.success_ids.assert_called_once()
        self.s["busy"] = False
        self.assertEqual(self.tick(1230)["state"], "verifying")
        guard.restart.assert_called_once_with("test_immich", 500, 1)

    def test_rotated_log_requires_continuously_unchanged_output(self):
        guard.success_ids.side_effect = lambda *_: set()
        guard.outputs.return_value = {"12": [1,2,1000,3000]}
        self.before_threshold()
        guard.outputs.return_value = {"12": [1,3,2000,4000]}
        self.assertEqual(self.tick(900)["observed_seconds"], 0)
        self.assertEqual(self.tick(960)["via_output"], 1)
        guard.outputs.return_value = {}
        self.assertEqual(self.tick(1020)["suspects"], 0)
        guard.Drain.assert_not_called()

    def test_refuse_new_hold_on_backup_unknown_job_or_policy_change(self):
        self.before_threshold()
        guard.backup_running.return_value = True
        self.assertEqual(self.tick(900)["state"], "backup-running")
        guard.backup_running.return_value = False
        self.s["unknown"] = 1
        self.assertEqual(self.tick(960)["state"], "video-busy")
        self.s["unknown"] = 0
        guard.policy.side_effect = [self.settings, dict(self.settings, enabled=False)]
        self.assertEqual(self.tick(1020)["state"], "changed")
        guard.Drain.assert_not_called()
        guard.restart.assert_not_called()

    def test_pause_acquisition_race_preserves_user_pause(self):
        self.before_threshold()
        self.hold.reply.return_value = b"manual"
        self.cleanup = "lost"
        self.assertEqual(self.tick(900)["state"], "changed")
        self.hold.close.assert_called_once()
        self.assertNotIn("owner", self.saved[-1])
        guard.restart.assert_not_called()

    def test_lost_ownership_during_hold_aborts_restart(self):
        self.start_hold()
        self.hold.check.return_value = False
        self.cleanup = "lost"
        self.assertEqual(self.tick(915)["state"], "changed")
        self.hold.close.assert_called_once()
        guard.restart.assert_not_called()
        self.assertEqual(self.tick(975)["state"], "paused")

    def test_disabling_mid_drain_returns_to_monitoring_and_releases(self):
        self.start_hold()
        self.settings["enabled"] = False
        result = self.tick(915)
        self.assertEqual((result["mode"], result["state"]), ("off", "monitor-only"))
        self.hold.close.assert_called_once()
        guard.restart.assert_not_called()
        self.assertNotIn("owner", self.watch.receipt)

    def test_recheck_blocks_restart_on_new_encoder_or_worker_or_manual_resume(self):
        self.start_hold()
        guard.snapshot.side_effect = [self.s, dict(self.s, busy=True)]
        self.assertEqual(self.tick(915)["state"], "changed")
        self.hold.close.assert_called_once()
        guard.restart.assert_not_called()
        expected = {guard.attempt(self.s, job())}
        self.assertTrue(guard.idle(self.s, expected))
        for change in (dict(pid=501), dict(paused=False), dict(unknown=1), dict(rows=[]),
                       dict(rows=[job(), job(55)]), dict(rows=[dict(job(), locked=False)])):
            self.assertFalse(guard.idle(dict(self.s, **change), expected))

    def test_backup_starting_at_last_check_aborts_the_hold(self):
        self.start_hold()
        guard.backup_running.side_effect = [False, True]
        self.assertEqual(self.tick(915)["state"], "changed")
        self.hold.close.assert_called_once()
        guard.restart.assert_not_called()

    def test_drain_waits_for_progressing_batch_but_obeys_absolute_limit(self):
        self.s.update(busy=True, rows=[job(),job(15,True),job(16,True),job(17,True)])
        with patch.object(guard,"MAX_DRAIN",30), patch.object(guard,"MAX_TOTAL_DRAIN",55):
            self.start_hold()
            self.s["rows"].pop()
            self.assertEqual(self.tick(920)["state"],"draining")
            self.assertEqual(self.tick(935)["state"],"draining")
            self.s["rows"].pop()
            self.assertEqual(self.tick(940)["state"],"draining")
            self.assertEqual(self.tick(955)["state"],"cooldown")
        self.hold.close.assert_called_once()
        guard.restart.assert_not_called()

    def test_drain_timeout_releases_intake_and_blocks_rapid_repeat(self):
        with patch.object(guard, "MAX_DRAIN", 30):
            self.start_hold()
        self.s["busy"] = True
        self.assertEqual(self.tick(930)["state"], "cooldown")
        self.s.update(paused=False, busy=False)
        self.assertEqual(self.tick(990)["state"], "cooldown")
        self.hold.close.assert_called_once()
        guard.Drain.assert_called_once()
        guard.restart.assert_not_called()

    def test_interrupted_hold_is_cleaned_before_new_observation(self):
        self.start_hold()
        token = self.watch.receipt["owner"]
        self.watch = guard.Watch("test_immich", deepcopy(self.saved[-1]))
        self.cleanup = "lost"  # Companion has already exited, then a human paused.
        self.assertEqual(self.tick(915)["state"], "paused")
        guard.command.assert_called_once_with("test_immich", "cleanup", token)
        self.assertNotIn("owner", self.saved[-1])
        guard.restart.assert_not_called()

    def test_probe_failure_resets_observations_and_releases_the_hold(self):
        self.start_hold()
        guard.snapshot.side_effect = subprocess.TimeoutExpired("probe", 10)
        with self.assertRaises(subprocess.TimeoutExpired):
            self.tick(915)
        self.watch.reset()  # Main loop's error handler.
        self.hold.close.assert_called_once()
        self.assertEqual(self.watch.tracked, {})
        self.assertNotIn("owner", self.watch.receipt)
        guard.restart.assert_not_called()

    def test_restart_once_and_verify_new_pid_old_attempts_gone_and_progress(self):
        self.s["rows"].append(job(13))
        self.start_hold()
        self.assertEqual(self.tick(915)["state"], "verifying")
        guard.restart.assert_called_once_with("test_immich", 500, 2)
        self.hold.close.assert_called_once()
        self.assertEqual(self.saved[-1]["attempts"], [["12", 1012], ["13", 1013]])
        self.assertNotIn("owner", self.saved[-1])
        self.s["paused"] = False
        self.assertEqual(self.tick(975)["state"], "verifying")  # Same worker.
        self.s["pid"] += 1
        self.events = [["123-0", ["event", "completed"]]]
        self.assertEqual(self.tick(1035)["state"], "verifying")  # Old attempt remains.
        self.s["rows"] = [job(40, matched=True)]
        self.events = [["125-0", ["event", "active"]]]
        self.assertEqual(self.tick(1095)["state"], "verifying")
        self.events.append(["126-0", ["event", "completed"]])
        self.assertEqual(self.tick(1155)["state"], "recovered")
        self.assertGreater(self.saved[-1]["verified_at"], self.saved[-1]["at"])
        self.s["rows"] = [job(41)]
        for t in range(1215, 2116, 60):
            result = self.tick(t)
        self.assertEqual(result["state"], "cooldown")
        guard.restart.assert_called_once()

    def test_failed_restart_has_a_durable_receipt_and_is_not_repeated(self):
        self.start_hold()
        guard.restart.side_effect = subprocess.CalledProcessError(1, "worker")
        with self.assertRaises(subprocess.CalledProcessError):
            self.tick(915)
        self.assertIn("at", self.saved[-1])
        self.watch.reset()
        self.watch = guard.Watch("test_immich", deepcopy(self.saved[-1]))
        self.s["paused"] = False
        self.assertEqual(self.tick(2000)["state"], "check-worker")
        self.s.update(pid=501, waiting=0, rows=[])
        self.assertEqual(self.tick(2060)["state"], "recovered")
        guard.restart.assert_called_once()


if __name__ == "__main__":
    unittest.main()
