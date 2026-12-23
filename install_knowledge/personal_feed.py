"""Per-reader daily recommendations, live exposure caps and the study cadence."""
import asyncio
from collections import deque
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import analytics_db
import ranking

MAX_BYTES = 4 * 1024 * 1024
DEFAULT = {"learning": False, "interval": 3, "limit": 0, "keepFavorites": True,
           "time": "03:00", "roles": {}}
PROFILE_FIELDS = ("learning", "interval", "limit", "keepFavorites", "roles")
PROFILE_KEYS = {*PROFILE_FIELDS, "id", "name", "weighted", "weights", "pins"}
SNOOZE_MS = 31 * 86_400_000
LOCKS = [threading.RLock() for _ in range(32)]


def local_zone():
    try:
        return ZoneInfo(os.getenv("TZ") or "Europe/Prague")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("Europe/Prague")


def next_run(now, at, zone):
    """First occurrence on a repeated hour, first valid minute after a DST gap."""
    now_local = datetime.fromtimestamp(now / 1000, zone)
    hour, minute = map(int, at.split(":"))
    for offset in (0, 1, 2):
        target = datetime.combine(now_local.date() + timedelta(days=offset),
                                  datetime.min.time()).replace(hour=hour, minute=minute)
        for _ in range(24 * 60 + 1):
            instant = target.replace(tzinfo=zone, fold=0).astimezone(timezone.utc)
            if instant.astimezone(zone).replace(tzinfo=None) == target:
                stamp = int(instant.timestamp()) * 1000
                if stamp > now:
                    return stamp
                break
            target += timedelta(minutes=1)
    raise ValueError("Invalid local schedule")


def checked(settings, folders):
    if (not isinstance(settings, dict) or set(settings) != set(DEFAULT)
            or any(type(settings[k]) is not bool for k in ("learning", "keepFavorites"))
            or type(settings["interval"]) is not int or not 1 <= settings["interval"] <= 50
            or type(settings["limit"]) is not int or not 0 <= settings["limit"] <= 100
            or not isinstance(settings["time"], str)
            or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", settings["time"])
            or not isinstance(settings["roles"], dict)
            or any(f not in folders or role not in ("study", "fun", "off")
                   for f, role in settings["roles"].items())):
        raise ValueError("Invalid reader settings")
    return settings


def checked_mix(data, active, folders, topics, now, *, submitted):
    """Validate writes strictly. On read, forget references outside the live grant set."""
    if data is None and not submitted:
        profile = {k: active[k] for k in PROFILE_FIELDS}
        profile.update(id="default", name="", weighted=False, weights={}, pins=[])
        return {"active": "default", "profiles": [profile], "snoozed": {}}, profile
    if (not isinstance(data, dict) or set(data) != {"active", "profiles", "snoozed"}
            or not isinstance(data["profiles"], list) or not 1 <= len(data["profiles"]) <= 12
            or not isinstance(data["active"], str)
            or not isinstance(data["snoozed"], dict) or len(data["snoozed"]) > 100):
        raise ValueError("Invalid mix")
    # Reserve both localized labels for the built-in profile across language switches.
    profiles, names = {}, {"default", "výchozí"}
    for item in data["profiles"]:
        if not isinstance(item, dict) or set(item) != PROFILE_KEYS:
            raise ValueError("Invalid profile")
        key, name, pins, weights = (item[k] for k in ("id", "name", "pins", "weights"))
        if (not isinstance(key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", key)
                or key in profiles or not isinstance(name, str) or len(name.encode("utf-16-le")) > 80
                or any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in name)
                or (name != "" if key == "default" else not name.strip())
                or type(item["weighted"]) is not bool
                or not isinstance(pins, list) or len(pins) > 8 or any(not isinstance(i, str) for i in pins)
                or len(set(pins)) != len(pins)
                or not isinstance(weights, dict) or not isinstance(item["roles"], dict)
                or any(type(w) is not int or not 0 <= w <= 100 for w in weights.values())):
            raise ValueError("Invalid profile fields")
        canonical = unicodedata.normalize("NFKC", " ".join(name.split())).casefold()
        if canonical in names:
            raise ValueError("Duplicate profile name")
        names.add(canonical)
        if submitted and (set(pins) | set(weights) | set(item["roles"])) - folders.keys():
            raise ValueError("Unknown folder")
        profile = dict(item, name=name.strip(), pins=[i for i in pins if i in folders],
                       weights={i: w for i, w in weights.items() if i in folders},
                       roles={i: r for i, r in item["roles"].items() if i in folders})
        checked(dict({k: profile[k] for k in PROFILE_FIELDS}, time=active["time"]), folders)
        profiles[key] = profile
    if "default" not in profiles or data["active"] not in profiles:
        raise ValueError("Missing profile")
    selected = profiles[data["active"]]
    # A legacy editor posts only these fields. Its changes belong to the
    # current profile and must not reset weights, pins or other profiles.
    selected.update({k: active[k] for k in PROFILE_FIELDS})
    snoozed = {}
    for topic, until in data["snoozed"].items():
        if (not isinstance(topic, str) or len(topic.encode("utf-16-le")) > 128
                or type(until) is not int or until < 0
                or submitted and (topic not in topics or until > now + SNOOZE_MS)):
            raise ValueError("Invalid topic pause")
        if topic in topics and until > now:
            snoozed[topic] = until
    return {"active": data["active"], "profiles": list(profiles.values()), "snoozed": snoozed}, selected


