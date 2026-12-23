"""Per-reader daily recommendations, live exposure caps and the study cadence."""
import asyncio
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
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import analytics_db
import ranking

MAX_BYTES = 4 * 1024 * 1024
DEFAULT = {"learning": False, "interval": 3, "limit": 0, "keepFavorites": True,
           "time": "03:00", "roles": {}}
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
        row = db.execute("SELECT * FROM feed_plans WHERE client=?", (client,)).fetchone()
        stats = {r["article"]: (r["visits"], r["favorite"]) for r in db.execute(
            "SELECT article,visits,favorite FROM exposures WHERE client=?", (client,))
                 if r["article"] in library}
    prior = json.loads(row["settings"]) if row else DEFAULT
    selected = checked(settings, definitions) if settings is not None else prior
    roles = {f: selected["roles"].get(f, kind) for f, kind in definitions.items()}
    active = dict(selected, roles=roles)
    changed = (not row or rebuild or settings is not None or signature != row["library"]
               or row["zone"] != zone.key or row["due"] <= now or now < row["updated"])
    if changed:
        updated = now
        due = next_run(now, active["time"], zone)
        order = trained_order(cards, client, path, now, zone)
    else:
        updated, due, order = row["updated"], row["due"], json.loads(row["ranking"])
    if accounts.revision(uid) != revision:
        raise PermissionError("Reader access changed")
    if changed and (save or rebuild or settings is not None):
        with closing(sqlite3.connect(path, timeout=5)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            # An erase and an in-flight refresh must not resurrect stale predictions.
            version = db.execute("SELECT updated FROM feed_plans WHERE client=?", (client,)).fetchone()
            if (version[0] if version else None) != (row["updated"] if row else None):
                raise ValueError("Reader data changed. Refresh and retry.")
            db.execute("""INSERT OR REPLACE INTO feed_plans
                       (client,settings,library,ranking,updated,due,zone) VALUES(?,?,?,?,?,?,?)""",
                       (client, json.dumps(active), signature, json.dumps(order), updated, due, zone.key))
    fun, study, all_cards = [], [], []
    for cid, reason, label in order:
        card = library[cid]
        role = roles[card["folder"]]
        all_cards.append(dict(card, recommendation={"reason": reason, "label": label}))
        visits, favorite = stats.get(cid, (0, False))
        if (active["limit"] and visits >= active["limit"]
                and not (active["keepFavorites"] and favorite)):
            continue
        if role == "fun":
            fun.append(cid)
        elif role == "study" and active["learning"]:
            study.append(cid)
    stream = mix(fun, study, active["interval"])
    plan = {"settings": active, "folders": folders, "order": stream,
            "counts": {i: v[0] for i, v in stats.items() if v[0]},
            "favorites": [i for i, v in stats.items() if v[1]],
            "updatedAt": updated, "nextAt": due, "timezone": zone.key}
    return plan, all_cards


def get_plan(accounts, path, uid, **options):
    return snapshot(accounts, path, uid, **options)[0]


def build_feed(accounts, uid, path, *, save=True):
    plan, cards = snapshot(accounts, path, uid, save=save)
    body = json.dumps({"version": 1, "account": uid, "articles": cards, "personalization": plan},
                      ensure_ascii=False, separators=(",", ":")).encode()
    if len(body) > MAX_BYTES:
        raise ValueError("Combined feed exceeds 4 MiB")
    return body


def studio_plan(accounts, path, form):
    keys = set(form)
    if keys == {"account", "settings"} and isinstance(form["settings"], dict):
        return get_plan(accounts, path, form["account"], settings=form["settings"])
    if keys == {"account", "rebuild"} and form["rebuild"] is True:
        return get_plan(accounts, path, form["account"], rebuild=True)
    if keys == {"account"}:
        return get_plan(accounts, path, form["account"])
    raise ValueError("Invalid Studio plan request")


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
