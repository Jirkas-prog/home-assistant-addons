"""Run with the other local Python tests. No production profiles or network."""
from collections import Counter, deque
from contextlib import closing
from datetime import datetime
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid
from zoneinfo import ZoneInfo

from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "install_knowledge"))
from accounts import Accounts
import analytics_db as ledger
import panel
import personal_feed as model
import ranking
import server


def event(key, kind="visit", tag="", when=None):
    return {"uid": str(uuid.uuid4()), "session": str(uuid.uuid4()), "article": key, "kind": kind,
            "tag": tag, "position": 1, "scope": "account", "visible": 0, "active": 0, "depth": 0,
            "held": 0, "ts": when if when is not None else time.time_ns() // 1_000_000}


class Fixture:
    def setup_data(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "analytics.sqlite3"
        self.key = ledger.account_digest("one")
        ledger.transaction(self.path, "init")
        options = {"accounts": [{"id": uid, "token": uuid.uuid4().hex, "folders": "starter"}
                                for uid in ("one", "two")]}
        self.accounts = Accounts(options, self.root, server.DEFAULT_FEED, server.validate,
                                 db_path=self.root / "accounts.sqlite3")
        self.base = dict(model.DEFAULT, roles={"starter-rf": "study", "starter-world": "fun"})
        self.ids = {c["id"]: c["folder"] for c in self.accounts.cards("one")}
        self.fun = [i for i in self.ids if self.ids[i] == "starter-world"]
        self.study = [i for i in self.ids if self.ids[i] == "starter-rf"]
        self.assertTrue(self.fun and self.study)

    def plan(self, uid="one", **kwargs):
        return model.get_plan(self.accounts, self.path, uid, **kwargs)

    def send(self, *batch):
        ledger.transaction(self.path, "append", self.key, batch)

    def profiles(self):
        basic = {k: v for k, v in self.base.items() if k != "time"}
        default = dict(basic, id="default", name="", weighted=False, weights={}, pins=[])
        custom = dict(default, id="weekend", name="Volný čas", weighted=True,
                      weights={"starter-world": 30, "starter-rf": 70}, pins=["starter-rf", "starter-world"])
        return {"active": "weekend", "profiles": [default, custom], "snoozed": {}}


class PersonalFeed(Fixture, unittest.TestCase):
    def setUp(self):
        self.setup_data()

    def test_mix_cap_and_restore(self):
        settings = dict(self.base, learning=True, interval=3, limit=1)
        plan = self.plan(settings=settings)
        self.assertEqual(len(plan["order"]), 33)
        for pos, k in enumerate(plan["order"], 1):
            self.assertEqual(k in self.study, pos % 4 == 0)
        first = plan["order"][0]
        visit = event(first)
        self.send(visit, visit)
        self.send(visit)
        self.assertEqual(self.plan()["counts"][first], 1)
        self.assertNotIn(first, self.plan()["order"])
        self.assertNotIn(first, self.plan("two")["counts"])
        self.assertIn(first, self.plan("two")["order"])
        self.assertIn(first, self.plan(settings=dict(settings, limit=2))["order"])
        self.send(event(first), event(first, "heart", "on"))
        self.assertIn(first, self.plan()["order"])
        self.assertNotIn(first, self.plan(settings=dict(settings, keepFavorites=False))["order"])
        self.send(event(first, "heart", "off"))
        self.assertNotIn(first, self.plan(settings=settings)["order"])
        self.assertIn(first, {a["id"] for a in json.loads(self.accounts.feed("one", self.path))["articles"]})
        self.assertFalse(set(self.plan(settings=self.base)["order"]) & set(self.study))

    def test_empty_cap_and_excluded_folders(self):
        self.send(*(event(i) for i in self.ids))
        self.assertEqual(self.plan(settings=dict(self.base, limit=1))["order"], [])
        self.assertEqual(set(self.plan(settings=dict(self.base, limit=2))["order"]), set(self.fun))
        study_only = dict(self.base, learning=True, roles={**self.base["roles"], "starter-world": "off"})
        self.assertEqual(set(self.plan(settings=study_only)["order"]), set(self.study))
        self.assertEqual(model.mix([1, 2, 3, 4], [11, 12, 13], 2), [1, 2, 11, 3, 4, 12])
        self.assertEqual(model.mix([1, 2, 3], [11], 1), [1, 11, 2, 3])

    def test_rollup_migration_expiry_and_erase(self):
        first = self.fun[0]
        self.send(event(first), event(first, "heart", "on"))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM migrations")
            db.execute("DELETE FROM exposures")
        for _ in range(2):
            ledger.transaction(self.path, "init")
        self.assertEqual(self.plan()["counts"], {first: 1})
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE events SET ts=1")
        ledger.transaction(self.path, "prune")
        self.assertIn(first, self.plan(settings=dict(self.base, limit=1))["order"])
        self.assertEqual(self.plan()["counts"], {first: 1})
        self.assertIn(first, self.plan()["favorites"])
        ledger.transaction(self.path, "erase", self.key)
        self.assertNotIn(first, self.plan()["favorites"])
        self.assertEqual(self.plan()["counts"], {})
        self.assertEqual(self.plan()["settings"]["limit"], 1)

    def test_separate_daily_jobs_and_read_only_preview(self):
        zone = ZoneInfo("Europe/Prague")
        stamp = int(datetime(2026, 12, 23, 2, 45, tzinfo=zone).timestamp() * 1000)
        with patch.object(model, "local_zone", return_value=zone):
            p1 = self.plan(settings=self.base, now=stamp)
            p2 = self.plan("two", settings=dict(self.base, time="05:12"), now=stamp)
            self.assertLess(p1["nextAt"], p2["nextAt"])
            self.assertEqual(model.refresh_due(self.accounts, self.path, p1["nextAt"]-1), (0, 0))
            before = self.path.read_bytes()
            self.plan(now=p1["nextAt"]+1)
            self.assertEqual(before, self.path.read_bytes())
            self.assertEqual(model.refresh_due(self.accounts, self.path, p1["nextAt"]), (1, 0))
            self.assertEqual(model.refresh_due(self.accounts, self.path, p1["nextAt"]+1), (0, 0))
            self.assertEqual(self.plan("two", now=p1["nextAt"])["updatedAt"], stamp)
            self.assertEqual(model.refresh_due(self.accounts, self.path, p2["nextAt"]+60000), (1, 0))
            self.assertEqual(model.refresh_due(self.accounts, self.path, stamp+5*86400000), (2, 0))

    def test_snapshot_stays_stable_until_rebuild(self):
        initial = self.plan(settings=self.base)
        first = initial["order"][0]
        self.send(event(first), event(first, "vote", "nn"))
        self.assertEqual(self.plan()["order"], initial["order"])
        self.assertNotEqual(self.plan(rebuild=True)["order"][0], first)
        self.assertEqual(self.plan("two")["settings"]["limit"], 0)

    def test_timezone_transitions(self):
        zone = ZoneInfo("Europe/Prague")
        def next_local(value):
            when = model.next_run(int(value.timestamp()*1000), "02:30", zone)
            return datetime.fromtimestamp(when/1000, zone)
        self.assertEqual(next_local(datetime(2026, 3, 29, 1, tzinfo=zone)),
                         datetime(2026, 3, 29, 3, tzinfo=zone))
        first = next_local(datetime(2026, 10, 25, 1, tzinfo=zone))
        self.assertEqual(first.fold, 0)
        self.assertEqual(next_local(first).day, 26)

    def test_safe_settings(self):
        for field, invalid in (("learning", 1), ("interval", True), ("interval", 0), ("interval", 51),
                               ("limit", -1), ("limit", 101), ("time", "3:15"), ("time", "24:00"),
                               ("keepFavorites", None), ("roles", {"secret": "fun"}),
                               ("roles", {"starter-rf": "maybe"}), ("extra", True)):
            with self.assertRaises(ValueError):
                self.plan(settings={**self.base, field: invalid})
        with self.assertRaises(ValueError):
            model.studio_plan(self.accounts, self.path, {"account": "one", "rebuild": 1})
        with self.assertRaises(KeyError):
            self.plan("unknown")

    def test_no_passive_idle_signal_or_foreign_article(self):
        now = time.time_ns() // 1_000_000
        cards = {self.fun[0]: {"topic": "Science"}}
        events = [event(self.fun[0], when=now), event(self.fun[1], "source", when=now)]
        idle = event(self.fun[0], "time", when=now)
        idle["visible"] = 80000
        self.assertEqual(ranking.attention(cards, [*events, idle], now)["science"], 0)
        idle.update(active=20000, depth=80)
        self.assertGreater(ranking.attention(cards, [*events, idle], now)["science"], 0)

    def test_existing_settings_and_legacy_writes_preserve_profiles(self):
        initial = self.plan(settings=dict(self.base, learning=True, interval=4))
        default, = initial["mix"]["profiles"]
        self.assertEqual((initial["mix"]["active"], default["name"], default["weighted"]), ("default", "", False))
        self.assertEqual(default["interval"], 4)
        self.assertTrue(all(i in self.study for i in initial["order"][4::5]))
        profiles = self.profiles()
        profiles["snoozed"]["RF"] = time.time_ns() // 1_000_000 + 86_400_000
        plan = self.plan(settings=dict(self.base, mix=profiles, learning=True, limit=2))
        self.assertEqual(set(plan["settings"]), set(model.DEFAULT))
        self.assertEqual(plan["mix"]["profiles"][1]["limit"], 2)
        self.assertTrue(plan["mix"]["profiles"][1]["learning"])
        self.assertNotIn("mix", self.base)
        old = dict(self.base, interval=9, roles={"starter-rf": "off", "starter-world": "fun"})
        for kwargs in ({"settings": old}, {"rebuild": True}, {"save": True}, {}):
            saved = self.plan(**kwargs)
            self.assertEqual(saved["settings"], old)
            self.assertEqual(saved["mix"]["active"], "weekend")
            self.assertEqual(saved["mix"]["snoozed"], profiles["snoozed"])
            first, second = saved["mix"]["profiles"]
            self.assertEqual(first, profiles["profiles"][0])
            self.assertEqual(second, dict(profiles["profiles"][1], interval=9, roles=old["roles"]))
        self.assertEqual(len(self.plan("two")["mix"]["profiles"]), 1)
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT settings FROM feed_plans WHERE client=?", (self.key,)).fetchone()
            self.assertEqual(json.loads(row[0]), old)
        ledger.transaction(self.path, "erase", self.key)
        erased = self.plan()
        self.assertEqual(erased["settings"], old)
        self.assertEqual((erased["mix"]["active"], erased["mix"]["snoozed"]), ("default", {}))
        self.assertFalse(erased["mix"]["profiles"][0]["weighted"])
        self.assertNotIn("Volný čas", json.dumps(erased, ensure_ascii=False))

    def test_smooth_weights_ties_exhaustion_and_no_fallback(self):
        queues = {k: deque((k, n) for n in range(10)) for k in "dcba"}
        order = model.weighted_order(queues, {"a": 40, "b": 30, "c": 20})  # d defaults to ten
        self.assertEqual(Counter(k for k, _ in order[:10]), {"a": 4, "b": 3, "c": 2, "d": 1})
        for key in "abcd":
            self.assertEqual([num for k, num in order if k == key], list(range(10)))
        self.assertEqual(model.weighted_order({"b": deque([2, 4]), "a": deque([1, 3])}, {}), [1, 2, 3, 4])
        self.assertEqual(model.weighted_order({"a": deque([1])}, {"a": 0}), [])
        profiles = self.profiles()
        settings = dict(self.base, mix=profiles, learning=True)
        plan, cards = model.snapshot(self.accounts, self.path, "one", settings=settings)
        self.assertEqual(sum(i in self.study for i in plan["order"][:10]), 7)
        for folder in self.base["roles"]:
            self.assertEqual([cid for cid in plan["order"] if self.ids[cid] == folder],
                             [card["id"] for card in cards if card["folder"] == folder])
        self.assertEqual(set(self.plan(settings=dict(settings, learning=False))["order"]), set(self.fun))
        profiles["profiles"][1]["weights"] = dict.fromkeys(self.base["roles"], 0)
        plan, cards = model.snapshot(self.accounts, self.path, "one", settings=settings)
        self.assertEqual(plan["order"], [])
        self.assertEqual({card["id"] for card in cards}, self.ids.keys())
        profiles["profiles"][1]["weighted"] = False
        self.assertTrue(self.plan(settings=settings)["order"])

    def test_upgrade_profile_switch_and_erase_during_rebuild(self):
        baseline = dict(self.base, interval=6, learning=True, time="04:12")
        previous = self.plan(settings=baseline)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP TABLE feed_mix")  # Temporary pre-profile database.
        ledger.transaction(self.path, "init")
        before = self.path.read_bytes()
        self.assertEqual(self.plan(), previous)
        self.assertEqual(before, self.path.read_bytes())
        first = self.plan(settings=dict(baseline, mix=self.profiles()))
        switched = dict(first["mix"], active="default")
        plan = self.plan(settings=dict(self.base, mix=switched, time="04:12"))
        self.assertFalse(plan["mix"]["profiles"][0]["weighted"])
        self.assertEqual(plan["mix"]["profiles"][1]["interval"], 6)
        self.assertTrue(plan["mix"]["profiles"][1]["learning"])
        ledger.transaction(self.path, "init")
        self.assertEqual(self.plan()["mix"], switched)

        rank = model.trained_order
        def delayed(*args):
            output = rank(*args)
            ledger.transaction(self.path, "erase", self.key)
            return output
        with patch.object(model, "trained_order", side_effect=delayed), self.assertRaises(ValueError):
            self.plan(rebuild=True)
        self.assertEqual(len(self.plan()["mix"]["profiles"]), 1)

    def test_topic_pause_expires_live_and_caps_apply_in_both_modes(self):
        now = time.time_ns() // 1_000_000
        for enabled in (True, False):
            profiles = self.profiles()
            profiles["profiles"][1]["weighted"] = enabled
            profiles["snoozed"]["RF"] = now + 60_000
            settings = dict(self.base, mix=profiles, learning=True, limit=1)
            first = self.plan(settings=settings, now=now)
            self.assertFalse(set(first["order"]) & set(self.study))
            seen = first["order"][0]
            self.send(event(seen))
            self.assertNotIn(seen, self.plan(now=now + 100)["order"])
            self.send(event(seen, "heart", "on"))
            self.assertIn(seen, self.plan(now=now + 100)["order"])
            after = self.plan(now=now + 60_000)
            self.assertEqual(after["mix"]["snoozed"], {})
            self.assertTrue(set(after["order"]) & set(self.study))
            ledger.transaction(self.path, "erase", self.key)

    def test_latest_valid_quiz_by_time_then_sequence_expires_without_job(self):
        now = time.time_ns() // 1_000_000 - 10_000
        a, b, c = self.study[:3]
        self.plan(settings=self.base, now=now)
        self.send(event(a, "recall", "no", now), event(a, "recall", "yes", now),
                  event(a, "recall", "no", now - 1), event(a, "recall", "unexpected", now),
                  event(b, "recall", "no", now - 1000), event(c, "recall", "yes", now + 100),
                  dict(event(b, "recall", "yes", now), scope="bundled"),
                  event("removed", "recall", "no", now))
        self.assertEqual(self.plan(now=now)["answers"], {a: "yes", b: "no"})
        self.assertEqual(self.plan("two", now=now)["answers"], {})
        self.assertEqual(self.plan(now=now + ledger.RETENTION_MS)["answers"], {a: "yes", c: "yes"})
        self.assertEqual(self.plan(now=now + ledger.RETENTION_MS + 101)["answers"], {})
        ledger.transaction(self.path, "erase", self.key)
        self.assertEqual(self.plan()["answers"], {})

    def test_revoked_folder_disappears_even_from_inactive_profiles_and_studio_progress(self):
        profiles = self.profiles()
        profiles["profiles"][0].update(pins=["starter-rf"], weights={"starter-rf": 70})
        profiles["snoozed"]["RF"] = time.time_ns() // 1_000_000 + 86_400_000
        self.plan(settings=dict(self.base, mix=profiles))
        forbidden = self.study[0]
        self.send(event(forbidden), event(forbidden, "heart", "on"), event(forbidden, "recall", "no"))
        self.accounts.update_user("one", "One", ["starter-world"])
        studio = model.studio_plan(self.accounts, self.path, {"account": "one"})
        self.assertEqual(set(studio["progress"]), {"starter-world"})
        for obj in (studio, json.loads(self.accounts.feed("one", self.path))):
            self.assertNotIn(forbidden, json.dumps(obj))
            self.assertNotIn("starter-rf", json.dumps(obj))
        self.assertEqual(self.plan()["mix"]["snoozed"], {})
        self.assertEqual(self.plan()["mix"]["profiles"][1]["pins"], ["starter-world"])
        with self.assertRaises(ValueError):
            self.plan(settings=dict(self.plan()["settings"], mix=profiles))
        self.accounts.update_user("one", "One", [])
        with self.assertRaises(PermissionError):
            self.plan()

    def test_invalid_profiles_are_atomic_and_oversize_feed_cannot_be_saved(self):
        now = time.time_ns() // 1_000_000
        before = self.plan(settings=self.base, now=now)
        profiles = self.profiles()
        default, custom = profiles["profiles"]
        invalid = [None, {}, dict(profiles, extra=True), dict(profiles, active="absent"),
                   dict(profiles, profiles=[custom]), dict(profiles, profiles=[default, default]),
                   dict(profiles, profiles=[default, custom, dict(custom, id="other", name=" VOLNÝ ČAS ")]),
                   dict(profiles, profiles=[default] + [dict(custom, id=str(n), name=str(n)) for n in range(12)],
                        active="default")]
        for snooze in ({"RF": True}, {"RF": now + model.SNOOZE_MS + 1}, {"RF": -1},
                        {"unknown": now + 2000}, []):
            invalid.append(dict(profiles, snoozed=snooze))
        for patch_fields in ({"id": "../rf"}, {"id": "a" * 33}, {"name": ""}, {"name": "a" * 41},
                             {"name": "Default"}, {"name": "VÝCHOZÍ"},
                             {"name": "x\ny"}, {"name": "x\u202e"}, {"time": "03:00"},
                             {"weighted": 1}, {"weights": {"starter-rf": False}},
                             {"weights": {"starter-rf": 101}}, {"weights": {"starter-world": -1}},
                             {"weights": {"other": 1}}, {"pins": ["starter-rf"] * 2}, {"pins": ["other"]},
                             {"roles": {"other": "study"}}, {"learning": None}, {"limit": -1}):
            invalid.append(dict(profiles, profiles=[default, dict(custom, **patch_fields)]))
        for data in invalid:
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.plan(settings=dict(self.base, limit=1, mix=data), now=now)
        with patch.object(model, "MAX_BYTES", 100), self.assertRaises(ValueError):
            self.plan(settings=dict(self.base, limit=2, mix=profiles), now=now)
        self.assertEqual(self.plan(now=now), before)


class PlanApi(Fixture, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.setup_data()
        self.enterContext(patch.object(panel, "SUPERVISOR_IP", "127.0.0.1"))
        self.client = TestClient(TestServer(panel.create_panel(self.accounts, self.path, "f"*64)))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.headers = {"X-Remote-User-Id": "a"*32, "X-Remote-User-Groups": "system-admin"}

    async def test_admin_and_reader(self):
        async def post(path, body, status=200):
            r = await self.client.post("/api/"+path, json=body, headers=self.headers)
            self.assertEqual(r.status, status, await r.text() if r.status != status else "")
            return await r.json()
        anon = await self.client.post("/api/studio/plan", json={"account": "one"})
        self.assertEqual(anon.status, 403)
        result = await post("studio/plan", {"account": "one", "settings": self.base})
        self.assertEqual(result["settings"], self.base)
        for hidden in [True, False]:
            selected = await post("studio/select", {"account": "one", "invisible": hidden})
            auth = {"mode": "session", "session": selected["session"], "account": "one"}
            data = await post("reader", auth)
            self.assertEqual(data["personalization"]["settings"], self.base)
            result = await post("preferences", dict(auth, settings=dict(self.base, interval=2)),
                                403 if hidden else 200)
            self.assertEqual(self.plan()["settings"]["interval"], 3 if hidden else 2)

    async def test_mobile_uses_only_authenticated_account(self):
        app = server.create_app(None, data=self.root, resolve=lambda t: "one" if t == "ok" else None,
                                feed_provider=self.accounts.feed, summary_cards=self.accounts.cards,
                                directory=self.accounts)
        async with TestClient(TestServer(app)) as phone:
            route = "/v1/preferences"
            headers = {"Authorization": "Bearer ok"}
            self.assertEqual((await phone.get(route)).status, 401)
            self.assertEqual((await phone.post(route, headers=headers,
                                               json={"account": "two", "settings": self.base})).status, 400)
            r = await phone.post(route, headers=headers, json={"settings": dict(self.base, limit=2)})
            self.assertEqual(r.status, 200)
            r = await phone.get("/v1/feed", headers=headers)
            self.assertEqual((await r.json())["personalization"]["settings"]["limit"], 2)
            self.assertEqual(self.plan("two")["settings"]["limit"], 0)

    async def test_cross_client_profiles_hidden_mode_and_studio_progress(self):
        async def panel_post(path, form, status=200):
            res = await self.client.post("/api/" + path, headers=self.headers, json=form)
            self.assertEqual(res.status, status)
            return await res.json()
        profiles = self.profiles()
        settings = dict(self.base, mix=profiles)
        a, b = self.study[:2]
        self.send(event(a), event(a), event(a, "recall", "no"), event(a, "recall", "yes"), event(b, "recall", "no"))
        for body in ({"settings": settings}, {"rebuild": True}, {}):
            plan = await panel_post("studio/plan", dict(body, account="one"))
            self.assertEqual(plan["settings"], self.base)
            self.assertEqual(plan["mix"], profiles)
            self.assertEqual(plan["progress"]["starter-rf"],
                             {"total": len(self.study), "opened": 1, "correct": 1, "wrong": 1})
        for hidden in (True, False):
            session = await panel_post("studio/select", {"account": "one", "invisible": hidden})
            auth = {"mode": "session", "session": session["session"], "account": "one"}
            feed = (await panel_post("reader", auth))["personalization"]
            self.assertEqual(feed["mix"], profiles)
            self.assertEqual(feed["answers"], {a: "yes", b: "no"})
            self.assertNotIn("progress", feed)
            await panel_post("preferences", dict(auth, settings=settings), 403 if hidden else 200)
        payload = json.dumps(dict(auth, settings=settings)).encode()
        for size, expected in ((1024 * 1024, 200), (1024 * 1024 + 1, 413)):
            response = await self.client.post("/api/preferences", headers={**self.headers,
                                              "Content-Type": "application/json"},
                                              data=io.BytesIO(payload.ljust(size, b" ")))
            self.assertEqual(response.status, expected)
        app = server.create_app(None, data=self.root, resolve=lambda t: "one", directory=self.accounts,
                                feed_provider=self.accounts.feed, summary_cards=self.accounts.cards)
        async with TestClient(TestServer(app)) as phone:
            headers = {"Authorization": "Bearer test", "Content-Type": "application/json"}
            old = {"settings": dict(self.base, interval=5)}
            response = await phone.post("/v1/preferences", headers=headers, json=old)
            self.assertEqual(response.status, 200)
            active = (await response.json())["mix"]["profiles"][1]
            self.assertEqual(active, dict(profiles["profiles"][1], interval=5))
            payload = json.dumps({"settings": settings}).encode()
            for size, expected in ((1024 * 1024, 200), (1024 * 1024 + 1, 413)):
                response = await phone.post("/v1/preferences", headers=headers,
                                            data=io.BytesIO(payload.ljust(size, b" ")))
                self.assertEqual(response.status, expected)
            response = await phone.get("/v1/feed", headers=headers)
            feed = (await response.json())["personalization"]
            self.assertEqual(feed["settings"], self.base)
            self.assertEqual(feed["mix"], profiles)
            self.assertEqual(feed["answers"], {a: "yes", b: "no"})
            self.assertNotIn("progress", feed)


if __name__ == "__main__":
    unittest.main()
