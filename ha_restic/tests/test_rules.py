"""Schedule and retention policy on disposable settings and archive files."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from engine import DEFAULTS, Engine, _retention
from server import Controller, idle
from storage import read_json, save


SOURCE, TARGET = "/media/source", "/share/dest"
LEGACY = dict(source=SOURCE, target=TARGET, accepted=True, enabled=False, schedule="02:15", reserve_gb=1)
DAILY = dict(weekdays=list(range(1, 8)), keep_daily=7, keep_weekly=4)
CUSTOM = dict(weekdays=[1, 7], keep_daily=1, keep_weekly=0)


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("storage.sync_dir"))
        self.enterContext(patch("server.subprocess.check_output", return_value="restic test"))
        self.enterContext(patch("server.list_mounts", return_value={}))
        self.enterContext(patch("engine.list_mounts", return_value={}))
        self.settings = self.data / "settings.json"
        save(self.settings, dict(LEGACY, repository_sha256="a" * 64))

    def test_upgrade_schedule_and_manage_preserve_rules_and_repository(self):
        controller = Controller(self.data)
        self.assertEqual(controller.engine.config["policy"], DAILY)
        self.assertNotIn("policy", read_json(self.settings))
        controller.start("config", dict(LEGACY, policy=CUSTOM))
        controller.start("config", dict(LEGACY, schedule="03:10"))
        engine = Engine(self.data, Mock())
        self.assertEqual(engine.config, dict(LEGACY, schedule="03:10", policy=CUSTOM))

        job = dict(source=SOURCE, target=TARGET, enabled=False)
        proposal = dict(jobs=[job], accepted=True, enabled=False, schedule="03:10", reserve_gb=1)
        engine.manage(proposal, {})
        restarted = Controller(self.data)
        self.assertEqual(restarted.engine.config["policy"], CUSTOM)
        self.assertEqual(restarted.engine.config["jobs"], [job])
        self.assertEqual(read_json(self.settings)["repositories"], {TARGET: "a" * 64})
        old_client = dict(restarted.engine.config, reserve_gb=2)
        old_client.pop("policy")
        restarted.start("config", old_client)
        self.assertEqual(read_json(self.settings)["policy"], CUSTOM)
        self.assertEqual(read_json(self.settings)["reserve_gb"], 2)
        restarted.start("config", dict(old_client, policy=DAILY))
        self.assertNotIn("policy", read_json(self.settings))
        self.assertEqual(Engine(self.data, Mock()).config["policy"], DAILY)

    def test_existing_multi_drive_settings_and_interrupted_job(self):
        job = dict(source=SOURCE, target=TARGET, enabled=True)
        save(self.settings, dict(LEGACY, enabled=True, jobs=[job]))
        self.assertEqual(Engine(self.data, Mock()).config["policy"], DAILY)
        save(self.settings, dict(LEGACY, enabled=True, jobs=[job], policy=CUSTOM))
        save(self.data / "last-job.json", dict(idle(), action="backup", running=True))
        restored = Controller(self.data)
        self.assertFalse(restored.engine.config["enabled"])
        self.assertEqual(read_json(self.settings)["policy"], CUSTOM)

    def test_invalid_changes_never_write_or_reassign_disks(self):
        controller = Controller(self.data)
        before = self.settings.read_bytes()
        invalid = [None, [], {}, dict(CUSTOM, extra=True), dict(weekdays=[1], keep_daily=3)]
        invalid += [dict(CUSTOM, weekdays=value) for value in
                    (None, [], "1", [0], [8], [1, 1], [3, 1], [True], [1.0], ["1"], [{}])]
        invalid += [dict(CUSTOM, keep_daily=value) for value in (0, 366, 1.0, True, "2")]
        invalid += [dict(CUSTOM, keep_weekly=value) for value in (-1, 105, 0.0, False, None)]
        for policy in invalid:
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                controller.start("config", dict(LEGACY, policy=policy))
        with self.assertRaisesRegex(ValueError, "change drives"):
            controller.start("config", dict(LEGACY, target="/share/other", policy=CUSTOM))
        with self.assertRaisesRegex(ValueError, "schedule settings"):
            controller.start("setup", dict(config=dict(LEGACY, policy=CUSTOM), devices=[1, 2]))
        proposal = dict(jobs=[], enabled=False, accepted=False, schedule="03:10", reserve_gb=1)
        with self.assertRaisesRegex(ValueError, "schedule settings"):
            controller.start("manage", dict(config=dict(proposal, policy=CUSTOM), devices={}))
        self.assertEqual(self.settings.read_bytes(), before)
        self.assertFalse(controller.last_run.exists())
        maximum = dict(weekdays=[7], keep_daily=365, keep_weekly=104)
        controller.start("config", dict(LEGACY, policy=maximum))
        self.assertEqual(Engine(self.data, Mock()).config["policy"], maximum)

    def test_invalid_policy_on_disk_cannot_silently_change_rotation(self):
        for jobs in ({}, dict(jobs=[dict(source=SOURCE, target=TARGET, enabled=True)])):
            save(self.settings, dict(LEGACY, policy=dict(CUSTOM, keep_daily=0), **jobs))
            with self.assertRaisesRegex(ValueError, "Daily retention"):
                Engine(self.data, Mock())
        save(self.settings, dict(DEFAULTS, policy=dict(DAILY, keep_daily=7.0)))
        with self.assertRaisesRegex(ValueError, "Daily retention"):
            Engine(self.data, Mock())

    def test_only_selected_local_days_once_per_slot_even_after_restart(self):
        controller = Controller(self.data)
        with patch("server.datetime") as clock, patch.object(controller.engine, "setup_status", return_value="ready"):
            clock.now.return_value.astimezone.return_value = datetime(2026, 10, 24, 10)
            controller.start("config", dict(LEGACY, enabled=True, policy=CUSTOM))
        self.assertFalse(controller.last_run.exists())  # Saturday was never due.
        with patch.object(Controller, "start") as start:
            controller.tick(datetime(2026, 10, 24, 23, 59))
            controller.tick(datetime(2026, 10, 25, 2, 14))
            start.assert_not_called()
            controller.tick(datetime(2026, 10, 25, 2, 15))
            restarted = Controller(self.data)
            restarted.tick(datetime(2026, 10, 25, 2, 15, fold=1))
            start.assert_called_once_with("backup", {})
            restarted.tick(datetime(2026, 10, 26, 3))
            restarted.tick(datetime(2026, 10, 27, 3))
            self.assertEqual(start.call_count, 2)

    def test_saving_after_the_daily_slot_does_not_trigger_a_backup(self):
        controller = Controller(self.data)
        monday = datetime(2026, 10, 26, 10)
        with patch("server.datetime") as clock, patch.object(controller.engine, "setup_status", return_value="ready"):
            clock.now.return_value.astimezone.return_value = monday
            controller.start("config", dict(LEGACY, enabled=True, policy=CUSTOM))
        self.assertEqual(read_json(controller.last_run), {"day": "2026-10-26"})
        with patch.object(Controller, "start") as start:
            Controller(self.data).tick(monday)
            start.assert_not_called()

    def test_rotation_changes_only_after_a_successful_backup(self):
        # Exercise the real signed manifest and archive rotation, with no HA or Restic process.
        base = self.data / "fixture"
        for directory in ("HA", "history"):
            (base / directory).mkdir(parents=True)
        controller = Controller(self.data)
        engine = controller.engine
        engine.key.write_bytes(b"9" * 64 + b"\n")
        repo = Mock()
        snapshots = {}
        repo.snapshots.return_value = snapshots
        engine._base = Mock(return_value=base)
        engine._repository = Mock(return_value=repo)
        engine._mounts = Mock(return_value={})
        engine._nonempty = Mock()
        engine._guard = Mock()
        self.enterContext(patch("engine.sync_dir"))
        self.enterContext(patch("engine.shutil.disk_usage", return_value=Mock(free=10**10)))

        class Clock(datetime):
            day = 14

            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, cls.day, 12, tzinfo=timezone.utc).astimezone(tz)

        def archive(directory, *args, **kwargs):
            path = directory / f"ha-202612{Clock.day}T120000Z-00112233.tar"
            path.write_bytes(b"fixture")
            return path

        def backup(sources, run_id, **kwargs):
            snapshot = f"{Clock.day:064x}"
            snapshots[snapshot] = dict(hostname="ha-restic", paths=[SOURCE], tags=["ha-restic:" + run_id])
            return dict(snapshot_id=snapshot, data_added_packed=1)

        repo.backup.side_effect = backup
        self.enterContext(patch("engine.datetime", Clock))
        self.enterContext(patch("engine.create_archive", archive))
        engine.backup()
        Clock.day += 1
        engine.backup()
        original = engine.history()
        self.assertEqual(len(original), 2)
        controller.start("config", dict(LEGACY, policy=CUSTOM))
        self.assertEqual(engine.history(), original)
        with patch("engine.create_archive", side_effect=RuntimeError("export failed")):
            with self.assertRaisesRegex(RuntimeError, "export failed"):
                engine.backup()
        self.assertEqual(engine.history(), original)
        repo.run.assert_not_called()
        Clock.day += 1
        engine.backup()
        latest, = engine.history()
        self.assertEqual(latest["snapshot"], f"{Clock.day:064x}")
        self.assertTrue((base / latest["archive"]).is_file())
        for row in original:
            self.assertFalse((base / row["archive"]).exists())
        self.assertEqual([c for c in repo.run.call_args_list if c.args[0] == "forget"],
                         [call("forget", row["snapshot"]) for row in reversed(original)])


class RetentionPolicyTests(unittest.TestCase):
    @staticmethod
    def row(day, *sources):
        when = datetime(2025, 1, 6, 12) + timedelta(days=day)
        return dict(id=str(day), time=when.astimezone().isoformat(), source=sources[0], sources=list(sources))

    def test_weekly_overlaps_and_protected_sources(self):
        rows = [self.row(day, SOURCE) for day in (14, 13, 12, 6, 5)]
        policy = dict(CUSTOM, keep_daily=1, keep_weekly=3)
        _, obsolete, _ = _retention(rows, [SOURCE], policy)
        self.assertEqual([g.id for g in obsolete], ["5", "12"])

        other = "/media/second"
        rows = [self.row(6, SOURCE, "/media/paused"), self.row(5, SOURCE), self.row(4, SOURCE),
                self.row(3, SOURCE, other), self.row(2, other), self.row(1, SOURCE)]
        protected, obsolete, pressure = _retention(rows, [SOURCE, other], CUSTOM)
        self.assertEqual(protected, {"3", "5"})
        self.assertEqual([g.id for g in obsolete], ["1", "2", "4"])
        self.assertEqual(pressure, _retention(rows, [SOURCE, other], DAILY)[2])
