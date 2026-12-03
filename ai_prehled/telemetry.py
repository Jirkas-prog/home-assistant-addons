"""Read the OmniRoute accounting ledger and keep an independent local history."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import math
import json
import sqlite3
import model_quotas

PRAGUE = ZoneInfo("Europe/Prague")
MODES = {"agent", "text", "unknown"}
SPAN = {"day", "week", "month", "year", "all"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (
 source_id INTEGER NOT NULL, stamp TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
 account TEXT NOT NULL, session TEXT, mode TEXT NOT NULL, tin INTEGER, tout INTEGER,
 ok INTEGER NOT NULL, localday TEXT NOT NULL, hour TEXT NOT NULL,
 PRIMARY KEY(source_id,stamp));
CREATE INDEX IF NOT EXISTS fact_date ON facts(localday);
CREATE INDEX IF NOT EXISTS fact_stamp ON facts(stamp);
CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY,provider TEXT,name TEXT,active INTEGER);
CREATE TABLE IF NOT EXISTS limits_live (account TEXT,kind TEXT,pct REAL,reset TEXT,observed TEXT,
 used_count REAL,total_count REAL,PRIMARY KEY(account,kind));
CREATE TABLE IF NOT EXISTS caps (provider TEXT,model TEXT,tools INTEGER,
 PRIMARY KEY(provider,model));
CREATE TABLE IF NOT EXISTS switches (session TEXT,stamp TEXT,mode TEXT,PRIMARY KEY(session,stamp));
CREATE INDEX IF NOT EXISTS fact_session ON facts(session);
CREATE TABLE IF NOT EXISTS catalog (id TEXT PRIMARY KEY,name TEXT,tools INTEGER);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY,v TEXT);
"""
def parse_stamp(value):
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")

def meta(db, key, default=""):
    row = db.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
    return row[0] if row else default

def remember(db, key, value):
    db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key,str(value)))

def open_local(path):
    db = sqlite3.connect(path, timeout=6)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=6000")
    return db

