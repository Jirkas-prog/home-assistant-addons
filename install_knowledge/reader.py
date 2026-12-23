"""Use the phone's account feed and event ledger for the Ingress reader."""
import json
import time

import analytics_db


DAY = 86_400_000
INTERVALS = (1, 1, 3, 7, 14, 30)
WITHOUT_CARD = frozenset("menu filter search select open resume end sync".split())
MENU = frozenset("home feed library stats settings topics picks new curious life relations all allCards personal saved newCards due quick".split())
CHOICES = {
    "vote": frozenset(("kp", "kn", "np", "nn", "undo")),
    "heart": frozenset(("on", "off")),
    "recall": frozenset(("yes", "no")),
}


def state(accounts, db_path, uid, *, save_plan=False):
    """Rebuild only the marks the reader may currently see, in timestamp and sequence order."""
    if accounts.persistent:
        from personal_feed import build_feed
        data = json.loads(build_feed(accounts, uid, db_path, save=save_plan))
    else:
        data = json.loads(accounts.feed(uid, db_path))
    cards = data["articles"]
    marks = {card["id"]: {"heart": False, "vote": "", "seen": False, "level": 0, "due": 0}
             for card in cards}
    if "personalization" in data:
        plan = data["personalization"]
        for cid, count in plan["counts"].items():
            marks[cid].update(seen=True, visits=count)
        for cid in plan["favorites"]:
            marks[cid]["heart"] = True
    last = ""
    history = analytics_db.history(db_path, uid)
    now = time.time_ns() // 1_000_000
    for event in history:
        article = event["article"]
        if event["scope"] != "account" or article not in marks or event["ts"] > now:
            continue
        mark = marks[article]
        kind, tag = event["kind"], event["tag"]
        if kind == "visit":
            last = article
            mark["seen"] = True
        elif tag in CHOICES.get(kind, ()):
            if kind == "heart":
                mark["heart"] = tag == "on"
            elif kind == "vote":
                mark["vote"] = "" if tag == "undo" else tag
            elif kind == "recall":
                # Mirror the Android reader's local quiz schedule, not the ranking model.
                mark["seen"] = True
                level = min(5, mark["level"] + 1) if tag == "yes" else 0
                mark.update(level=level, due=event["ts"] + INTERVALS[level] * DAY)
    result = {"account": uid, "articles": cards, "marks": marks, "last": last}
    if "personalization" in data:
        result["personalization"] = data["personalization"]
    return result


def check_batch(events):
    batch = analytics_db.check_batch({"events": events})
    for event in batch:
        kind = event["kind"]
        if (event["scope"] != "account" or (not event["article"] and kind not in WITHOUT_CARD)
                or (kind in CHOICES and event["tag"] not in CHOICES[kind])):
            raise ValueError("Invalid reader event")
    return batch


def permitted(batch, cards):
    """Reject the entire batch if a card or topic is outside the current folder grants."""
    ids = {card["id"] for card in cards}
    topics = {card["topic"] for card in cards}
    labels = MENU | topics | {"topic/" + topic for topic in topics}
    return all((not event["article"] or event["article"] in ids)
               and (event["kind"] not in ("menu", "filter") or event["tag"] in labels)
               for event in batch)