def weighted_order(queues, weights):
    """Smooth weighted round robin, retaining the rank within every folder."""
    active = {i: weights.get(i, 10) for i in sorted(queues) if queues[i] and weights.get(i, 10)}
    credit = dict.fromkeys(active, 0)
    output = []
    while active:
        total = 0
        for i, weight in active.items():
            credit[i] += weight
            total += weight
        winner = max(active, key=credit.get)  # Ties use insertion order, i.e. ascending ID.
        output.append(queues[winner].popleft())
        credit[winner] -= total
        if not queues[winner]:
            del active[winner]
    return output


def mix(articles, study, interval):
    """Use a full interval between lessons. Do not dump a tail of unused lessons."""
    if not articles:
        return list(study)
    output = []
    for i, article in enumerate(articles, 1):
        output.append(article)
        if i % interval == 0 and i // interval <= len(study):
            output.append(study[i // interval - 1])
    return output


def guarded_read(db_path):
    db = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    return db


def trained_order(cards, client, db_path, now, zone):
    with closing(guarded_read(db_path)) as db:
        events = db.execute("""SELECT ts,scope,article,kind,tag,active,depth FROM events
            WHERE client=? AND scope='account' AND ts BETWEEN ? AND ?
            AND kind IN ('visit','heart','vote','recall','time','hold','skip','detail','source','next','back')
            ORDER BY ts,seq""", (client, now - analytics_db.RETENTION_MS, now))
        rows = [dict(e) for e in events]
    cycle = client.hex() + "/" + datetime.fromtimestamp(now / 1000, zone).date().isoformat()
    return [(card["id"], reason, label)
            for card, reason, label in ranking.ordered(cards, rows, now, cycle=cycle)]


def snapshot(accounts, path, uid, *, settings=None, rebuild=False, save=False, now=None):
    if not isinstance(uid, str) or not uid:
        raise ValueError("Invalid reader")
    client = analytics_db.account_digest(uid)
    with LOCKS[client[0] % len(LOCKS)]:
        revision = accounts.revision(uid)
        if revision is None:
            raise KeyError("Unknown reader")
        cards = accounts.cards(uid)
        folders = accounts.folders_for(uid)
        if not folders:
            raise PermissionError("No accessible collections")
        return _assemble(accounts, path, uid, revision, client, cards, folders, settings, rebuild, save, now)


def latest_answers(db, client, library, now):
    # A late offline upload does not supersede a newer answer. Resolve equal
    # timestamps by acceptance order and ignore invalid or unrelated events.
    rows = db.execute("""SELECT article,tag FROM events WHERE client=? AND scope='account'
                         AND kind='recall' AND tag IN ('yes','no') AND ts BETWEEN ? AND ?
                         ORDER BY ts,seq""", (client, now - analytics_db.RETENTION_MS, now))
    return {i: answer for i, answer in rows if i in library}


def _assemble(accounts, path, uid, revision, client, cards, folders, settings, rebuild, save, now):
    now = time.time_ns() // 1_000_000 if now is None else now
    zone = local_zone()
    library = {c["id"]: c for c in cards}
    if len(library) != len(cards):
        raise ValueError("Duplicate card in library")
    definitions = {f["id"]: f["kind"] for f in folders}
    signature = hashlib.sha256(json.dumps([folders, cards], ensure_ascii=False,
                               separators=(",", ":"), sort_keys=True).encode()).hexdigest()
    with closing(guarded_read(path)) as db:
        db.execute("BEGIN")
        row = db.execute("""SELECT p.*, m.document FROM feed_plans p
                           LEFT JOIN feed_mix m USING(client) WHERE p.client=?""", (client,)).fetchone()
        stats = {r["article"]: (r["visits"], r["favorite"]) for r in db.execute(
            "SELECT article,visits,favorite FROM exposures WHERE client=?", (client,))
                 if r["article"] in library}
        answers = latest_answers(db, client, library, now)
    prior = json.loads(row["settings"]) if row else DEFAULT
    if settings is not None and not isinstance(settings, dict):
        raise ValueError("Invalid preferences")
    submitted = settings is not None and "mix" in settings
    saved = row["document"] if row else None
    requested = settings["mix"] if submitted else json.loads(saved) if saved else None
    selected = (checked({k: v for k, v in settings.items() if k != "mix"}, definitions)
                if settings is not None else prior)
    roles = {f: selected["roles"].get(f, kind) for f, kind in definitions.items()}
    active = dict(selected, roles=roles)
    preferences, profile = checked_mix(requested, active, definitions, {c["topic"] for c in cards},
                                       now, submitted=submitted)
    changed = (not row or rebuild or settings is not None or signature != row["library"]
               or row["zone"] != zone.key or row["due"] <= now or now < row["updated"])
    if changed:
        updated = now
        due = next_run(now, active["time"], zone)
        order = trained_order(cards, client, path, now, zone)
    else:
        updated, due, order = row["updated"], row["due"], json.loads(row["ranking"])
    fun, study, all_cards, queues = [], [], [], {}
    for cid, reason, label in order:
        card = library[cid]
        role = roles[card["folder"]]
        all_cards.append(dict(card, recommendation={"reason": reason, "label": label}))
        if (role == "off" or role == "study" and not active["learning"]
                or card["topic"] in preferences["snoozed"]):
            continue
        visits, favorite = stats.get(cid, (0, False))
        if (active["limit"] and visits >= active["limit"]
                and not (active["keepFavorites"] and favorite)):
            continue
        if profile["weighted"]:
            queues.setdefault(card["folder"], deque()).append(cid)
        else:
            (study if role == "study" else fun).append(cid)
    stream = (weighted_order(queues, profile["weights"]) if profile["weighted"]
              else mix(fun, study, active["interval"]))
    plan = {"settings": active, "folders": folders, "order": stream, "mix": preferences, "answers": answers,
            "counts": {i: v[0] for i, v in stats.items() if v[0]},
            "favorites": [i for i, v in stats.items() if v[1]],
            "updatedAt": updated, "nextAt": due, "timezone": zone.key}
    if accounts.revision(uid) != revision:
        raise PermissionError("Reader access changed")
    if changed and (save or rebuild or settings is not None):
        if settings is not None:
            encode_feed(uid, plan, all_cards)  # Reject a change the phone would be unable to receive.
        with closing(sqlite3.connect(path, timeout=5)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            # An erase and an in-flight refresh must not resurrect stale predictions.
            version = db.execute("SELECT updated FROM feed_plans WHERE client=?", (client,)).fetchone()
            if (version[0] if version else None) != (row["updated"] if row else None):
                raise ValueError("Reader data changed. Refresh and retry.")
            db.execute("""INSERT INTO feed_plans
                       (client,settings,library,ranking,updated,due,zone) VALUES(?,?,?,?,?,?,?)
                       ON CONFLICT(client) DO UPDATE SET settings=excluded.settings,library=excluded.library,
                       ranking=excluded.ranking,updated=excluded.updated,due=excluded.due,zone=excluded.zone""",
                       (client, json.dumps(active), signature, json.dumps(order), updated, due, zone.key))
            if submitted or saved:
                db.execute("""INSERT INTO feed_mix(client,document) VALUES(?,?)
                           ON CONFLICT(client) DO UPDATE SET document=excluded.document""",
                           (client, json.dumps(preferences, ensure_ascii=False, separators=(",", ":"))))
        if accounts.revision(uid) != revision:
            raise PermissionError("Reader access changed")
    return plan, all_cards


def get_plan(accounts, path, uid, **options):
    return snapshot(accounts, path, uid, **options)[0]


def encode_feed(uid, plan, cards):
    body = json.dumps({"version": 1, "account": uid, "articles": cards, "personalization": plan},
                      ensure_ascii=False, separators=(",", ":")).encode()
    if len(body) > MAX_BYTES:
        raise ValueError("Combined feed exceeds 4 MiB")
    return body


def build_feed(accounts, uid, path, *, save=True):
    return encode_feed(uid, *snapshot(accounts, path, uid, save=save))


def studio_plan(accounts, path, form):
    keys = set(form)
    if keys == {"account", "settings"} and isinstance(form["settings"], dict):
        options = {"settings": form["settings"]}
    elif keys == {"account", "rebuild"} and form["rebuild"] is True:
        options = {"rebuild": True}
    elif keys == {"account"}:
        options = {}
    else:
        raise ValueError("Invalid Studio plan request")
    plan, cards = snapshot(accounts, path, form["account"], **options)
    progress = {f["id"]: {"total": 0, "opened": 0, "correct": 0, "wrong": 0} for f in plan["folders"]}
    for card in cards:
        info, cid = progress[card["folder"]], card["id"]
        info["total"] += 1
        info["opened"] += int(plan["counts"].get(cid, 0) > 0)
        answer = plan["answers"].get(cid)
        if answer:
            info["correct" if answer == "yes" else "wrong"] += 1
    return dict(plan, progress=progress)


def refresh_due(accounts, path, now=None):
    """Startup catch-up and per-reader daily refresh. One bad library cannot stall others."""
    now = time.time_ns() // 1_000_000 if now is None else now
    with closing(guarded_read(path)) as db:
        deadlines = {row["client"]: (row["due"], row["zone"]) for row in
                     db.execute("SELECT client,due,zone FROM feed_plans")}
    updated, failed = 0, 0
    for uid, grants in accounts.grants.items():
        if not grants:
            continue
        due, zone = deadlines.get(analytics_db.account_digest(uid), (0, ""))
        if due > now and zone == local_zone().key:
            continue
        try:
            get_plan(accounts, path, uid, now=now, save=True)
            updated += 1
        except (ValueError, KeyError, TypeError, RecursionError, OSError, sqlite3.Error):
            failed += 1
    return updated, failed


async def run_scheduler(accounts, path):
    while True:
        try:
            _, failures = await asyncio.to_thread(refresh_due, accounts, path)
            if failures:
                print("Some feed plans could not be refreshed. Check the folders in Studio.", flush=True)
        except (OSError, sqlite3.Error, ValueError):
            print("Feed scheduling unavailable. Check storage and timezone.", flush=True)
        await asyncio.sleep(30)
