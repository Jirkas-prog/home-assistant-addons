"""Black-box ranking and account tests. Run with python -B tests/test_install_knowledge_learning.py."""
from copy import deepcopy
import json
from pathlib import Path
import secrets
import sys
import tempfile
import time
import unittest
import uuid

from aiohttp import ClientSession, Fingerprint, web

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "install_knowledge"))
from accounts import Accounts
from ranking import rank, recommend
import server


def card(key, topic, folder="library", level=2):
    return {
        "id": key, "folder": folder, "topic": topic, "title": f"Case {key}",
        "summary": "A test scenario.", "body": "Compare the observations.",
        "question": "What changed?", "answer": "The input.",
        "sources": [{"title": "Example", "url": "https://example.org/article"}],
        "tags": [topic, f"{topic}-practice"],
        "learning": {"level": level, "skill": "interpret", "concepts": [topic],
                     "prerequisites": [], "aliases": [f"{topic} vocabulary"]},
    }


def document(cards):
    return json.dumps({"version": 1, "articles": cards}, ensure_ascii=False).encode()


def event(article, kind, tag="", scope="account"):
    return {"uid": str(uuid.uuid4()), "session": str(uuid.uuid4()),
            "ts": time.time_ns() // 1_000_000, "scope": scope, "article": article,
            "kind": kind, "tag": tag, "visible": 0, "active": 0, "held": 0,
            "depth": 0, "position": 0}


def ids(cards):
    return [entry["id"] for entry in cards]


