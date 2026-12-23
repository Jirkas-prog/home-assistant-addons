"""Account-scoped analytics. Never persist authentication credentials or installation keys."""
from contextlib import closing
from pathlib import Path
import hashlib
import json
import re
import sqlite3
import time

RETENTION_MS = 90 * 86_400_000
MAX_EVENTS = 50_000
PAGE_SIZE = 250
FEEDBACK_BYTES = 16 * 1024
FEEDBACK_VIEWS = frozenset("main detail quiz answer format help topics end config confirm history why".split())
FEEDBACK_LABELS = {"section": 128, "articleId": 96, "articleTitle": 200, "topic": 64}
LINE_BREAKS = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
SCOPE = re.compile(r"(?:account|bundled|[a-f0-9]{64})")
UUID = re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}")
KINDS = frozenset("visit time hold next back skip menu filter select detail source question "
                  "answer recall vote heart end search open sync resume".split())
FIELDS = ("uid", "ts", "scope", "session", "article", "kind", "tag",
          "visible", "active", "held", "depth", "position")

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    client BLOB NOT NULL, seq INTEGER NOT NULL,
    uid TEXT NOT NULL, ts INTEGER NOT NULL, scope TEXT NOT NULL, session TEXT NOT NULL,
    article TEXT NOT NULL, kind TEXT NOT NULL, tag TEXT NOT NULL,
    visible INTEGER NOT NULL, active INTEGER NOT NULL, held INTEGER NOT NULL,
    depth INTEGER NOT NULL, position INTEGER NOT NULL,
    PRIMARY KEY (client,seq), UNIQUE(client,uid)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS retention ON events(ts);
CREATE INDEX IF NOT EXISTS by_scope ON events(client,scope,article);

-- Explicit submissions have a different lifetime from passive learning events.
CREATE TABLE IF NOT EXISTS feedback (
    client BLOB NOT NULL, uid TEXT NOT NULL, opened INTEGER NOT NULL,
    received INTEGER NOT NULL, message TEXT NOT NULL, context TEXT NOT NULL,
    protected_article TEXT NOT NULL, ha_user_id TEXT NOT NULL,
    UNIQUE(client,uid)
);
CREATE INDEX IF NOT EXISTS feedback_recent ON feedback(client,received);

