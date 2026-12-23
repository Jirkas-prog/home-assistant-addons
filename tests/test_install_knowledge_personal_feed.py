"""Run with the other local Python tests. No production profiles or network."""
from contextlib import closing
from datetime import datetime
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


if __name__ == "__main__":
    unittest.main()