def init(path):
    with closing(open_local(path)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        db.executescript(model_quotas.SCHEMA)
        columns = {row["name"] for row in db.execute("PRAGMA table_info(limits_live)")}
        for column in ("used_count", "total_count"):
            if column not in columns:
                db.execute(f"ALTER TABLE limits_live ADD COLUMN {column} REAL")

def read_switches(db, journal):
    try:
        f=journal.open("rb")
    except FileNotFoundError:
        return
    with f:
        pos=int(meta(db,"offset","0"))
        if journal.stat().st_size < pos:
            pos=0
        f.seek(pos)
        for raw in f:
            if not raw.endswith(b"\n"): break
            pos+=len(raw)
            fields=raw.decode("utf-8",errors="replace").strip().split("\t")
            if len(fields)!=3: continue
            stamp,session,mode=fields
            if mode not in MODES or len(session)>120: continue
            try: stamp=iso(parse_stamp(stamp))
            except ValueError: continue
            db.execute("INSERT OR IGNORE INTO switches VALUES (?,?,?)",(session,stamp,mode))
        remember(db,"offset",pos)

def source_uri(path):
    return path.resolve().as_uri() + "?mode=ro"

def used_percentage(remaining):
    if isinstance(remaining, (int, float)) and 0 <= remaining <= 100:
        return 100 - remaining
    return None

def sync_limits(src, db):
    snapshots = src.execute("""WITH ranked AS (
        SELECT connection_id,window_key,remaining_percentage,next_reset_at,created_at,raw_data,
          row_number() OVER (PARTITION BY connection_id,window_key ORDER BY created_at DESC,id DESC) AS rn
        FROM quota_snapshots WHERE window_key != 'credits')
      SELECT connection_id,window_key,remaining_percentage,next_reset_at,created_at,
        CASE WHEN json_valid(raw_data) THEN json_extract(raw_data,'$.fractionReported') END,
        CASE WHEN json_valid(raw_data) THEN json_extract(raw_data,'$.retired') END
      FROM ranked WHERE rn=1""")
    readings = {}
    retired = {}
    for account, kind, remaining, reset, observed, reported, removed in snapshots:
        key = (account, kind)
        if removed:
            retired[key] = model_quotas.timestamp(observed)
            continue
        pct = None if reported == 0 else used_percentage(remaining)
        readings[key] = (pct, reset, observed, None, None)

    # The per-account cache also carries the counts omitted from historical snapshots.
    # Project only quota fields. Other key_value namespaces can contain unrelated data.
    cached = src.execute("""SELECT c.id,q.key,json_extract(q.value,'$.remainingPercentage'),
          json_extract(q.value,'$.fractionReported'),json_extract(q.value,'$.resetAt'),
          json_extract(k.value,'$.fetchedAt'),
          CASE WHEN q.key='ai_credits' THEN json_extract(q.value,'$.creditsUsed')
               ELSE json_extract(q.value,'$.used') END,
          CASE WHEN q.key!='ai_credits' THEN json_extract(q.value,'$.total') END
        FROM provider_connections c JOIN key_value k ON k.key=c.id AND k.namespace='providerLimitsCache'
        JOIN json_each(CASE WHEN json_valid(k.value) THEN k.value END,'$.quotas') q
        WHERE q.type='object' AND (
          (c.provider='github' AND q.key IN ('chat','completions','ai_credits')) OR
          (c.provider='openrouter' AND q.key IN ('free_daily','free_rpm')) OR
          (c.provider='cloudflare-ai' AND q.key IN ('neurons','daily_neurons','neurons_daily','neurons_per_day')))""")
    for account, kind, remaining, reported, reset, observed, used, total in cached:
        try:
            timestamp = parse_stamp(observed)
        except ValueError:
            continue
        key = (account, kind)
        if key in retired and (retired[key] is None or timestamp <= retired[key]):
            continue
        pct = None if reported == 0 else used_percentage(remaining)
        latest = readings.get(key)
        if latest and model_quotas.timestamp(latest[2]) and timestamp <= model_quotas.timestamp(latest[2]) and (pct, reset) != latest[:2]:
            continue
        used = used if isinstance(used, (int, float)) and math.isfinite(used) and used >= 0 else None
        total = model_quotas.number(total)
        readings[key] = (pct, reset, observed, used, total)
    db.execute("DELETE FROM limits_live")
    db.executemany("INSERT INTO limits_live (account,kind,pct,reset,observed,used_count,total_count) VALUES (?,?,?,?,?,?,?)",
                   ((*key, *reading) for key, reading in readings.items()))
    for account, model, used, limit, reset, seen in src.execute("""SELECT connection_id,model,
            tokens_used,token_limit,window_reset,updated_at FROM provider_quota_state WHERE token_limit>0"""):
        if model_quotas.number(used) is not None and model_quotas.number(limit) and isinstance(model,str) and model:
            db.execute("""INSERT OR IGNORE INTO limits_live
                (account,kind,pct,reset,observed,used_count,total_count) VALUES (?,?,?,?,?,?,?)""",
                       (account, "tokens/" + model, min(100,100*used/limit), model_quotas.iso(model_quotas.timestamp(reset)),
                        seen, used, limit))

def sync(store, source, journal, now=None):
    now=now or datetime.now(timezone.utc)
    src=sqlite3.connect(source,uri=True,timeout=4)
    src.row_factory=sqlite3.Row
    db=open_local(store)
    try:
        src.execute("PRAGMA query_only=ON")
        src.execute("BEGIN")
        db.execute("BEGIN IMMEDIATE")
        read_switches(db,journal)
        try:
            with journal.with_name("usage-catalog.json").open(encoding="utf-8-sig") as file:
                catalog=json.load(file)
            if isinstance(catalog,list):
                clean=[(r["id"],r["name"],r.get("tools")) for r in catalog if isinstance(r,dict)
                       and isinstance(r.get("id"),str) and isinstance(r.get("name"),str)
                       and (r.get("tools") is None or type(r["tools"]) is bool)]
                db.execute("DELETE FROM catalog")
                db.executemany("INSERT OR REPLACE INTO catalog VALUES (?,?,?)",clean)
        except (FileNotFoundError,ValueError):
            pass
        # Re-read a bounded overlap in case OmniRoute finalises accounting after the response.
        cutoff=meta(db,"lastStamp")
        if cutoff:
            cutoff=iso(parse_stamp(cutoff)-timedelta(days=1))
        rows=src.execute("""SELECT u.id,u.timestamp,u.provider,u.model,u.connection_id,
            a.client_session_id,u.tokens_input,u.tokens_output,u.success FROM usage_history u
            LEFT JOIN agent_sessions a ON a.id=u.agent_session_id
            WHERE u.timestamp>=? ORDER BY u.timestamp,u.id""",(cutoff,))
        newest=meta(db,"lastStamp")
        for r in rows:
            tick=parse_stamp(r["timestamp"])
            when=iso(tick)
            local=tick.astimezone(PRAGUE)
            session=r["client_session_id"]
            found=db.execute("""SELECT mode FROM switches WHERE session=? AND stamp<=?
                ORDER BY stamp DESC LIMIT 1""",(session,when)).fetchone() if session else None
            mode=found[0] if found else "unknown"
            source_id=int(r["id"])
            db.execute("""INSERT INTO facts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
              ON CONFLICT(source_id,stamp) DO UPDATE SET tin=excluded.tin,tout=excluded.tout,
              ok=excluded.ok,mode=CASE WHEN excluded.mode='unknown' THEN facts.mode ELSE excluded.mode END""",
              (source_id,when,r["provider"] or "?",r["model"] or "?",r["connection_id"] or "",
               session,mode,r["tokens_input"],r["tokens_output"],int(bool(r["success"])),
               local.date().isoformat(),local.strftime("%Y-%m-%d %H %z")))
            newest=max(newest,when)
        db.execute("DELETE FROM accounts")
        db.executemany("INSERT INTO accounts VALUES (?,?,?,?)",src.execute(
            "SELECT id,provider,COALESCE(NULLIF(name,''),provider),is_active FROM provider_connections"))
        sync_limits(src, db)
        model_quotas.sync_source(src, db)
        db.execute("DELETE FROM caps")
        db.executemany("INSERT OR REPLACE INTO caps VALUES (?,?,?)",src.execute(
            "SELECT provider,model_id,tool_call FROM model_capabilities WHERE tool_call IN (0,1)"))
        remember(db,"lastStamp",newest)
        remember(db,"updated",iso(now))
        db.commit()
    finally:
        db.close()
        src.close()

def period_bounds(now):
    today=now.astimezone(PRAGUE).date()
    return dict(day=today.isoformat(),week=(today-timedelta(days=today.weekday())).isoformat(),
                month=today.replace(day=1).isoformat(),year=today.replace(month=1,day=1).isoformat(),all="")

def chart_buckets(span,rows,first,now):
    if not first or not rows:
        return []
    records={r["period"]:r for r in rows}
    today=now.astimezone(PRAGUE)
    start=parse_stamp(first).astimezone(PRAGUE)
    keys=[]
    if span=="day":
        cursor=max(start,today.replace(hour=0,minute=0,second=0,microsecond=0))
        cursor=cursor.astimezone(timezone.utc).replace(minute=0,second=0,microsecond=0)
        while cursor<=now:
            keys.append(cursor.astimezone(PRAGUE).strftime("%Y-%m-%d %H %z"))
            cursor+=timedelta(hours=1)
    elif span in {"week","month"}:
        cursor=max(start.date().isoformat(),period_bounds(now)[span])
        date=datetime.fromisoformat(cursor).date()
        while date<=today.date():
            keys.append(date.isoformat())
            date+=timedelta(days=1)
    else:
        cursor=start.date().replace(day=1)
        if span=="year":
            cursor=max(cursor,today.date().replace(day=1,month=1))
        while cursor<=today.date():
            keys.append(cursor.strftime("%Y-%m"))
            cursor=(cursor.replace(day=28)+timedelta(days=4)).replace(day=1)
    return [records.get(k,{"period":k,"input":0,"output":0,"requests":0,"errors":0,"incomplete":0}) for k in keys]

SUMS="""COALESCE(SUM(tin),0) AS input, COALESCE(SUM(tout),0) AS output, COUNT(*) AS requests,
 SUM(CASE WHEN ok=0 THEN 1 ELSE 0 END) AS errors,
 SUM(CASE WHEN tin IS NULL OR tout IS NULL THEN 1 ELSE 0 END) AS incomplete"""

def dashboard(store, span="week", mode="all", account="", page=0, now=None, asof="", project_options=None):
    if span not in SPAN or mode not in MODES|{"all"} or page<0 or page>1000000:
        raise ValueError("Invalid filter")
    now=now or datetime.now(timezone.utc)
    quota_now=now
    if asof:
        day=datetime.strptime(asof,"%Y-%m-%d").date()
        if day.isoformat()!=asof or day>now.astimezone(PRAGUE).date():
            raise ValueError("Invalid date")
        end=datetime.combine(day+timedelta(days=1),datetime.min.time(),PRAGUE)-timedelta(microseconds=1)
        now=min(now,end)
    bounds=period_bounds(now)
    db=open_local(store)
    try:
        db.execute("BEGIN")
        sql="WHERE localday<=?"
        args=[bounds["day"]]
        if mode!="all":
            sql+=" AND mode=?"; args.append(mode)
        if account:
            sql+=" AND account=?"; args.append(account)
        def select(query, params):
            return [dict(row) for row in db.execute(query,params)]
        totals={k:select(f"SELECT {SUMS} FROM facts {sql} AND localday>=?",args+[date])[0] for k,date in bounds.items()}
        selected=sql+" AND localday>=?"
        params=args+[bounds[span]]
        bucket={"day":"hour","week":"localday","month":"localday","year":"substr(localday,1,7)","all":"substr(localday,1,7)"}[span]
        series=select(f"SELECT {bucket} AS period, {SUMS} FROM facts {selected} GROUP BY 1 ORDER BY 1",params)
        models=select(f"""SELECT f.provider,f.model,f.mode,c.tools,{SUMS}
             FROM facts f LEFT JOIN caps c ON c.provider=f.provider AND c.model=f.model
             {selected} GROUP BY f.provider,f.model,f.mode ORDER BY input+0 DESC""",params)
        models.sort(key=lambda r:r["input"]+r["output"],reverse=True)
        accounts=select("SELECT * FROM accounts ORDER BY provider,name",[])
        usage={r["account"]:r for r in select(f"SELECT account,{SUMS} FROM facts {selected} GROUP BY account",params)}
        quotas=defaultdict(list)
        for row in select("SELECT * FROM limits_live ORDER BY kind",[]):
            quotas[row["account"]].append(row)
        for a in accounts:
            a["quota"]=quotas[a["id"]]
            for q in a["quota"]:
                if a["provider"]=="openrouter" and q["kind"] in {"free_daily","free_rpm"}:
                    q["source"]="local_usage"
            a["usage"]=usage.get(a["id"],{"input":0,"output":0,"requests":0})
        recent=select(f"""SELECT stamp,provider,model,mode,tin,tout,ok FROM facts {selected}
             ORDER BY stamp DESC,source_id DESC LIMIT 25 OFFSET ?""",params+[25*page])
        first=db.execute("SELECT min(stamp) FROM facts").fetchone()[0]
        series=chart_buckets(span,series,first,now)
        catalog=select("SELECT id,name,tools FROM catalog ORDER BY name",[])
        if project_options:
            project_options(accounts,now=quota_now)
        quota_catalog=model_quotas.report(db,accounts,catalog,quota_now)
        return dict(updated=meta(db,"updated"),first=first,timezone="Europe/Prague",totals=totals,series=series,catalog=catalog,
                    accounts=accounts,models=models,recent=recent,page=page,span=span,model_quotas=quota_catalog)
    finally:
        db.close()
