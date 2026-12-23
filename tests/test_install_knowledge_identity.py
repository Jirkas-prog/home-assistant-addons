"""Offline account, migration and SCRAM tests using only synthetic credentials."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "install_knowledge"))

from accounts import Accounts
import analytics_db
import identity
import login


def b64(value):
    return base64.b64encode(value).decode("ascii")


def enrollment():
    # Generate the verifier as a client would. Only this fixture handles a password.
    salt = secrets.token_bytes(16)
    password = ("  Čtení " + secrets.token_urlsafe(16) + " ").encode()
    salted = hashlib.pbkdf2_hmac("sha256", password, salt, 600000)
    client = hmac.digest(salted, b"Client Key", "sha256")
    server = hmac.digest(salted, b"Server Key", "sha256")
    verifier = {"salt": b64(salt), "storedKey": b64(hashlib.sha256(client).digest()),
                "serverKey": b64(server), "iterations": 600000}
    return verifier, client, server


class AccountsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first, cls.second = enrollment(), enrollment()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "accounts.sqlite3"
        self.analytics = self.root / "analytics.sqlite3"
        analytics_db.transaction(self.analytics, "init")
        self.starter = self.root / "starter.json"
        cards = [{"id": t, "topic": t, "title": t, "summary": t, "body": t,
                  "question": t + "?", "answer": t, "sources": [{"title": t, "url": "https://example.org/"}]}
                 for t in ("RF", "Ocean")]
        self.starter.write_text(json.dumps({"version": 1, "articles": cards}), encoding="utf-8")
        self.binding = secrets.token_bytes(32)
        self.peer = "127.0.0.1"

    def directory(self, options=None):
        return Accounts(options or {}, self.root, self.starter, json.loads, db_path=self.path)

    def enroll(self, name="Žofie"):
        directory = self.directory()
        uid = directory.add_user(name, ["starter"], self.first[0])
        return directory, uid, login.Login(directory, self.binding)

    def start(self, service, name, peer=None):
        username = name.replace("=", "=3D").replace(",", "=2C")
        bare = "n=" + username + ",r=" + b64(secrets.token_bytes(24))
        message = {"clientFirst": "p=tls-server-end-point,," + bare}
        reply = service.start(message, peer or self.peer)
        self.assertEqual(set(reply), {"challenge", "serverFirst"})
        self.assertRegex(reply["challenge"], r"^[A-Za-z0-9_-]{32,128}$")
        nonce, salt, rounds = reply["serverFirst"].split(",")
        self.assertTrue(nonce.startswith(bare.split(",")[-1]))
        self.assertGreater(len(nonce), len(bare.split(",")[-1]))
        self.assertEqual(len(base64.b64decode(salt[2:], validate=True)), 16)
        self.assertEqual(rounds, "i=600000")
        return reply, bare

    def exchange(self, service, name="Žofie", keys=None, binding=None):
        reply, bare = self.start(service, name)
        _, client, server = keys or self.first
        channel = b64(b"p=tls-server-end-point,," + (binding or self.binding))
        final = "c=" + channel + "," + reply["serverFirst"].split(",")[0]
        auth = ",".join((bare, reply["serverFirst"], final)).encode()
        signature = hmac.digest(hashlib.sha256(client).digest(), auth, "sha256")
        proof = bytes(x ^ y for x, y in zip(signature, client))
        return ({"challenge": reply["challenge"], "clientFinal": final + ",p=" + b64(proof)},
                "v=" + b64(hmac.digest(server, auth, "sha256")))

    def sign_in(self, service, *args, **kwargs):
        data, signature = self.exchange(service, *args, **kwargs)
        result = service.finish(data, self.peer)
        self.assertEqual(set(result), {"account", "token", "name", "expires", "serverFinal"})
        self.assertEqual(result["serverFinal"], signature)
        self.assertRegex(result["token"], r"^[A-Za-z0-9_-]{43}$")
        return result

    def test_empty_first_run_stays_empty_even_if_options_are_added_later(self):
        self.assertEqual(self.directory().list_users(), [])
        users = self.directory({"token": secrets.token_urlsafe(32)})
        self.assertEqual(users.grants, {})
        self.assertTrue(users.add_user("Nový účet", ["starter"], self.first[0]))

    def test_single_owner_requires_password_and_cannot_reappear(self):
        old = secrets.token_urlsafe(32)
        options = {"token": old}
        users = self.directory(options)
        self.assertEqual(users.list_users(), [{"id": "owner", "name": "owner", "folders": ["root"],
                                              "hasPassword": False}])
        self.assertIsNone(users.resolve(old))
        self.assertNotIn(old.encode(), self.path.read_bytes())
        service = login.Login(users, self.binding)
        request, _ = self.exchange(service, "owner")
        with self.assertRaises(PermissionError):
            service.finish(request, self.peer)
        users.remove_user("owner")
        self.assertEqual(self.directory(options).list_users(), [])
        new_id = users.add_user("owner", ["starter"], self.first[0])
        self.assertNotEqual(new_id, "owner")
        self.assertIsNone(self.directory(options).resolve(old))

    def test_import_never_guesses_history_or_unions_duplicate_permissions(self):
        old = secrets.token_urlsafe(32)
        data = {"accounts": [
            {"id": "Alice", "folders": "extra", "ha_user_id": "a" * 32},
            {"id": "alice", "folders": "rf", "ha_user_id": "b" * 32, "token": old},
            {"id": "Jiří Černý", "folders": "svet", "ha_user_id": "c" * 32},
            {"id": "invalid", "folders": "rf,../svet"},
            {"id": "same", "folders": "svet", "ha_user_id": "d" * 32},
            {"id": "same", "folders": "rf", "ha_user_id": "e" * 32},
            {"id": "other", "folders": "rf", "ha_user_id": "c" * 32},
            {"id": "disabled", "folders": "none"},
            {"id": "malformed", "folders": ["rf"], "ha_user_id": {}},
            {"id": " user ", "folders": "rf"},
            {"id": []}, {}, 7, None]}
        users = self.directory(data)
        names = {row["name"]: row for row in users.list_users()}
        self.assertEqual(users.linked, {"b" * 32: "alice"})
        self.assertEqual(users.grants["alice"], ["rf"])
        for name in ("invalid", "same", "disabled", "malformed"):
            self.assertEqual(users.grants[name], [])
        self.assertNotEqual(names["user"]["id"], "user")
        uid = names["Jiří Černý"]["id"]
        self.assertRegex(uid, r"^[a-z0-9_-]{1,48}$")
        self.assertEqual(users.grants[uid], ["svet"])
        self.assertFalse(any(row["hasPassword"] for row in names.values()))
        self.assertIsNone(users.resolve(old))
        self.assertNotIn(old.encode(), self.path.read_bytes())
        self.assertEqual(self.directory().list_users(), users.list_users())

    def test_migration_rename_restrict_and_remove_preserve_account_boundaries(self):
        entry = {"id": "reader", "folders": "starter-rf", "ha_user_id": "a" * 32}
        users = self.directory({"accounts": [entry]})
        client = analytics_db.account_digest("reader")
        card = users.cards("reader")[0]["id"]
        event = {"uid": "a", "ts": int(time.time() * 1000), "scope": "account", "session": "s",
                 "article": card, "kind": "visit", "tag": "", "active": 0, "visible": 0,
                 "held": 0, "depth": 0, "position": 0}
        analytics_db.transaction(self.analytics, "append", client, [event])
        users.update_user("reader", "Naše čtení", ["starter-rf"], self.first[0])
        self.assertEqual(users.revision("reader"), 2)
        session = self.sign_in(login.Login(users, self.binding), "NAŠE ČTENÍ")
        self.assertEqual(session["account"], "reader")
        reboot = self.directory()
        reboot.update_user("reader", "Čtenář", ["starter-world"])
        self.assertEqual(users.revision("reader"), 3)
        self.assertEqual(users.resolve(session["token"]), "reader")
        self.assertEqual(users.linked["a" * 32], "reader")
        self.assertEqual(len(analytics_db.history(self.analytics, "reader")), 1)
        feed = json.loads(users.feed("reader", self.analytics))
        self.assertEqual([c["topic"] for c in feed["articles"]], ["Ocean"])
        reboot.remove_user("reader")
        self.assertIsNone(users.revision("reader"))
        self.assertIsNone(users.resolve(session["token"]))
        self.assertEqual(users.linked, {})
        with self.assertRaises(PermissionError):
            users.cards("reader")
        new_uid = users.add_user("Čtenář", ["starter-rf"], self.first[0])
        self.assertNotEqual(new_uid, "reader")
        self.assertEqual(analytics_db.history(self.analytics, new_uid), [])

    def test_validation_is_atomic_and_never_lists_verifiers(self):
        users, uid, service = self.enroll("  Ａna  ")
        self.assertEqual(users.list_users(), [{"id": uid, "name": "Ana", "folders": ["starter"],
                                              "hasPassword": True}])
        with self.assertRaises(FileExistsError):
            users.add_user("aNA", [], self.first[0])
        other = users.add_user("Druhý", [], self.second[0])
        with self.assertRaises(FileExistsError):
            users.update_user(other, "Ana", ["starter"], self.second[0])
        for bad in ("", "  ", 42, "a" * 65, "a\nb", "s\u202eo"):
            with self.assertRaises(ValueError):
                users.update_user(uid, bad, [])
        for bad in ("rf", [None], ["rf", "rf"], ["none"], ["../rf"]):
            with self.assertRaises(ValueError):
                users.update_user(uid, "Ana", bad)
        for diff in ({"iterations": 5}, {"iterations": 600000.0}, {"storedKey": "bad"},
                     {"serverKey": b64(b"x" * 31)}, {"salt": "?" * 24}, {"password": "discard"}):
            with self.assertRaises(ValueError):
                users.update_user(uid, "Ana", [], dict(self.first[0], **diff))
        with self.assertRaises(KeyError):
            users.remove_user("missing")
        for bad in (None, {}, "UPPER", " ../ "):
            with self.assertRaises(ValueError):
                users.remove_user(bad)
            with self.assertRaises(ValueError):
                users.update_user(bad, "Ana", [])
            with self.assertRaises(ValueError):
                users.read(bad)
        self.assertEqual(users.revision(uid), 1)
        self.assertEqual(self.sign_in(service, "Ana")["account"], uid)

    def test_scram_signature_unicode_escaping_persistence_and_independent_sign_out(self):
        users, uid, service = self.enroll("Čtenář, =2C =")
        one = self.sign_in(service, "C\u030ctenář, =2C =")
        two = self.sign_in(service, "čtenář, =2C =")
        self.assertEqual(one["account"], uid)
        self.assertNotEqual(one["token"], two["token"])
        self.assertNotIn(one["token"].encode(), self.path.read_bytes())
        self.assertEqual(self.directory().resolve(one["token"]), uid)
        self.directory().revoke(one["token"])
        self.assertIsNone(users.resolve(one["token"]))
        self.assertEqual(users.resolve(two["token"]), uid)
        with patch.object(identity.time, "time", return_value=two["expires"]):
            self.assertIsNone(users.resolve(two["token"]))

    def test_explicit_starter_child_survives_parent_toggle_and_restart(self):
        users, uid, _ = self.enroll()
        users.update_user(uid, "Žofie", ["starter-rf", "starter"])
        reboot = self.directory()
        self.assertEqual(reboot.grants[uid], ["starter-rf", "starter"])
        self.assertCountEqual([c["topic"] for c in reboot.cards(uid)], ["RF", "Ocean"])
        reboot.update_user(uid, "Žofie", ["starter-rf"])
        self.assertEqual([c["topic"] for c in users.cards(uid)], ["RF"])

    def test_reset_and_disable_invalidate_pending_proofs_and_existing_sessions(self):
        users, uid, service = self.enroll()
        token = self.sign_in(service)["token"]
        old, _ = self.exchange(service)
        users.update_user(uid, "Žofie", ["starter"], self.second[0])
        self.assertIsNone(users.resolve(token))
        with self.assertRaises(PermissionError):
            service.finish(old, self.peer)
        with self.assertRaises(PermissionError):
            self.sign_in(service)
        new = self.sign_in(service, keys=self.second)
        users.update_user(uid, "Žofie", [])
        self.assertIsNone(users.resolve(new["token"]))
        with self.assertRaises(PermissionError):
            self.sign_in(service, keys=self.second)
        users.update_user(uid, "Žofie", ["starter"])
        self.assertIsNone(users.resolve(new["token"]))

    def test_challenges_are_bound_to_peer_channel_and_expiry_and_are_one_use(self):
        _, _, service = self.enroll()
        for binding, peer in [(secrets.token_bytes(32), self.peer), (self.binding, "127.0.0.2")]:
            request, _ = self.exchange(service, binding=binding)
            with self.assertRaises(PermissionError):
                service.finish(request, peer)
            with self.assertRaises(PermissionError):
                service.finish(request, self.peer)
        request, _ = self.exchange(service)
        with patch.object(login.time, "monotonic", return_value=time.monotonic() + 200):
            with self.assertRaises(PermissionError):
                service.finish(request, self.peer)

    def test_only_one_parallel_finish_commits(self):
        users, uid, service = self.enroll()
        request, _ = self.exchange(service)

        def finish(_):
            try:
                return users.resolve(service.finish(request, self.peer)["token"])
            except PermissionError:
                return None

        with ThreadPoolExecutor(4) as pool:
            self.assertCountEqual(pool.map(finish, range(4)), [uid, None, None, None])

    def test_unknown_names_get_stable_distinct_salts_and_the_same_rate_limit(self):
        users, _, service = self.enroll()
        missing, _ = self.start(service, "Nobody")
        same, _ = self.start(login.Login(self.directory(), self.binding), "NOBODY")
        other, _ = self.start(service, "Other")
        salt = lambda item: item["serverFirst"].split(",")[1]
        self.assertEqual(salt(missing), salt(same))
        self.assertNotEqual(salt(missing), salt(other))
        with self.assertRaises(PermissionError):
            self.sign_in(service, "Nobody")
        for name in ("Nobody", "Žofie"):
            limiter = login.Login(users, self.binding)
            for i in range(login.MAX_PER_NAME):
                self.start(limiter, name, "peer-" + str(i))
            with self.assertRaises(BlockingIOError):
                self.start(limiter, name.upper(), "other-peer")

    def test_malformed_client_messages_and_bounded_state(self):
        users, uid, service = self.enroll()
        for bad in ("n,,n=a,r=invalid", login.GS2 + "n=a=XX,r=" + "a" * 16, login.GS2 + "n=a,r=123"):
            with self.assertRaises(ValueError):
                service.start({"clientFirst": bad}, self.peer)
        with patch.object(login, "MAX_PENDING", 2):
            self.start(service, "a")
            self.start(service, "b")
            with self.assertRaises(BlockingIOError):
                self.start(service, "c")
        with patch.object(identity, "MAX_SESSIONS", 2):
            first, second, third = [self.sign_in(service) for _ in range(3)]
        self.assertIsNone(users.resolve(first["token"]))
        self.assertEqual(users.resolve(second["token"]), uid)
        self.assertEqual(users.resolve(third["token"]), uid)
        self.assertLessEqual(third["expires"], int(time.time()) + 30 * 86400)


if __name__ == "__main__":
    unittest.main()