class PersonalizationTests(unittest.TestCase):
    def setUp(self):
        # Both subjects have the same size, levels and distribution of skills.
        self.cards = [card(f"{topic}-{i}", topic) for i in range(8)
                      for topic in ("optics", "music")]

    def test_cold_start_interleaves_groups_without_changing_content(self):
        grouped = [card(f"{folder}-{i}", topic, folder)
                   for folder, topic in [("a", "optics"), ("b", "music"), ("c", "geology")]
                   for i in range(24)]
        original = deepcopy(grouped)
        first = rank(grouped, [])
        self.assertEqual(first, rank(deepcopy(original), []))
        self.assertEqual(grouped, original)
        self.assertEqual(sorted(first, key=lambda x: x["id"]), sorted(original, key=lambda x: x["id"]))
        self.assertGreater(len({item["folder"] for item in first[:6]}), 1)
        self.assertGreater(len({item["topic"] for item in first[:6]}), 1)

    def test_same_topic_different_folders_and_same_folder_different_topics(self):
        for dimension in ("folder", "topic"):
            cards = [card(f"item-{i}", "shared") for i in range(30)]
            for i, item in enumerate(cards):
                item[dimension] = "first" if i < 15 else "second"
            with self.subTest(dimension=dimension):
                self.assertEqual({c[dimension] for c in rank(cards, [])[:6]}, {"first", "second"})

    def test_preferences_transfer_to_unseen_cards_in_both_directions(self):
        # Compare mirrored histories, not fixed scores or absolute positions.
        def first_unseen(subject, kind, tag):
            training_ids = {f"{t}-{i}" for t in ("optics", "music") for i in range(2)}
            events = [event(key, "visit") for key in sorted(training_ids)]
            events += [event(f"{subject}-{i}", kind, tag) for i in range(2)]
            return next(c["topic"] for c in rank(self.cards, events) if c["id"] not in training_ids)

        for kind, tag in [("vote", "np"), ("vote", "kp"), ("heart", "on"), ("vote", "nn")]:
            for subject, opposite in [("optics", "music"), ("music", "optics")]:
                with self.subTest(kind=kind, tag=tag, subject=subject):
                    self.assertEqual(first_unseen(subject, kind, tag), opposite if tag == "nn" else subject)

    def test_undo_preserves_only_remaining_evidence(self):
        visits = [event("optics-0", "visit"), event("music-0", "visit")]
        for kind, value, undo in [("vote", "np", "undo"), ("vote", "kp", "undo"),
                                  ("vote", "kn", "undo"), ("vote", "nn", "undo"),
                                  ("heart", "on", "off")]:
            before = visits + [event("music-0", "vote", "kp")]
            with self.subTest(kind=kind, value=value):
                after = before + [event("optics-0", kind, value), event("optics-0", kind, undo)]
                self.assertEqual(ids(rank(self.cards, after)), ids(rank(self.cards, before)))
                changed = visits + [event("music-0", kind, value), event("music-0", kind, undo)]
                self.assertEqual(ids(rank(self.cards, changed)), ids(rank(self.cards, visits)))

    def test_out_of_scope_and_unavailable_cards_have_zero_influence(self):
        baseline = [event("music-1", "visit"), event("music-1", "vote", "np")]
        ignored = [event(key, kind, tag, scope)
                   for key, scope in [("optics-2", "bundled"), ("optics-3", "f" * 64),
                                      ("revoked", "account")]
                   for kind, tag in [("visit", ""), ("vote", "np"), ("heart", "on"), ("recall", "yes")]]
        self.assertEqual(rank(self.cards, ignored), rank(self.cards, []))
        self.assertEqual(rank(self.cards, baseline + ignored), rank(self.cards, baseline))

    def test_repeated_feedback_and_replacing_a_vote(self):
        initial = [event("optics-0", "visit"), event("optics-0", "vote", "np")]
        repeated = initial + [event("optics-0", "vote", "np") for _ in range(100)]
        self.assertEqual(rank(self.cards, initial), rank(self.cards, repeated))
        opposite = event("optics-0", "vote", "nn")
        self.assertEqual(rank(self.cards, repeated + [opposite]),
                         rank(self.cards, [initial[0], opposite]))

    def test_already_known_promotes_next_level_and_can_be_undone(self):
        lesson = card("visited", "optics", level=1)
        repeat = card("repeat", "optics", level=1)
        advanced = card("advanced", "optics", level=2)
        advanced["learning"]["concepts"] = ["dispersion"]
        cards = [repeat, advanced, lesson]
        visits = [event("visited", "visit")]
        known = visits + [event("visited", "vote", "kn")]
        self.assertEqual(ids(rank(cards, visits))[0], "repeat")
        promoted = recommend(cards, known)
        self.assertEqual(promoted[0]["id"], "advanced")
        self.assertEqual(promoted[0]["recommendation"]["reason"], "advance")
        self.assertEqual(recommend(cards, known + [event("visited", "vote", "undo")]),
                         recommend(cards, visits))

    def test_recall_moves_forward_or_offers_a_prerequisite(self):
        foundation, target, next_step = [card(key, "optics") for key in ("base", "lesson", "next")]
        foundation["learning"]["concepts"] = ["Optical path"]
        target["learning"].update(concepts=["Phase shift"], prerequisites=["optical path"])
        next_step["learning"].update(concepts=["Interference"], prerequisites=["PHASE SHIFT"])
        cards = [target, foundation, next_step]
        visits = [event("lesson", "visit"), event("lesson", "vote", "kn")]
        for responses, expected, reason in [
                (["yes"], "next", "advance"), (["no"], "base", "practice"),
                (["no", "no", "yes"], "next", "advance"),
                (["yes", "yes", "no"], "base", "practice")]:
            with self.subTest(responses=responses):
                attempts = [event("lesson", "recall", answer) for answer in responses]
                result = recommend(cards, visits + attempts)
                self.assertEqual(result[0]["id"], expected)
                self.assertEqual(result[0]["recommendation"]["reason"], reason)
                self.assertEqual(result[-1]["recommendation"]["reason"], "review")
                if len(attempts) == 3:
                    old = [event("lesson", "recall", answer) for answer in ["no", "yes"] * 8]
                    self.assertEqual(recommend(cards, visits + old + attempts), result)

    def test_tags_transfer_across_topics_but_search_aliases_do_not(self):
        seen, other, related = [card(key, key) for key in ("optics", "music", "radar")]
        seen["tags"] = ["Frequency response"]
        other["learning"]["aliases"] = ["frequency response"]
        related["tags"] = ["frequency RESPONSE"]
        cards = [other, related, seen]
        signals = [event("optics", "visit"), event("optics", "heart", "on")]
        self.assertEqual(ids(rank(cards, signals))[0], "radar")
        self.assertEqual(ids(rank(cards, signals + [event("optics", "heart", "off")]))[0], "music")

    def test_explanation_labels_belong_to_each_card_and_are_not_persisted_into_sources(self):
        cards = deepcopy(self.cards)
        signals = [event("music-1", "visit"), event("music-1", "vote", "np"),
                   event("optics-0", "heart", "on")]
        shown = recommend(cards, signals)
        self.assertEqual(ids(shown), ids(rank(self.cards, signals)))
        self.assertEqual(cards, self.cards)
        for item in shown:
            explanation = item["recommendation"]
            self.assertTrue(explanation["reason"])
            allowed = {"", item["topic"], *item["tags"], *item["learning"]["concepts"],
                       *item["learning"]["prerequisites"]}
            self.assertIn(explanation["label"], allowed)

    def test_singleton_empty_legacy_and_full_library(self):
        self.assertEqual(rank([], []), [])
        legacy = card("legacy", "history")
        legacy.pop("learning")
        legacy.pop("tags")
        self.assertEqual(rank([legacy], [event("legacy", "vote", "kn")]), [legacy])
        mixed = [legacy] + self.cards
        self.assertCountEqual(ids(rank(mixed, [event("legacy", "heart", "on")])), ids(mixed))
        cards = [card(f"item-{i}", f"subject-{i % 7}", f"folder-{i % 4}", i % 3 + 1)
                 for i in range(1000)]
        events = [event(f"item-{i}", "visit") for i in range(0, 1000, 2)]
        events.extend(event(f"item-{i}", "vote", ["kp", "kn", "np", "nn"][i % 4])
                      for i in range(0, 1000, 5))
        first = rank(cards, events)
        self.assertCountEqual(ids(first), ids(cards))
        self.assertEqual(first, rank(deepcopy(cards), deepcopy(events)))


