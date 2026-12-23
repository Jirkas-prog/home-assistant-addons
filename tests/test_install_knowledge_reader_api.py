"""Exercise the actual Ingress reader on loopback with synthetic cards, users and SQLite."""
from contextlib import closing
import json
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "install_knowledge"))
from accounts import Accounts
import analytics_db
import panel
import server


DAY = 86_400_000
USER, PEER, BLOCKED = ("a" * 32, "b" * 32, "c" * 32)
HEADER = "X-Remote-User-Id"
LINKED = {"mode": "linked", "account": "student"}
EMPTY = {"heart": False, "vote": "", "seen": False, "level": 0, "due": 0}
ROUTES = ("reader", "events", "summary", "reader/feedback")


def lesson(key, topic):
    return {"id": key, "title": key + " lesson", "topic": topic, "tags": [topic],
            "summary": key + " summary", "body": key + " private article",
            "question": key + " question?", "answer": key + " answer",
            "sources": [{"title": key + " reference", "url": "https://example.org/" + key}]}


class ReaderAPI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.db = root / "analytics.sqlite3"
        analytics_db.transaction(self.db, "init")
        starter = root / "fixture.json"
        starter.write_text(json.dumps({"version": 1, "articles": [
            lesson("alpha", "RF"), lesson("beta", "RF"), lesson("private", "History")
        ]}), encoding="utf-8")
        entries = [{"id": name, "ha_user_id": ha_id, "folders": folders,
                    "token": secrets.token_hex(32)} for name, ha_id, folders in [
                        ("student", USER, "starter-rf"), ("peer", PEER, "starter"),
                        ("blocked", BLOCKED, "none")]]
        self.tokens = {entry["id"]: entry["token"] for entry in entries}
        self.users = Accounts({"accounts": entries}, root, starter, server.validate)
        self.a, self.b, self.hidden = [card["id"] for card in self.users.cards("peer")]
        self.now = time.time_ns() // 1_000_000 - 10_000
        self.visit_session = str(uuid4())
        self.enterContext(patch.object(panel, "SUPERVISOR_IP", "127.0.0.1"))
        self.client = await self.listen()

    async def listen(self):
        app = panel.create_panel(self.users, self.db, "d" * 64)
        client = TestClient(TestServer(app, host="127.0.0.1"))
        self.addAsyncCleanup(client.close)
        await client.start_server()
        return client

    def event(self, card, kind="visit", tag="", age=0, **changes):
        return {"uid": str(uuid4()), "session": self.visit_session, "article": card,
                "scope": "account", "ts": self.now - age, "kind": kind, "tag": tag,
                "active": 0, "visible": 0, "held": 0, "depth": 0, "position": 1, **changes}

    def suggestion(self, article=None):
        return {"id": uuid4().hex, "text": "Doplnit druhý příklad.", "openedAt": self.now,
                "context": {"client": "web", "source": "ha", "page": "feed", "view": "detail",
                            "section": "RF", "articleId": article or self.a,
                            "articleTitle": "alpha lesson", "topic": "RF", "position": 1}}

    def transaction(self, op, arg, account="student"):
        return analytics_db.transaction(self.db, op, analytics_db.account_digest(account), arg)

    def seed(self, events, account="student"):
        self.transaction("append", analytics_db.check_batch({"events": events}), account)

    async def post(self, route, auth=LINKED, status=200, *, events=None, user=USER,
                   headers=None, client=None):
        body = dict(auth)
        if route == "events":
            body["events"] = [] if events is None else events
        if route == "reader/feedback":
            body.setdefault("feedback", self.suggestion())
        if headers is None:
            headers = {} if user is None else {HEADER: user}
        async with (client or self.client).post("/api/" + route, headers=headers,
                                               json=body, allow_redirects=False) as response:
            raw = await response.read()
            self.assertEqual(response.status, status, route)
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertNotIn("Set-Cookie", response.headers)
            for value in self.tokens.values():
                self.assertNotIn(value.encode(), raw)
            if "session" in auth:
                self.assertNotIn(auth["session"].encode(), raw)
            if status != 200:
                self.assertNotIn(b"private article", raw)
                self.assertNotIn(self.hidden.encode(), raw)
                return
            return await response.json()

    async def session(self):
        result = await self.post("overview", {"mode": "token", "token": self.tokens["peer"]})
        self.assertEqual(result["account"], "peer")
        return {"mode": "session", "session": result["session"], "account": "peer"}

    async def test_feedback_preserves_authenticated_identity_and_is_readable_only_by_its_author(self):
        route = "reader/feedback"
        auth = await self.session()  # The HA user is linked to student but authenticates as peer here.
        before = await self.post("reader", auth)
        item = self.suggestion()
        payload = dict(auth, feedback=item)
        for _ in range(2):
            self.assertEqual(await self.post(route, payload), {"ok": True, "id": item["id"]})
        await self.post(route, dict(auth, feedback=dict(item, text="Different")), 409)
        self.assertEqual(await self.post("reader", auth), before)
        self.assertEqual((await self.post("summary", auth))["count"], 0)
        self.assertEqual(self.transaction("export", 0, "peer")["events"], [])
        self.assertNotIn(auth["session"].encode(), self.db.read_bytes())
        self.assertFalse(any(token.encode() in self.db.read_bytes() for token in self.tokens.values()))
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT ha_user_id FROM feedback").fetchall(), [(USER,)])

        app = server.create_app(None, data=self.db.parent, resolve=self.users.resolve,
                                feed_provider=self.users.feed, summary_cards=self.users.cards,
                                account_ids=tuple(self.users.grants))
        phone = TestClient(TestServer(app, host="127.0.0.1"))
        self.addAsyncCleanup(phone.close)
        await phone.start_server()
        for uid in ("student", "peer"):
            async with phone.get("/v1/feedback", headers={"Authorization": "Bearer " + self.tokens[uid]}) as response:
                self.assertEqual(response.status, 200)
                data = await response.json()
                self.assertNotIn(USER, json.dumps(data))
                self.assertEqual(data["account"], uid)
                if uid == "student":
                    self.assertEqual(data["feedback"], [])
                else:
                    row, = data["feedback"]
                    self.assertEqual(row, dict(item, receivedAt=row["receivedAt"], account="peer"))
        # Reusing a local request ID on a different account must not overwrite the original.
        await self.post(route, dict(LINKED, feedback=dict(item, text="Other account")))
        self.assertEqual(len(self.transaction("feedback_list", (self.users.cards("student"), 50))), 1)
        self.assertEqual(self.transaction("feedback_list", (self.users.cards("peer"), 50), "peer")[0]["text"],
                         item["text"])

    async def test_feedback_ingress_form_and_grant_checks(self):
        route = "reader/feedback"
        item = self.suggestion()
        for bad in [None, dict(item, author="other"), dict(item, text="line\nbreak"),
                    dict(item, context=dict(item["context"], client="android")),
                    dict(item, context=dict(item["context"], source="github")),
                    dict(item, context=dict(item["context"], token="extra"))]:
            await self.post(route, dict(LINKED, feedback=bad), 400)
        await self.post(route, dict(LINKED, feedback=self.suggestion(self.hidden)), 403)
        await self.post(route, dict(LINKED, feedback=item, events=[]), 400)
        await self.post(route, dict(LINKED, feedback=item), 403,
                        headers={HEADER: USER, "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(self.transaction("feedback_list", (self.users.cards("student"), 50)), [])
        headers = {HEADER: USER, "Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"}
        raw = json.dumps(dict(LINKED, feedback=dict(item, text="ě" * 1000))).encode()
        for size, status in [(analytics_db.FEEDBACK_BYTES + 1, 413), (analytics_db.FEEDBACK_BYTES, 200)]:
            async with self.client.post("/api/" + route, headers=headers, data=raw.ljust(size)) as response:
                self.assertEqual(response.status, status)
        self.assertEqual(len(self.transaction("feedback_list", (self.users.cards("student"), 50))), 1)
        async with self.client.get("/api/" + route, headers={HEADER: USER}) as response:
            self.assertEqual(response.status, 405)
        async with self.client.post("/api/" + route, headers={HEADER: USER}, data=raw) as response:
            self.assertEqual(response.status, 415)
        self.users.grants["student"] = ["starter-world"]
        await self.post(route, dict(LINKED, feedback=item), 403)
        self.assertEqual(self.transaction("feedback_list", (self.users.cards("student"), 50)), [])
        with patch.object(self.users, "cards", side_effect=PermissionError("No accessible articles")):
            await self.post(route, dict(LINKED, feedback=item), 403)

    async def test_empty_reader_uses_the_same_grants_and_order_as_the_phone(self):
        result = await self.post("reader")
        self.assertEqual(result["account"], "student")
        self.assertEqual(result["articles"], json.loads(self.users.feed("student", self.db))["articles"])
        self.assertEqual(result["marks"], {self.a: EMPTY, self.b: EMPTY})
        self.assertEqual(result["last"], "")
        self.assertNotIn("private lesson", json.dumps(result))
        self.assertEqual((await self.post("summary"))["count"], 0)
        self.assertEqual(self.transaction("export", 0)["events"], [])

    async def test_batch_retry_restart_and_mobile_summary(self):
        a, b = self.a, self.b
        rows = [self.event(a, age=6 * DAY), self.event(a, "heart", "on", 5 * DAY),
                self.event(a, "vote", "np", 5 * DAY), self.event(a, "recall", "yes", 4 * DAY),
                self.event(a, "recall", "yes", 2 * DAY), self.event(b, age=DAY),
                self.event(b, "time", visible=4000, active=3200, held=300, depth=80),
                self.event(a, "detail"), self.event("", "menu", "library"), self.event("", "menu", "feed")]
        for _ in range(2):
            self.assertEqual(await self.post("events", events=rows), {"ok": True})
        self.assertEqual(len(self.transaction("export", 0)["events"]), len(rows))
        fresh = await self.listen()
        reader = await self.post("reader", client=fresh)
        self.assertEqual(reader["last"], b)
        self.assertEqual(reader["marks"][a], {"heart": True, "vote": "np", "seen": True,
                                                "level": 2, "due": self.now + DAY})
        self.assertEqual(reader["marks"][b], dict(EMPTY, seen=True))
        summary = await self.post("summary", client=fresh)
        self.assertEqual(summary, self.transaction("account_summary", self.users.cards("student")))
        self.assertEqual((summary["sessions"], summary["count"]), (1, len(rows)))
        self.assertEqual(summary["rows"][b]["active"], 3200)
        self.assertEqual(summary["rows"][a]["correct"], 2)
        self.assertIn(["menu", "feed", 1], summary["menus"])

    async def test_latest_state_uses_event_time_and_breaks_ties_by_sequence(self):
        a = self.a
        self.seed([self.event(a, "vote", "kp"), self.event(a, "vote", "undo"),
                   self.event(a, "heart", "on"), self.event(a, "heart", "off"),
                   self.event(a, "recall", "no"), self.event(self.b)])
        # Older phone events can arrive after newer browser events.
        self.seed([self.event(a, "vote", "np", DAY), self.event(a, "heart", "on", DAY),
                   self.event(a, "recall", "yes", DAY), self.event(a, age=DAY)])
        result = await self.post("reader")
        self.assertEqual(result["marks"][a], dict(EMPTY, seen=True, due=self.now + DAY))
        self.assertEqual(result["last"], self.b)

    async def test_revoked_cards_other_scopes_and_another_accounts_history_are_excluded(self):
        self.seed([self.event(self.a, age=DAY), self.event(self.hidden),
                   self.event(self.hidden, "vote", "kp"), self.event(self.hidden, "heart", "on"),
                   self.event("", "filter", "topic/History"),
                   self.event(self.b, scope="bundled"), self.event(self.b, "heart", "on", scope="e" * 64)])
        self.seed([self.event(self.b), self.event(self.a, "vote", "np")], "peer")
        reader = await self.post("reader")
        summary = await self.post("summary")
        self.assertEqual(reader["last"], self.a)
        self.assertEqual(reader["marks"], {self.a: dict(EMPTY, seen=True), self.b: EMPTY})
        self.assertEqual(summary["count"], 1)
        self.assertEqual(set(summary["rows"]), {self.a})
        self.assertEqual(summary["menus"], [])
        for text in [self.hidden, "History", "private lesson"]:
            self.assertNotIn(text, json.dumps([reader, summary]))
        self.assertEqual(len(self.transaction("export", 0)["events"]), 7)

    async def test_revocation_removes_marks_and_topics_without_deleting_history(self):
        auth = await self.session()
        rows = [self.event(self.hidden), self.event(self.hidden, "heart", "on"),
                self.event("", "filter", "topic/History")]
        await self.post("events", auth, events=rows)
        self.assertEqual((await self.post("reader", auth))["last"], self.hidden)
        self.assertEqual((await self.post("summary", auth))["count"], 3)
        self.users.grants["peer"] = ["starter-rf"]
        result = await self.post("reader", auth)
        self.assertEqual(result["last"], "")
        self.assertNotIn(self.hidden, json.dumps(result))
        self.assertEqual((await self.post("summary", auth))["count"], 0)
        for row in [self.event(self.hidden), self.event("", "filter", "topic/History")]:
            await self.post("events", auth, 403, events=[row])
        self.assertEqual(len(self.transaction("export", 0, "peer")["events"]), 3)

    async def test_event_envelope_limit_includes_auth_and_does_not_expand_other_routes(self):
        for route, limit in [("events", 256 * 1024), ("reader", 2048), ("summary", 2048)]:
            data = dict(LINKED, events=[]) if route == "events" else LINKED
            body = json.dumps(data).encode()
            headers = {HEADER: USER, "Content-Type": "application/json"}
            accepted = limit if route == "events" else limit - 1
            for size, status in [(accepted, 200), (limit + 1, 413)]:
                async with self.client.post("/api/" + route, headers=headers,
                                            data=body.ljust(size)) as response:
                    self.assertEqual(response.status, status, (route, size))
        self.assertEqual(self.transaction("export", 0)["events"], [])

    async def test_invalid_or_ungranted_batch_is_rejected_atomically(self):
        for bad, status in [
                (self.event(self.hidden), 403), (self.event(self.hidden, "menu", "home"), 403),
                (self.event(""), 400), (self.event(self.b, scope="bundled"), 400),
                (self.event(self.a, scope="d" * 64), 400), (self.event(self.b, uid="bad"), 400),
                (self.event(self.a, session="bad"), 400), (self.event(self.b, depth=101), 400),
                (self.event(self.a, "heart", "yes"), 400), (self.event(self.a, "vote", "up"), 400),
                (self.event(self.a, "recall", "skip"), 400)]:
            await self.post("events", status=status, events=[self.event(self.a), bad])
        await self.post("events", status=400, events=[self.event(self.a) for _ in range(101)])
        self.assertEqual(self.transaction("export", 0)["events"], [])
        valid = [self.event(self.a) for _ in range(100)]
        self.assertEqual(await self.post("events", events=valid), {"ok": True})
        self.assertEqual((await self.post("summary"))["count"], 100)

    async def test_every_route_checks_identity_mode_and_expected_account(self):
        for route in ROUTES:
            for headers in [[], [(HEADER, "z" * 32)], [(HEADER, USER), (HEADER, PEER)]]:
                await self.post(route, status=401, headers=headers)
            await self.post(route, status=401, user=PEER)
            await self.post(route, dict(LINKED, account="blocked"), 403, user=BLOCKED)
            await self.post(route, {"mode": "linked"}, 400)
            await self.post(route, dict(LINKED, mode="demo"), 400)
            await self.post(route, dict(LINKED, mode="token", token=self.tokens["student"]), 400)
            with patch.object(panel, "SUPERVISOR_IP", "172.30.32.2"):
                await self.post(route, status=403, headers={HEADER: USER, "X-Forwarded-For": "172.30.32.2"})

    async def test_session_is_bound_to_ha_identity_and_account_until_logout(self):
        auth = await self.session()
        payload = [self.event(self.hidden), self.event(self.hidden, "heart", "on")]
        for route in ROUTES:
            await self.post(route, auth, 401, user=PEER, events=payload)
            await self.post(route, dict(auth, account="student"), 401, events=payload)
        self.assertEqual(self.transaction("export", 0, "peer")["events"], [])
        await self.post("events", auth, events=payload)
        await self.post("logout", {"session": auth["session"]}, user=PEER)
        result = await self.post("reader", auth)
        self.assertEqual(result["account"], "peer")
        self.assertTrue(result["marks"][self.hidden]["heart"])
        self.assertEqual((await self.post("summary", auth))["count"], 2)
        self.assertEqual((await self.post("summary"))["count"], 0)
        await self.post("logout", {"session": auth["session"]})
        for route in ROUTES:
            await self.post(route, auth, 401, events=[self.event(self.hidden)])
        self.assertEqual(len(self.transaction("export", 0, "peer")["events"]), 2)
        self.assertNotIn(auth["session"].encode(), self.db.read_bytes())

    async def test_expired_session_cannot_read_or_append(self):
        with patch.object(panel, "time", wraps=time) as clock:
            clock.monotonic.return_value = 10_000
            auth = await self.session()
            clock.monotonic.return_value += panel.SESSION_SECONDS + 1
            for route in ROUTES:
                await self.post(route, auth, 401, events=[self.event(self.a)])
        self.assertEqual(self.transaction("export", 0, "peer")["events"], [])


if __name__ == "__main__":
    unittest.main()
