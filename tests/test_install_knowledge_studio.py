"""End-to-end Ingress boundaries with a real, temporary account directory."""
import base64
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
from nacl.public import Box, PrivateKey, PublicKey

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "install_knowledge"))
from accounts import Accounts
import analytics_db
import panel
import server

HEADERS = {"X-Remote-User-Id": "a" * 32, "X-Remote-User-Groups": "system-users,system-admin"}


def b64(data):
    return base64.b64encode(data).decode("ascii")


class StudioTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "analytics.sqlite3"
        analytics_db.transaction(self.db, "init")
        self.directory = self.root / "accounts.sqlite3"
        old = {"accounts": [{"id": "owner", "folders": "starter-rf", "token": secrets.token_hex(32)}]}
        self.accounts = Accounts(old, self.root, server.DEFAULT_FEED, server.validate, db_path=self.directory)
        self.enterContext(patch.object(panel, "SUPERVISOR_IP", "127.0.0.1"))
        self.client = TestClient(TestServer(panel.create_panel(self.accounts, self.db, "b" * 64)))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def api(self, path, body=None, status=200, headers=HEADERS):
        res = await self.client.request("GET" if body is None else "POST", "/api/" + path,
                                        json=body, headers=headers)
        self.assertEqual(res.status, status, path)
        self.assertIn("no-store", res.headers["Cache-Control"])
        return await res.json()

    async def verifier(self):
        key = await self.api("studio/password-key")
        pair = PrivateKey.generate()
        box = Box(pair, PublicKey(base64.b64decode(key["publicKey"])))
        data = {"salt": b64(secrets.token_bytes(16)), "iterations": 600000,
                "storedKey": b64(secrets.token_bytes(32)), "serverKey": b64(secrets.token_bytes(32))}
        encrypted = box.encrypt(json.dumps({"challenge": key["challenge"], "verifier": data}).encode())
        return {"sealed": b64(encrypted.ciphertext), "nonce": b64(encrypted.nonce),
                "publicKey": b64(bytes(pair.public_key))}

    async def select(self, hidden=True):
        session = await self.api("studio/select", {"account": "owner", "invisible": hidden})
        return {"mode": "session", "session": session["session"], "account": "owner"}

    async def test_roles_and_confused_deputy(self):
        for headers in ({}, {"X-Remote-User-Id": "a" * 32},
                        {**HEADERS, "X-Remote-User-Groups": "system-users"},
                        {**HEADERS, "Sec-Fetch-Site": "cross-site"}):
            await self.api("studio", status=403, headers=headers)
            await self.api("studio/users", {"op": "remove", "id": "owner"}, 403, headers)
        await self.api("studio/select", {"account": "owner", "invisible": 0}, 400)
        for mode in ("token", "linked", "demo"):
            await self.api("overview", {"mode": mode}, 403)
        session = await self.select()
        await self.api("reader", session, 401, {**HEADERS, "X-Remote-User-Id": "c" * 32})
        await self.api("reader", {**session, "account": "other"}, 401)
        await self.api("logout", {"session": session["session"]})
        await self.api("reader", session, 401)

    async def test_accounts_live_and_restart(self):
        original = (await self.api("studio"))["users"][0]
        self.assertFalse(original["hasPassword"])
        form = {"op": "create", "name": "Jiří Černý", "folders": ["starter-world"]}
        await self.api("studio/users", {**form, "password": "unacceptable"}, 400)
        form["verifier"] = await self.verifier()
        data = await self.api("studio/users", form)
        self.assertEqual(len(data["users"]), 2)
        user = next(x for x in data["users"] if x["name"] == form["name"])
        self.assertEqual(set(user), {"id", "name", "folders", "hasPassword"})
        self.assertTrue(user["hasPassword"])
        await self.api("studio/users", form, 400)  # one-time envelope
        await self.api("studio/users", {**form, "name": form["name"].upper(),
                                       "verifier": await self.verifier()}, 409)
        session = await self.select()
        change = {"op": "update", "id": "owner", "name": "Majitel", "folders": ["starter"]}
        await self.api("studio/users", {**change, "folders": ["not-a-folder"]}, 400)
        await self.api("studio/users", {**change, "verifier": await self.verifier()})
        await self.api("reader", session, 401)
        await self.api("studio/users", {"op": "remove", "id": user["id"]})
        fresh = Accounts({}, self.root, server.DEFAULT_FEED, server.validate, db_path=self.directory)
        self.assertEqual(fresh.list_users(), [{"name": "Majitel", "id": "owner",
                                              "folders": ["starter"], "hasPassword": True}])

    async def test_hidden_reader_cannot_change_history(self):
        before = self.db.read_bytes()
        session = await self.select()
        cards = (await self.api("reader", session))["articles"]
        self.assertTrue(cards and all(c["topic"] == "RF" for c in cards))
        insight = await self.api("overview", {k: session[k] for k in ("session", "mode")})
        self.assertEqual((insight["invisible"], insight["feedback"]), (True, []))
        event = {"uid": str(uuid.uuid4()), "session": str(uuid.uuid4()), "article": cards[0]["id"],
                 "scope": "account", "ts": time.time_ns() // 1_000_000, "kind": "visit", "tag": "",
                 "visible": 1000, "active": 1000, "held": 0, "depth": 0, "position": 1}
        await self.api("events", {**session, "events": [event]}, 403)
        await self.api("reader/feedback", {**session, "feedback": {}}, 403)
        self.assertEqual((await self.api("summary", session))["count"], 0)
        self.assertEqual(self.db.read_bytes(), before)
        visible = await self.select(False)
        await self.api("events", {**visible, "events": [event]})
        self.assertEqual((await self.api("summary", session))["count"], 1)
        self.assertEqual((await self.api("reader", session))["last"], cards[0]["id"])


if __name__ == "__main__":
    unittest.main()