@unittest.skipUnless(sys.platform == "linux", "HA uses descriptor-relative Linux file access")
class AccountFeedTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.shared = [card(f"item-{i}", subject) for i, subject in
                       enumerate(["music", "optics", "music", "optics", "music", "optics"])]
        self.shared[0]["learning"]["aliases"] = ["Příčná flétna"]
        self.restricted = card("item-1", "optics")
        self.restricted["learning"]["aliases"] = ["Žluťoučký paprsek"]
        self.save("shared", self.shared)
        self.save("restricted", [self.restricted])
        self.keys = {user: secrets.token_hex(32) for user in ("one", "two")}
        entries = [{"id": name, "token": key, "folders": "shared"} for name, key in self.keys.items()]
        self.users = Accounts({"accounts": entries}, self.root, self.root / "starter.json", server.validate)
        app = server.create_app(None, data=self.root, resolve=self.users.resolve, feed_provider=self.users.feed)
        context, fingerprint = server.tls_context({}, self.root)
        self.pin = Fingerprint(bytes.fromhex(fingerprint))
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=context)
        await site.start()
        self.base = f"https://127.0.0.1:{runner.addresses[0][1]}/v1/"
        self.client = ClientSession()
        self.addAsyncCleanup(self.client.close)

    def save(self, folder, cards):
        path = self.root / folder
        path.mkdir(exist_ok=True)
        (path / "feed.json").write_bytes(document(cards))

    async def call(self, account, endpoint="feed", *, events=None, query=None, status=200):
        headers = {"Authorization": "Bearer " + self.keys[account], "X-Knowledge-Account": account}
        params = {"q": query} if query is not None else {}
        method = "POST" if events is not None else "GET"
        body = {"events": events} if events is not None else None
        async with self.client.request(method, self.base + endpoint, params=params,
                                       json=body, ssl=self.pin, headers=headers) as response:
            self.assertEqual(response.status, status)
            return await response.json()

    async def test_alias_search_and_metadata_round_trip(self):
        matches = await self.call("one", "search", query="PRICNA FLETNA")
        self.assertEqual(len(matches["articles"]), 1)
        self.assertEqual(matches["articles"][0]["learning"], self.shared[0]["learning"])
        self.assertFalse((await self.call("two", "search", query="paprsek"))["articles"])
        self.users.grants["one"].append("restricted")
        visible = await self.call("one", "search", query="zlutoucky")
        self.assertEqual([x["folder"] for x in visible["articles"]], ["restricted"])
        self.assertFalse((await self.call("two", "search", query="zlutoucky"))["articles"])

    async def test_explanations_come_from_server_and_never_from_article_data(self):
        self.shared[0]["recommendation"] = {"reason": "forged", "label": "untrusted"}
        self.save("shared", self.shared)
        before = (await self.call("one"))["articles"]
        self.assertNotIn("untrusted", json.dumps(before))
        target = next(item for item in before if item["title"] == self.shared[0]["title"])
        await self.call("one", "events", events=[event(target["id"], "visit")])
        result = await self.call("one", "search", query="pricna fletna")
        self.assertEqual(result["articles"][0]["recommendation"]["reason"], "review")
        self.assertEqual((await self.call("two"))["articles"], before)

    async def test_other_account_and_revoked_folder_cannot_train_the_model(self):
        baseline = (await self.call("two"))["articles"]
        self.assertEqual((await self.call("one"))["articles"], baseline)
        self.users.grants["one"].append("restricted")
        combined = (await self.call("one"))["articles"]
        self.assertEqual(len(set(ids(combined))), len(baseline) + 1)
        restricted = next(c["id"] for c in combined if c["folder"] == "restricted")
        history = [event(restricted, "visit"), event(restricted, "vote", "np"),
                   event(restricted, "heart", "on"), event(restricted, "recall", "yes")]
        await self.call("one", "events", events=history)
        self.assertEqual((await self.call("two"))["articles"], baseline)
        self.users.grants["one"] = ["shared"]
        # A denied folder must not even be parsed, regardless of earlier access.
        (self.root / "restricted" / "feed.json").write_bytes(b"malformed")
        self.assertEqual((await self.call("one"))["articles"], baseline)
        self.assertFalse((await self.call("one", "search", query="paprsek"))["articles"])
        last = baseline[-1]["id"]
        await self.call("one", "events", events=[event(last, "heart", "on")])
        self.assertEqual((await self.call("two"))["articles"], baseline)
        one = await self.call("one", "summary?scope=account")
        two = await self.call("two", "summary?scope=account")
        self.assertEqual((one["count"], two["count"]), (5, 0))

    async def test_legacy_and_valid_metadata_bounds(self):
        legacy = card("old", "legacy")
        legacy.pop("learning")
        legacy.pop("tags")
        cards = [legacy]
        for index, skill in enumerate(("interpret", "calculate", "diagnose", "compare", "explain", "design")):
            item = card(f"card-{index}", "practice", level=1 + index % 3)
            item["learning"]["skill"] = skill
            item["learning"]["prerequisites"] = ["background"]
            cards.append(item)
        self.save("shared", cards)
        delivered = (await self.call("one"))["articles"]
        self.assertCountEqual([c["title"] for c in delivered], [c["title"] for c in cards])
        for item in cards[1:]:
            found = next(c for c in delivered if c["title"] == item["title"])
            self.assertEqual(found["learning"], item["learning"])

    async def test_bad_metadata_rejects_the_whole_feed_and_search(self):
        valid = self.shared[0]
        bad = [[], "invalid", 123, None, {}, {**valid["learning"], "unknown": 1}]
        for field, value in [("level", True), ("level", 0), ("level", 4), ("level", "2"),
                             ("skill", "undefined"), ("aliases", ["ok", 1]),
                             ("concepts", "optics"), ("prerequisites", [False]),
                             ("concepts", []), ("concepts", ["a", "b", "c", "d"]),
                             ("prerequisites", ["a", "b", "c", "d"]),
                             ("aliases", ["a", "b", "c", "d", "e"]),
                             ("aliases", ["a" * 49]), ("aliases", [" "]),
                             ("aliases", ["control\ncharacter"]),
                             ("aliases", ["Řád", "R\u030ca\u0301d"]),
                             ("concepts", ["Alpha  BETA", "alpha beta"]),
                             ("prerequisites", [valid["topic"].upper()])]:
            bad.append({**valid["learning"], field: value})
        for learning in bad:
            with self.subTest(learning=learning):
                self.save("shared", [valid, {**self.shared[1], "learning": learning}])
                with self.assertRaises(ValueError):
                    self.users.cards("one")
                error = await self.call("one", status=503)
                self.assertNotIn("articles", error)
                error = await self.call("one", "search", query="music", status=503)
                self.assertNotIn("articles", error)


if __name__ == "__main__":
    unittest.main()
