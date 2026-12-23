"""Ingress integration tests. Only isolated loopback applications and temporary data."""
from copy import deepcopy
import json
from pathlib import Path
import secrets
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "install_knowledge"))
from accounts import Accounts
import analytics_db
import panel
import server


USER = "a" * 32
OTHER_USER = "c" * 32
PIN = "b" * 64
USER_HEADER = "X-Remote-User-Id"
DAY = 86_400_000


def event(article, kind, tag="", *, days=1, scope="account"):
    return {"uid": str(uuid.uuid4()), "session": str(uuid.uuid4()), "article": article,
            "scope": scope, "ts": time.time_ns() // 1_000_000 - days * DAY,
            "kind": kind, "tag": tag, "visible": 0, "active": 0, "held": 0,
            "depth": 0, "position": 1}


class PanelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "analytics.sqlite3"
        analytics_db.transaction(self.db, "init")
        self.config = {"accounts": [
            {"id": "student", "token": secrets.token_hex(32), "folders": "starter",
             "ha_user_id": USER},
            {"id": "colleague", "token": secrets.token_hex(32), "folders": "starter-rf"},
            {"id": "blocked", "token": secrets.token_hex(32), "folders": "none"},
        ]}
        self.tokens = {record["id"]: record["token"] for record in self.config["accounts"]}
        self.users = self.accounts(self.config)
        self.cards = self.users.cards("student")
        self.assertEqual(panel.SUPERVISOR_IP, "172.30.32.2")
        self.enterContext(patch.object(panel, "SUPERVISOR_IP", "127.0.0.1"))
        self.client = await self.listen(panel.create_panel(self.users, self.db, PIN))

    def accounts(self, config):
        return Accounts(config, self.root, server.DEFAULT_FEED, server.validate)

    async def listen(self, app):
        client = TestClient(TestServer(app, host="127.0.0.1"))
        self.addAsyncCleanup(client.close)
        await client.start_server()
        return client

    def append(self, account, rows):
        batch = analytics_db.check_batch({"events": rows})
        analytics_db.transaction(self.db, "append", analytics_db.account_digest(account), batch)

    async def request(self, method, path, status=200, *, user=USER, client=None, **options):
        headers = options.pop("headers", {})
        if user is not None:
            headers = {USER_HEADER: user, **headers}
        async with (client or self.client).request(method, path, headers=headers,
                                                   allow_redirects=False, **options) as response:
            raw = await response.read()
            self.assertIn(response.status, status if isinstance(status, tuple) else (status,))
            self.assertNotIn("Set-Cookie", response.headers)
            self.assertNotIn("Location", response.headers)
            for token in self.tokens.values():
                self.assertFalse(token.encode() in raw)
            self.assertNotIn(str(self.root).encode(), raw)
            if response.status != 200:
                return
            self.assertIn("no-store", response.headers["Cache-Control"])
            if path.startswith("/api/"):
                return await response.json()
            return response.content_type, raw, response.headers

    async def overview(self, mode, status=200, *, user=USER, client=None, **payload):
        return await self.request("POST", "/api/overview", status, user=user, client=client,
                                  json={"mode": mode, **payload})

    async def test_real_peer_is_required_for_every_ingress_route(self):
        with patch.object(panel, "SUPERVISOR_IP", "172.30.32.2"):
            client = await self.listen(panel.create_panel(self.users, self.db, PIN))
            headers = {"X-Forwarded-For": "172.30.32.2", "Forwarded": "for=172.30.32.2",
                       "X-Real-IP": "172.30.32.2"}
            for path in ["/", "/panel.js", "/panel.css", "/api/status"]:
                await self.request("GET", path, 403, client=client, headers=headers)
            for path in ["/api/overview", "/api/logout"]:
                await self.request("POST", path, 403, client=client, headers=headers,
                                   json={"mode": "linked"})

    async def test_static_assets_and_minimal_status(self):
        for path, types in [("/", ("text/html",)), ("/panel.js", ("application/javascript", "text/javascript")),
                            ("/panel.css", ("text/css",))]:
            media, raw, headers = await self.request("GET", path)
            self.assertIn(media, types)
            self.assertTrue(raw)
            self.assertNotIn(USER.encode(), raw)
            if path == "/":
                self.assertIn(b"panel.js", raw)
                self.assertIn(b"panel.css", raw)
                self.assertNotRegex(raw, rb"""(?:href|src)=["']/""")
                self.assertIn("frame-ancestors 'self'", headers["Content-Security-Policy"])
                self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        for user, linked in [(None, False), (OTHER_USER, False), (USER, True)]:
            result = await self.request("GET", "/api/status", user=user)
            self.assertEqual(result, {"version": "1.11.0", "haUserId": user or "",
                                      "linked": linked, "pin": PIN})

    async def test_ingress_and_mobile_routes_are_separate(self):
        auth = {"Authorization": "Bearer " + self.tokens["student"]}
        self.append("student", [event(self.cards[0]["id"], "visit")])
        for method, path in [("GET", "/v1/feed"), ("GET", "/v1/search?q=test"),
                             ("GET", "/v1/summary?scope=account"), ("GET", "/v1/events?after=0"),
                             ("POST", "/v1/events"), ("DELETE", "/v1/events")]:
            body = {"json": {"events": []}} if method == "POST" else {}
            await self.request(method, path, (400, 404, 405), headers=auth, **body)
        self.assertEqual(len(analytics_db.history(self.db, "student")), 1)
        mobile = await self.listen(server.create_app(None, data=self.root, resolve=self.users.resolve,
                                                     feed_provider=self.users.feed))
        for path in ["/", "/panel.js", "/panel.css", "/api/status", "/api/overview", "/api/logout"]:
            await self.request("GET", path, 404, headers=auth, client=mobile)
        await self.request("POST", "/api/overview", 404, headers=auth, client=mobile,
                           json={"mode": "linked"})

    async def test_demo_never_uses_private_collections_or_history(self):
        self.append("student", [event(self.cards[0]["id"], "visit")])
        config = deepcopy(self.config)
        config["accounts"][0]["folders"] = "missing-private-folder"
        client = await self.listen(panel.create_panel(self.accounts(config), self.db, PIN))
        for user in [USER, None]:
            result = await self.overview("demo", user=user, client=client)
            self.assertEqual(result["mode"], "demo")
            self.assertEqual(result["library"]["cards"], len(self.cards))
            self.assertFalse(result.get("session"))
            self.assertFalse(any(result["progress"].values()))
            self.assertEqual(result["model"]["samples"], 0)
            for private in ["student", "colleague", "missing-private-folder", USER]:
                self.assertNotIn(private, json.dumps(result))

    async def test_linked_reader_and_personal_progress_match_the_authorized_mobile_feed(self):
        a, b = [card["id"] for card in self.cards[:2]]
        self.append("student", [
            event(a, "visit"), event(a, "visit"), event(a, "vote", "np"),
            event(a, "heart", "on"), event(a, "recall", "yes", days=4), event(a, "recall", "no"),
            event(b, "vote", "kn"), event(b, "vote", "undo"),
            event(b, "heart", "on"), event(b, "heart", "off"),
            event(b, "visit", scope="bundled"), event(b, "vote", "kp", scope="e" * 64),
            event("revoked.lesson", "visit"), event("revoked.lesson", "recall", "yes")])
        self.append("colleague", [event(b, "visit"), event(b, "heart", "on")])
        result = await self.overview("linked")
        self.assertEqual((result["account"], result["mode"]), ("student", "linked"))
        self.assertEqual(result["haUserId"], USER)
        self.assertFalse(result.get("session"))
        self.assertEqual(result["progress"], {"opened": 1, "rated": 1, "hearts": 1,
                                             "correct": 1, "attempts": 2})
        self.assertEqual(result["model"]["samples"], 1)
        self.assertEqual([f["name"] for f in result["folders"]], ["starter"])
        self.assertNotIn("revoked", json.dumps(result))
        expected = json.loads(self.users.feed("student", self.db))["articles"]
        self.assertTrue(result["preview"])
        for card, preview in zip(expected, result["preview"]):
            self.assertEqual(preview, {"title": card["title"], "topic": card["topic"],
                                       "folder": card["folder"], **card["recommendation"]})
        for item in result["topTags"] + result["tips"]:
            self.assertTrue(item["term"])
            self.assertGreater(item["cards"], 0)

    async def test_unlinked_user_can_only_see_the_account_identified_by_the_token(self):
        await self.overview("linked", 401, user=OTHER_USER)
        await self.overview("token", 401, token=secrets.token_hex(32))
        await self.overview("token", 403, token=self.tokens["blocked"])
        result = await self.overview("token", user=OTHER_USER, token=self.tokens["colleague"])
        self.assertEqual((result["account"], result["mode"]), ("colleague", "token"))
        self.assertEqual(result["library"]["cards"], len(self.users.cards("colleague")))
        self.assertTrue(result["preview"])
        self.assertTrue(all(c["topic"] == "RF" for c in result["preview"]))
        self.assertNotIn("student", json.dumps(result))

    async def test_every_personal_mode_requires_one_valid_supervisor_identity(self):
        token = self.tokens["student"]
        session = (await self.overview("token", token=token))["session"]
        for headers in [[], [(USER_HEADER, "z" * 32)], [(USER_HEADER, USER[:-1])],
                        [(USER_HEADER, USER), (USER_HEADER, OTHER_USER)]]:
            status = await self.request("GET", "/api/status", user=None, headers=headers)
            self.assertEqual(status["haUserId"], "")
            self.assertFalse(status["linked"])
            for body in [{"mode": "linked"}, {"mode": "token", "token": token},
                         {"mode": "session", "session": session}]:
                await self.request("POST", "/api/overview", 401, user=None,
                                   headers=headers, json=body)
        self.assertEqual((await self.overview("session", session=session))["account"], "student")

    @unittest.skipUnless(sys.platform == "linux", "HA uses descriptor-relative folder access")
    async def test_private_grants_control_coverage_history_and_recommendations_together(self):
        # Identical local IDs in two folders must remain distinct after a grant changes.
        config = deepcopy(self.config)
        config["accounts"][0]["folders"] = "course,notes"
        for name, concept, needs in [("course", "Application", ["Foundation"]),
                                     ("notes", "Foundation", [])]:
            folder = self.root / name
            folder.mkdir()
            card = dict(self.cards[0], id="same", title=name + " lesson", tags=[name + " tag"],
                        body="Do not expose full article bodies", learning={
                            "level": 1, "skill": "interpret", "concepts": [concept],
                            "prerequisites": needs, "aliases": []})
            (folder / "feed.json").write_text(json.dumps({"version": 1, "articles": [card]}),
                                              encoding="utf-8")
        users = self.accounts(config)
        a, b = users.cards("student")
        self.append("student", [event(a["id"], "visit"), event(b["id"], "visit"),
                                 event(b["id"], "heart", "on"), event(b["id"], "recall", "yes")])
        first = await self.listen(panel.create_panel(users, self.db, PIN))
        before = await self.overview("linked", client=first)
        self.assertEqual(before["library"]["covered"], 1)
        self.assertEqual(before["progress"]["opened"], 2)
        self.assertNotIn(a["body"], json.dumps(before))
        config["accounts"][0]["folders"] = "course"
        second = await self.listen(panel.create_panel(self.accounts(config), self.db, PIN))
        after = await self.overview("linked", client=second)
        self.assertEqual(after["library"]["cards"], 1)
        self.assertEqual(after["library"]["unresolved"], 1)
        self.assertEqual(after["tips"], [{"term": "Foundation", "cards": 1}])
        self.assertEqual(after["progress"], {"opened": 1, "rated": 0, "hearts": 0,
                                            "correct": 0, "attempts": 0})
        self.assertNotIn("notes", json.dumps(after))
        self.assertEqual(len(analytics_db.history(self.db, "student")), 4)

    async def test_session_is_bound_to_user_and_app_instance_and_can_be_revoked(self):
        result = await self.overview("token", token=self.tokens["colleague"])
        session = result["session"]
        self.assertTrue(session)
        self.assertEqual(result["ttl"], 900)
        self.assertNotIn(session.encode(), self.db.read_bytes())
        await self.overview("session", 401, user=OTHER_USER, session=session)
        await self.overview("session", 401, user=None, session=session)
        await self.request("POST", "/api/logout", user=OTHER_USER, json={"session": session})
        fresh = await self.listen(panel.create_panel(self.users, self.db, PIN))
        await self.overview("session", 401, client=fresh, session=session)
        restored = await self.overview("session", session=session)
        self.assertEqual(restored["account"], "colleague")
        self.assertEqual(result["haUserId"], USER)
        self.assertEqual(restored["haUserId"], USER)
        await self.request("POST", "/api/logout", json={"session": session})
        await self.overview("session", 401, session=session)

    async def test_session_expires_without_waiting_or_changing_the_event_loop_clock(self):
        with patch.object(panel, "time", wraps=time) as clock:
            clock.monotonic.return_value = 10_000
            result = await self.overview("token", token=self.tokens["student"])
            clock.monotonic.return_value += 901
            await self.overview("session", 401, session=result["session"])

    async def test_invalid_requests_and_unavailable_source_fail_closed(self):
        for body in [[], {}, {"mode": "unknown"}, {"mode": "demo", "account": "student"},
                     {"mode": "linked", "token": "unexpected"}]:
            await self.request("POST", "/api/overview", 400, json=body)
        await self.request("POST", "/api/overview", 400, data=b"{",
                           headers={"Content-Type": "application/json"})
        await self.request("POST", "/api/overview", 415, data="unexpected")
        await self.request("POST", "/api/overview", 413, json={"mode": "token", "token": "x" * 2500})
        await self.request("GET", "/api/overview", (404, 405))
        await self.request("GET", "/api/status?token=invalid", (400, 404))
        await self.request("POST", "/api/overview?session=invalid", (400, 404), json={"mode": "demo"})
        config = deepcopy(self.config)
        config["accounts"][0]["folders"] = "missing"
        client = await self.listen(panel.create_panel(self.accounts(config), self.db, PIN))
        await self.overview("linked", 503, client=client)

    def test_existing_unlinked_accounts_and_unique_ha_bindings(self):
        config = deepcopy(self.config)
        del config["accounts"][0]["ha_user_id"]
        users = self.accounts(config)
        self.assertEqual(users.resolve(self.tokens["student"]), "student")
        for bad in [USER, "wrong", "z" * 32]:
            config = deepcopy(self.config)
            config["accounts"][1]["ha_user_id"] = bad
            with self.assertRaises(ValueError):
                self.accounts(config)


if __name__ == "__main__":
    unittest.main()