-- Keep a per-card total beyond the short raw event retention window. Triggers
-- fire only for a newly accepted event, including when a phone retries a batch.
CREATE TABLE IF NOT EXISTS exposures (
    client BLOB NOT NULL, article TEXT NOT NULL, visits INTEGER NOT NULL DEFAULT 0,
    favorite INTEGER NOT NULL DEFAULT 0, heart_ts INTEGER NOT NULL DEFAULT -1,
    PRIMARY KEY (client, article)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS feed_plans (
    client BLOB PRIMARY KEY, settings TEXT NOT NULL, library TEXT NOT NULL,
    ranking TEXT NOT NULL, updated INTEGER NOT NULL, due INTEGER NOT NULL, zone TEXT NOT NULL
) WITHOUT ROWID;
-- Keep the previous six-field settings document readable by older versions.
CREATE TABLE IF NOT EXISTS feed_mix (
    client BLOB PRIMARY KEY REFERENCES feed_plans(client) ON DELETE CASCADE,
    document TEXT NOT NULL
) WITHOUT ROWID;
CREATE TRIGGER IF NOT EXISTS visit_accepted AFTER INSERT ON events
WHEN NEW.scope='account' AND NEW.article<>'' AND NEW.kind='visit'
BEGIN
    INSERT INTO exposures(client,article,visits) VALUES(NEW.client,NEW.article,1)
    ON CONFLICT(client,article) DO UPDATE SET visits=visits+1;
END;
CREATE TRIGGER IF NOT EXISTS heart_accepted AFTER INSERT ON events
WHEN NEW.scope='account' AND NEW.article<>'' AND NEW.kind='heart' AND NEW.tag IN ('on','off')
BEGIN
    INSERT INTO exposures(client,article,favorite,heart_ts)
    VALUES(NEW.client,NEW.article,NEW.tag='on',NEW.ts)
    ON CONFLICT(client,article) DO UPDATE SET favorite=excluded.favorite,heart_ts=excluded.heart_ts
    WHERE excluded.heart_ts>=heart_ts;
END;
CREATE TABLE IF NOT EXISTS migrations (name TEXT PRIMARY KEY) WITHOUT ROWID;
"""

# Keep the metric names and units identical to the Android ledger.
ROWS = """
SELECT article, SUM(kind='visit') AS visits, SUM(visible) AS visible,
       SUM(active) AS active, SUM(held) AS held, SUM(kind='hold') AS holds,
       SUM(kind='hold' AND tag='next') AS ready, SUM(kind='skip') AS skips,
       SUM(CASE WHEN kind='hold' AND tag='next' THEN held ELSE 0 END) AS readyTime,
       SUM(kind='source') AS sources, MAX(depth) AS depth, SUM(kind='detail') AS details,
       SUM(kind='recall') AS attempts, SUM(kind='recall' AND tag='yes') AS correct,
       MAX(ts) AS last
"""


def account_digest(account_id):
    if not isinstance(account_id, str) or not account_id.strip():
        raise ValueError("Missing account")
    return hashlib.sha256(account_id.encode("utf-8")).digest()


def check_feedback(body, client):
    """Validate a strict, credential-free snapshot from the sending client."""
    if not isinstance(body, dict) or set(body) != {"id", "text", "openedAt", "context"}:
        raise ValueError("Invalid feedback envelope")
    ctx = body["context"]
    if (not isinstance(ctx, dict)
            or set(ctx) != {"client", "page", "view", "source", "position", *FEEDBACK_LABELS}):
        raise ValueError("Invalid feedback context")
    if (not isinstance(body["id"], str) or not re.fullmatch(r"[a-f0-9]{32}", body["id"])
            or type(body["openedAt"]) is not int or not 1 <= body["openedAt"] <= 2**53 - 1
            or ctx["client"] != client or client not in ("android", "web")
            or ctx["page"] not in ("browse", "feed", "library", "stats", "settings")
            or not isinstance(ctx["view"], str) or ctx["view"] not in FEEDBACK_VIEWS
            or ctx["source"] not in ("ha", "starter", "github", "smb")
            or (client == "web" and ctx["source"] != "ha")
            or type(ctx["position"]) is not int or not 0 <= ctx["position"] <= 1000):
        raise ValueError("Invalid feedback fields")
    for field, limit in (("text", 1000), *FEEDBACK_LABELS.items()):
        value = body[field] if field == "text" else ctx[field]
        if (not isinstance(value, str) or LINE_BREAKS.search(value)
                or len(value.encode("utf-16-le")) > 2 * limit):
            raise ValueError("Invalid feedback text")
    if (not body["text"].strip()
            or ctx["articleId"] and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", ctx["articleId"])
            or not ctx["articleId"] and (ctx["articleTitle"] or ctx["topic"] or ctx["position"])):
        raise ValueError("Invalid feedback article")
    return ctx["articleId"] if ctx["source"] == "ha" else ""


def save_feedback(db, client, body, ha_user_id, received):
    # The transport validates the client and current article grant before this transaction.
    ctx = body["context"]
    protected = ctx["articleId"] if ctx["source"] == "ha" else ""
    payload = (body["openedAt"], body["text"], json.dumps(ctx, sort_keys=True, ensure_ascii=False))
    prior = db.execute("SELECT opened,message,context FROM feedback WHERE client=? AND uid=?",
                       (client, body["id"])).fetchone()
    if prior is not None:
        if tuple(prior) != payload:
            return None  # Conflict. Never reveal the earlier text or replace its receipt.
    else:
        db.execute("""INSERT INTO feedback(client,uid,opened,message,context,received,protected_article,ha_user_id)
                      VALUES(?,?,?,?,?,?,?,?)""",
                   (client, body["id"], *payload, received, protected, ha_user_id))
    return {"ok": True, "id": body["id"]}


def list_feedback(db, client, cards, limit, before=None):
    # Apply current grants before LIMIT. No room for private HA identity in the public projection.
    db.execute("CREATE TEMP TABLE visible(article TEXT PRIMARY KEY) WITHOUT ROWID")
    db.executemany("INSERT INTO visible VALUES(?)", ((card["id"],) for card in cards))
    rows = db.execute("""SELECT uid,opened,received,message,context FROM feedback
                         WHERE client=? AND (protected_article='' OR protected_article IN (SELECT article FROM visible))
                         AND (? IS NULL OR (received,rowid)<(
                             SELECT received,rowid FROM feedback WHERE client=? AND uid=?))
                         ORDER BY received DESC,rowid DESC LIMIT ?""", (client, before, client, before, limit))
    return [{"id": row["uid"], "text": row["message"], "openedAt": row["opened"],
             "receivedAt": row["received"], "context": json.loads(row["context"])} for row in rows]


def studio_read(path, uid, cards, feedback=False):
    """No pruning, schema changes or other persistent writes during a Studio preview."""
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        client = account_digest(uid)
        return list_feedback(db, client, cards, 100) if feedback else summary(db, client, "account", cards)


def history(db_path, account_id):
    """Return one account's recent learning signals. Filter by allowed articles before ranking."""
    client = account_digest(account_id)
    cutoff = time.time_ns() // 1_000_000 - RETENTION_MS
    with closing(sqlite3.connect(db_path, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT seq,ts,scope,article,kind,tag FROM events "
                          "WHERE client=? AND ts>=? AND kind IN ('vote','heart','visit','recall') "
                          "ORDER BY ts,seq", (client, cutoff))
        return [dict(row) for row in rows]


def check_batch(body):
    if not isinstance(body, dict) or set(body) != {"events"}:
        raise ValueError("Invalid envelope")
    batch = body["events"]
    if not isinstance(batch, list) or len(batch) > 100:
        raise ValueError("Invalid batch")
    for event in batch:
        if not isinstance(event, dict) or event.keys() != set(FIELDS):
            raise ValueError("Unexpected event fields")
        for field in ("uid", "scope", "session", "article", "kind", "tag"):
            if not isinstance(event[field], str):
                raise ValueError("Invalid field type")
        if (not UUID.fullmatch(event["uid"]) or event["uid"][14] != "4"
                or event["uid"][19] not in "89ab" or not UUID.fullmatch(event["session"])
                or not SCOPE.fullmatch(event["scope"]) or event["kind"] not in KINDS
                or not re.fullmatch(r"[A-Za-z0-9._-]{0,96}", event["article"])
                or len(event["tag"].encode("utf-16-le")) > 320):
            raise ValueError("Invalid event")
        for field, limit in (("visible", 86400000), ("active", 86400000), ("held", 86400000),
                             ("depth", 100), ("position", 1000), ("ts", 2**63 - 1)):
            if type(event[field]) is not int or not 0 <= event[field] <= limit:
                raise ValueError("Invalid metric")
    return batch


def append(db, client, batch, cutoff):
    start = db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE client=?",
                       (client,)).fetchone()[0]
    # Offline queues can include expired rows. Acknowledge and skip those rows.
    fresh = (event for event in batch if event["ts"] >= cutoff)
    rows = ((client, start + i, *(event[k] for k in FIELDS)) for i, event in enumerate(fresh))
    db.executemany("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
                   "ON CONFLICT(client,uid) DO NOTHING", rows)
    db.execute("""DELETE FROM events WHERE client=? AND seq <= (
        SELECT seq FROM events WHERE client=? ORDER BY seq DESC LIMIT 1 OFFSET ?
    )""", (client, client, MAX_EVENTS))
    return {"ok": True}


def summary(db, client, scope, cards=None):
    args = (client, scope)
    source = " FROM events WHERE client=? AND scope=?"
    if cards is not None:
        # One connection per transaction. Insert one pair at a time so a 1,000-card
        # library works even on SQLite builds limited to 999 bound parameters.
        db.execute("CREATE TEMP TABLE allowed(article TEXT PRIMARY KEY, topic TEXT) WITHOUT ROWID")
        db.executemany("INSERT INTO allowed VALUES(?, ?)",
                       ((card["id"], card["topic"]) for card in cards))
        # Apply the same visibility rule before aggregation and the top-20 limit.
        # Android sends navigation without a card ID and topics as topic/<name>.
        source += """
            AND (article IN (SELECT article FROM allowed)
                 OR (article='' AND kind IN ('menu','filter','search','select','open','resume','end','sync')))
            AND (kind NOT IN ('menu','filter')
                 OR tag IN ('home','feed','library','stats','settings','topics','picks','new','curious','life','relations','all','allCards',
                            'personal','saved','newCards','due','quick')
                 OR tag IN (SELECT 'topic/' || topic FROM allowed)
                 OR tag IN (SELECT topic FROM allowed))
        """
    rows = {}
    for row in db.execute(ROWS + source + " AND article<>'' GROUP BY article", args):
        value = dict(row)
        rows[value.pop("article")] = value
    sessions, days = db.execute("""
        SELECT COUNT(DISTINCT session), COUNT(DISTINCT date(ts/1000,'unixepoch','localtime'))
        """ + source + " AND kind='visit'", args).fetchone()
    menus = [list(row) for row in db.execute("SELECT kind,tag,COUNT(*)" + source + """
        AND kind IN ('menu','filter')
        GROUP BY kind,tag ORDER BY COUNT(*) DESC,kind,tag LIMIT 20""", args)]
    if cards is None:
        # Older summary clients expect a total across all sources.
        count = db.execute("SELECT COUNT(*) FROM events WHERE client=?", (client,)).fetchone()[0]
    else:
        count = db.execute("SELECT COUNT(*)" + source, args).fetchone()[0]
    return {"rows": rows, "sessions": sessions, "days": days, "menus": menus, "count": count}


def export_page(db, client, after):
    page = [dict(row) for row in db.execute(
        "SELECT seq," + ",".join(FIELDS) + " FROM events "
        "WHERE client=? AND seq>? ORDER BY seq LIMIT ?", (client, after, PAGE_SIZE + 1))]
    next_cursor = page[PAGE_SIZE - 1]["seq"] if len(page) > PAGE_SIZE else 0
    return {"events": page[:PAGE_SIZE], "next": next_cursor}


def transaction(path, operation, client=None, arg=None):
    """Serialize pruning and the requested operation. Return only after a successful commit."""
    now = time.time_ns() // 1_000_000
    cutoff = now - RETENTION_MS
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA secure_delete=ON")
        if operation == "init":
            db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        if operation == "init" and db.execute(
                "INSERT OR IGNORE INTO migrations VALUES('exposures-v1')").rowcount:
            # At upgrade only the still-retained visits are available to seed these counts.
            db.execute("""INSERT OR IGNORE INTO exposures(client,article,visits)
                          SELECT client,article,count(*) FROM events
                          WHERE scope='account' AND article<>'' AND kind='visit' AND ts>=?
                          GROUP BY client,article""", (cutoff,))
            db.execute("""INSERT INTO exposures(client,article,favorite,heart_ts)
                          SELECT client,article,tag='on',ts FROM events
                          WHERE scope='account' AND article<>'' AND kind='heart'
                              AND tag IN ('on','off') AND ts>=? ORDER BY ts,seq
                          ON CONFLICT(client,article) DO UPDATE SET
                              favorite=excluded.favorite,heart_ts=excluded.heart_ts""", (cutoff,))
        if operation == "init" and arg is not None:
            # Only the complete, validated account configuration can retire an author's submissions.
            principals = [account_digest(name) for name in arg]
            if not principals:
                raise ValueError("Missing configured accounts")
            placeholders = ",".join("?" for _ in principals)
            db.execute(f"DELETE FROM feedback WHERE client NOT IN ({placeholders})", principals)
        if operation == "feedback" and client is not None:
            return save_feedback(db, client, *arg, now)
        if operation == "feedback_list" and client is not None:
            return list_feedback(db, client, *arg)
        db.execute("DELETE FROM events WHERE ts<?", (cutoff,))
        if operation in ("init", "prune"):
            return
        if client is None:
            raise ValueError("Missing account")
        if operation == "append":
            # Never keep future-dated data past the retention period.
            for event in arg:
                if event["ts"] > now:
                    event["ts"] = now
            return append(db, client, arg, cutoff)
        if operation == "summary":
            return summary(db, client, arg)
        if operation == "account_summary":
            return summary(db, client, "account", arg)
        if operation == "export":
            return export_page(db, client, arg)
        if operation == "erase":
            db.execute("DELETE FROM events WHERE client=?", (client,))
            db.execute("DELETE FROM exposures WHERE client=?", (client,))
            db.execute("DELETE FROM feed_mix WHERE client=?", (client,))
            db.execute("UPDATE feed_plans SET library='', ranking='[]', due=0, updated=0 WHERE client=?",
                       (client,))
            return {"ok": True}
        raise ValueError("Unknown operation")
