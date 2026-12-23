"""Mobile summary visibility with real folder grants, HTTPS and a temporary SQLite DB."""
import errno
import json
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

from aiohttp import ClientSession, Fingerprint, web

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "install_knowledge"))
from accounts import Accounts
import analytics_db
import server


DAY = 86_400_000
SUMMARY = "/v1/summary?scope="
EXPORT = "/v1/events?after=0"


def card(index, topic):
    return {"id": f"lesson-{index}", "topic": topic, "title": f"Lesson {index}",
            "summary": "Overview", "body": "Explanation", "question": "Recall?", "answer": "Yes",
            "sources": [{"title": "Source", "url": "https://example.org/lesson"}]}


def event(article, kind, tag="", **fields):
    value = {"uid": str(uuid.uuid4()), "session": str(uuid.uuid4()), "article": article,
             "ts": time.time_ns() // 1_000_000 - DAY, "scope": "account", "kind": kind, "tag": tag,
             "visible": 0, "active": 0, "held": 0, "depth": 0, "position": 1 if article else 0}
    return {**value, **fields}


@unittest.skipUnless(sys.platform == "linux", "HA uses descriptor-relative folder access")
class SummaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for folder, topic in [("rf", "RF"), ("svet", "Svět")]:
            (self.root / folder).mkdir()
            self.write(folder, [card(0, topic)])
        self.tokens = {name: secrets.token_hex(32) for name in ("reader", "other")}
        self.users = Accounts({"accounts": [
            {"id": name, "token": key, "folders": "rf,svet"} for name, key in self.tokens.items()]},
            self.root, server.DEFAULT_FEED, server.validate)
        app = server.create_app(None, data=self.root, resolve=self.users.resolve,
                                feed_provider=self.users.feed, summary_cards=self.users.cards)
        context, pin = server.tls_context({}, self.root)
        self.pin = Fingerprint(bytes.fromhex(pin))
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.TCPSite(runner, "127.0.0.1", 0, ssl_context=context).start()
        self.url = f"https://127.0.0.1:{runner.addresses[0][1]}"
        self.client = ClientSession()
        self.addAsyncCleanup(self.client.close)
        self.install_key = secrets.token_hex(32)
        cards = (await self.request("/v1/feed"))["articles"]
        by_folder = {item["folder"]: item["id"] for item in cards}
        self.rf, self.world = by_folder["rf"], by_folder["svet"]

    def write(self, folder, articles):
        (self.root / folder / "feed.json").write_text(json.dumps({"version": 1, "articles": articles}),
                                                       encoding="utf-8")

    async def request(self, path, *, account="reader", status=200, method="GET", body=None):
        headers = {"Authorization": "Bearer " + self.tokens[account], "X-Knowledge-Account": account,
                   "X-Install-Key": self.install_key}
        async with self.client.request(method, self.url + path, headers=headers,
                                       ssl=self.pin, json=body) as response:
            self.assertEqual(response.status, status)
            self.assertIn("no-store", response.headers["Cache-Control"])
            return await response.json()

    async def post(self, rows, account="reader"):
        result = await self.request("/v1/events", method="POST", account=account, body={"events": rows})
        self.assertEqual(result, {"ok": True})

    async def test_revocation_filters_every_mobile_field_and_keeps_navigation(self):
        allowed = [
            event(self.rf, "visit", "allCards"), event(self.rf, "time", visible=9700, active=4800, depth=82),
            event(self.rf, "hold", "next", held=1350), event(self.rf, "hold", "release", held=450),
            event(self.rf, "vote", "np"), event(self.rf, "heart", "on"), event(self.rf, "recall", "yes"),
            event(self.rf, "detail"), event(self.rf, "source"), event(self.rf, "skip", "swipe"),
            event("", "menu", "library"), event("", "filter", "topic/RF"),
            event("", "filter", "personal"), event("", "search", "query")]
        removed = [
            event(self.world, "visit", ts=allowed[0]["ts"] - 3 * DAY),
            event(self.world, "time", visible=30000), event(self.world, "recall", "no"),
            event(self.world, "menu", "settings"), event("", "filter", "topic/Svět")]
        batch = allowed + removed + [event(self.rf, "visit", scope="bundled")]
        await self.post(batch)
        await self.post(batch)  # Android may retry a completed batch after losing its response.
        await self.post([event(self.rf, "visit")], "other")
        before = await self.request(SUMMARY + "account")
        self.assertEqual((before["count"], before["sessions"], before["days"]),
                         (len(allowed + removed), 2, 2))
        self.assertIn(["filter", "topic/Svět", 1], before["menus"])
        self.users.grants["reader"] = ["rf"]
        summary = await self.request(SUMMARY + "account")
        self.assertEqual(summary, {
            "rows": {self.rf: {"visits": 1, "visible": 9700, "active": 4800, "held": 1800,
                               "holds": 2, "ready": 1, "readyTime": 1350, "skips": 1, "sources": 1,
                               "depth": 82, "details": 1, "attempts": 1, "correct": 1,
                               "last": max(e["ts"] for e in allowed if e["article"])}},
            "menus": [["filter", "personal", 1], ["filter", "topic/RF", 1], ["menu", "library", 1]],
            "sessions": 1, "days": 1, "count": len(allowed)})
        self.assertEqual(len((await self.request(EXPORT))["events"]), len(batch))
        self.users.grants["reader"] = ["rf", "svet"]
        self.assertEqual(await self.request(SUMMARY + "account"), before)

    async def test_no_grants_still_allows_other_sources_offline_upload_export_and_erase(self):
        self.users.grants["reader"] = []
        scopes = ("account", "bundled", "a" * 64)
        await self.post([event(self.rf, "visit", scope=s) for s in scopes])
        await self.post([event(self.rf, "visit")], "other")
        self.assertEqual(await self.request(SUMMARY + "account", status=403), {"error": "access_denied"})
        for scope in scopes[1:]:
            report = await self.request(SUMMARY + scope)
            self.assertEqual(report["count"], 3)  # Legacy total across all sources.
            self.assertEqual(report["rows"][self.rf]["visits"], 1)
        self.assertEqual([e["scope"] for e in (await self.request(EXPORT))["events"]], list(scopes))
        self.assertEqual(await self.request("/v1/events", method="DELETE"), {"ok": True})
        self.assertEqual((await self.request(EXPORT))["events"], [])
        self.assertEqual((await self.request(SUMMARY + "account", account="other"))["count"], 1)

    async def test_missing_invalid_or_unreadable_sources_never_fall_back_to_history(self):
        await self.post([event(self.world, "visit")])
        path = self.root / "svet" / "feed.json"
        path.unlink()
        expected = {"error": "feed_unavailable"}
        self.assertEqual(await self.request(SUMMARY + "account", status=503), expected)
        path.write_text("{", encoding="utf-8")
        self.assertEqual(await self.request(SUMMARY + "account", status=503), expected)
        with patch.object(self.users, "read", side_effect=PermissionError(errno.EACCES, "source")):
            self.assertEqual(await self.request(SUMMARY + "account", status=503), expected)
        self.write("svet", [card(3, "Replacement")])
        result = await self.request(SUMMARY + "account")
        self.assertEqual(result, {"rows": {}, "sessions": 0, "days": 0, "menus": [], "count": 0})
        self.assertEqual(len((await self.request(EXPORT))["events"]), 1)

    async def test_full_library_low_sqlite_limit_and_filtering_before_menu_ranking(self):
        self.users.grants["reader"] = ["rf"]
        self.write("rf", [card(i, f"Topic {i}") for i in range(1000)])
        cards = self.users.cards("reader")
        first, last = cards[0]["id"], cards[-1]["id"]
        visible = [event(first, "visit"), event(last, "visit"), event("", "filter", "topic/Topic 999")]
        hidden = [event("", "filter", f"topic/Removed {i}") for i in range(22) for _ in range(2)]
        await self.post(hidden + visible)
        connect = sqlite3.connect

        def limited(*args, **kwargs):
            db = connect(*args, **kwargs)
            db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 64)
            return db

        with patch.object(analytics_db.sqlite3, "connect", limited):
            result = await self.request(SUMMARY + "account")
        self.assertEqual(set(result["rows"]), {first, last})
        self.assertEqual(result["menus"], [["filter", "topic/Topic 999", 1]])
        self.assertEqual(result["count"], len(visible))


if __name__ == "__main__":
    unittest.main()
