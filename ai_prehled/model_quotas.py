"""Model membership and quota observations. Limits with different units stay independent."""
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
import hashlib
import json
import math
import re
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
ALIASES = {"cf": "cloudflare-ai", "cx": "codex", "gh": "github"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS quota_members (
 provider TEXT, model TEXT, account TEXT, name TEXT, tools INTEGER, free INTEGER,
 PRIMARY KEY(provider,model,account));
CREATE TABLE IF NOT EXISTS quota_synced_accounts (
 provider TEXT, account TEXT, PRIMARY KEY(provider,account));
CREATE TABLE IF NOT EXISTS quota_account_meta (
 account TEXT PRIMARY KEY, project_group TEXT, cooldown TEXT);
CREATE TABLE IF NOT EXISTS quota_model_cache (
 account TEXT, model TEXT, remaining_pct REAL, reset TEXT, observed TEXT,
 PRIMARY KEY(account,model));
"""


def number(value):
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def timestamp(value):
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)) or str(value).strip().isdigit():
            numeric = float(value)
            if not math.isfinite(numeric) or numeric <= 0:
                return None
            return datetime.fromtimestamp(numeric / 1000 if numeric >= 1e11 else numeric, timezone.utc)
        date = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return date.astimezone(timezone.utc) if date.tzinfo else date.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError, TypeError, OSError):
        return None


def iso(value):
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z") if value else None


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()[:32]


def model_id(provider, name):
    if not isinstance(name, str) or not name.strip():
        return ""
    name = name.strip()
    prefix, slash, suffix = name.partition("/")
    # Do not strip the upstream vendor from aggregator models, e.g. groq/openai/gpt-oss.
    if slash and provider == ALIASES.get(prefix):
        return suffix
    return name


def sync_source(src, db):
    """Select only model identifiers/capabilities and explicit quota fields from the source."""
    for table in ("quota_members", "quota_synced_accounts", "quota_account_meta", "quota_model_cache"):
        db.execute(f"DELETE FROM {table}")
    columns = {r[1] for r in src.execute("PRAGMA table_info(provider_connections)")}
    project = "project_id" if "project_id" in columns else "NULL"
    if "provider_specific_data" in columns:
        project = f"""CASE WHEN provider='openrouter' AND json_valid(provider_specific_data)
          THEN json_extract(provider_specific_data,'$.openrouterAccountKey') ELSE {project} END"""
    cooldown = "rate_limited_until" if "rate_limited_until" in columns else "NULL"
    for account, provider, group, reset in src.execute(f"SELECT id,provider,{project},{cooldown} FROM provider_connections"):
        group = digest(provider, group.strip()) if isinstance(group,str) and group.strip() else None
        db.execute("INSERT INTO quota_account_meta VALUES (?,?,?)", (account, group, iso(timestamp(reset))))

    # OmniRoute's current discovery is per connection, not its global capabilities registry.
    # Custom provider models are explicitly configured but their account membership is unknown.
    db.executemany("INSERT INTO quota_synced_accounts VALUES (?,?)",src.execute("""
        SELECT DISTINCT c.provider,c.id FROM provider_connections c JOIN key_value k
        ON k.namespace='syncedAvailableModels' AND k.key=c.provider||':'||c.id
        WHERE CASE WHEN json_valid(k.value) THEN json_type(k.value)='array' END"""))
    for namespace in ("syncedAvailableModels", "customModels"):
        account = "c.id" if namespace == "syncedAvailableModels" else "''"
        join = "c.provider||':'||c.id" if namespace == "syncedAvailableModels" else "c.provider"
        sql = f"""SELECT DISTINCT c.provider,{account},
           CASE WHEN m.type='text' THEN m.value WHEN m.type='object' THEN json_extract(m.value,'$.id') END,
           CASE WHEN m.type='object' THEN json_extract(m.value,'$.name') END,
           CASE WHEN m.type='object' THEN COALESCE(json_extract(m.value,'$.supportsTools'),json_extract(m.value,'$.tool_call')) END,
           CASE WHEN m.type='object' THEN json_extract(m.value,'$.isFree') END
          FROM provider_connections c JOIN key_value k ON k.namespace=? AND k.key={join}
          JOIN json_each(CASE WHEN json_valid(k.value) THEN CASE WHEN json_type(k.value)='array' THEN k.value END END) m
         WHERE m.type='text' OR (m.type='object' AND
           COALESCE(json_extract(m.value,'$.supportedInApi'),1)!=0 AND
           COALESCE(json_extract(m.value,'$.catalogOrigin'),'')!='registry')"""
        for provider, aid, key, name, tools, free in src.execute(sql, (namespace,)):
            if isinstance(key, str) and key:
                db.execute("INSERT OR REPLACE INTO quota_members VALUES (?,?,?,?,?,?)",
                           (provider, model_id(provider, key), aid, name if isinstance(name, str) else key,
                            tools if tools in (0, 1) else None, free if free in (0, 1) else None))
    # Some providers publish a separate map of exact-model quotas. Family/window buckets are
    # applied only if a model ID independently matches, never by partial string matching.
    sql = """SELECT c.id,c.provider,q.key,json_extract(q.value,'$.remainingPercentage'),
        json_extract(q.value,'$.fractionReported'),json_extract(q.value,'$.resetAt'),
        json_extract(k.value,'$.fetchedAt')
      FROM provider_connections c JOIN key_value k ON k.namespace='providerLimitsCache' AND k.key=c.id
      JOIN json_each(CASE WHEN json_valid(k.value) THEN k.value END,'$.modelQuotas') q
      WHERE q.type='object'"""
    for aid, provider, model, remaining, reported, reset, observed in src.execute(sql):
        pct = number(remaining)
        if pct is None or pct > 100 or reported == 0:
            pct = None
        db.execute("INSERT OR REPLACE INTO quota_model_cache VALUES (?,?,?,?,?)",
                   (aid, model_id(provider, model), pct, iso(timestamp(reset)), iso(timestamp(observed))))


def metric(now, *, scope, kind, unit, period, source, observed=None, reset=None, used=None,
           total=None, remaining=None, pct=None, state=None, ceiling_observed=None):
    observed, reset = timestamp(observed), timestamp(reset)
    used, total, remaining, pct = map(number, (used, total, remaining, pct))
    if pct is not None and pct > 100:
        pct = None
    if remaining is None and total is not None and used is not None:
        remaining = max(0, total - used)
    if pct is None and remaining is not None and total is not None and total > 0:
        pct = min(100, 100 * remaining / total)
    age = max(0, int((now - observed).total_seconds())) if observed else None
    state = state or ("estimated" if source in {"local_usage","local_budget"} else "measured")
    if state not in {"ceiling", "unknown"}:
        # A committed observation remains visible with its stamp after its window passes.
        if reset and now >= reset:
            state = "expired"
        elif not observed or observed > now + timedelta(minutes=5) or (pct is None and remaining is None):
            state = "unknown"
        elif age >= (60 if period == "minute" else 86400):
            state = "stale"
    return {"scope":scope,"kind":kind,"unit":unit,"period":period,"source":source,"used":used,"limit":total,
            "remaining":remaining,"remaining_pct":pct,"reset":iso(reset),"observed":iso(observed),
            "age_seconds":age,"state":state,"ceiling_observed":ceiling_observed}


def gemini_key(value):
    return re.sub(r"[^a-z0-9]", "", str(value).casefold())


def gemini_model(label, candidates):
    """A display name can name a single variant; never merge two preview or version IDs."""
    wanted = gemini_key(label)
    exact = [key for key in candidates if gemini_key(key) == wanted]
    if len(exact) == 1:
        return exact[0]
    previews = [key for key in candidates if key.endswith("-preview") and gemini_key(key[:-8]) == wanted]
    if len(previews) == 1:
        return previews[0]
    return None


def gemini_traffic(db, accounts, meta, now):
    """Local usage is an upper bound on the remainder, including a zero-count covered window."""
    project=lambda aid: meta.get(aid,(None,None))[0] or aid
    updated = db.execute("SELECT v FROM meta WHERE k='updated'").fetchone()
    available = timestamp(updated[0]) if updated else None
    fresh=available and timedelta(0)<=now-available<timedelta(minutes=5)
    window=iso(now-timedelta(seconds=60))
    today=now.astimezone(PACIFIC).date()
    start=iso(datetime.combine(today,time.min,PACIFIC))
    reset=iso(datetime.combine(today+timedelta(days=1),time.min,PACIFIC))
    first = db.execute("SELECT min(stamp) FROM facts").fetchone()[0]
    oldest={}
    for aid,key,stamp in db.execute("SELECT account,model,MIN(stamp) FROM facts WHERE provider='gemini' AND ok=1 GROUP BY account,model"):
        identity=(project(aid),model_id("gemini",key))
        oldest[identity]=min(stamp,oldest.get(identity,stamp))
    # Counts of successful requests are lower bounds on provider usage. Missing accounting
    # for failures or unassigned traffic precludes a defensible estimate for that window.
    counts=defaultdict(lambda:[0,0,0,0,0,0])
    unknown=defaultdict(lambda:[0,0])
    for aid,key,daily,minute,tokens,missing,daily_errors,minute_errors in db.execute("""
        SELECT account,model,SUM(ok=1 AND stamp>=?),SUM(ok=1 AND stamp>?),
          SUM(CASE WHEN ok=1 AND stamp>? THEN tin END),
          SUM(ok=1 AND stamp>? AND (typeof(tin)!='integer' OR tin<=0)),
          SUM(ok!=1 AND stamp>=?),SUM(ok!=1 AND stamp>?)
        FROM facts WHERE provider='gemini' AND stamp>=? AND stamp<=? GROUP BY account,model""",
        (start,window,window,window,start,window,min(start,window),iso(now))):
        key=model_id("gemini",key)
        if aid not in meta or key in {"", "?"}:
            unknown[key][0]+=daily+daily_errors
            unknown[key][1]+=minute+minute_errors
        values=counts[project(aid),key]
        for i,v in enumerate((daily,minute,tokens,missing,daily_errors,minute_errors)):
            values[i]+=v or 0
    unambiguous=len(accounts)<=1 or all(meta.get(aid,(None,None))[0] for aid in accounts)
    def estimate(group,key,kind):
        daily,minute,tokens,missing,daily_errors,minute_errors=counts[group,key]
        daily_window=kind=="rpd"
        count=daily if daily_window else minute
        begin = start if daily_window else window
        covered = first and first <= begin
        known = count > 0 or oldest.get((group,key),"~") <= begin
        index = 0 if daily_window else 1
        usable=(fresh and unambiguous and covered and known and
                not (daily_errors if daily_window else minute_errors) and
                not (unknown[key][index] or unknown["?"][index] or unknown[""][index]) and
                not (kind=="input_tpm" and missing))
        return (count if kind!="input_tpm" else tokens) if usable else None
    return estimate, iso(available), reset


def openrouter_traffic(db, meta, now, polled):
    """Reconcile the router's restartable free counters with successful local requests."""
    synced = timestamp(polled)
    start = now.astimezone(timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0)
    minute = now - timedelta(minutes=1)
    groups = defaultdict(lambda: [0,0])
    for aid, daily, recent in db.execute("""
        SELECT account,SUM(stamp>=?),SUM(stamp>?) FROM facts
        WHERE provider='openrouter' AND ok=1 AND (model LIKE '%:free' OR model='openrouter/free')
        AND stamp>=? AND stamp<=? GROUP BY account""",
        (iso(start),iso(minute),iso(min(start,minute)),iso(now))):
        group=meta.get(aid,(None,None))[0] or aid
        groups[group][0] += daily
        groups[group][1] += recent
    coverage = db.execute("SELECT MIN(stamp) FROM facts").fetchone()[0]
    def reading(q, group):
        daily = q["kind"]=="free_daily"
        begin = start if daily else minute
        used, total = q["used_count"], q["total_count"]
        pct = None if q["pct"] is None else 100-q["pct"]
        observed, reset = timestamp(q["observed"]), timestamp(q["reset"])
        state = None
        recent_poll = synced and timedelta(0)<=now-synced<timedelta(minutes=5)
        default_window = not daily or reset is None or reset==start+timedelta(days=1)
        if (total is not None and default_window and recent_poll and coverage and coverage<=iso(begin)
                and observed and start<=observed<=now and (not reset or reset>now)):
            local = groups[group][0 if daily else 1]
            if daily or observed>minute:
                # A sample may be header-corrected. Preserve a larger reported use.
                if used is not None:
                    local = max(used,local)
                elif pct is not None:
                    local = max(total*(100-pct)/100,local)
            used,pct,observed = local,None,synced
        elif used in (None,0) and pct in (None,100) and (not coverage or coverage>iso(begin)):
            # A fresh process can show zero consumption without observing the whole window.
            used,pct = None,None
            state = "ceiling" if total is not None else "unknown"
        return metric(now,scope="account",kind=q["kind"],unit="requests",period="day" if daily else "minute",
                      source="local_usage",used=used,total=total,pct=pct,observed=iso(observed),
                      reset=iso(reset),state=state)
    return reading


def report(db, accounts, catalog, now):
    from cf_allowance import cloudflare_allowance
    by_id = {a["id"]:a for a in accounts if a["active"]}
    by_provider = defaultdict(list)
    for aid, account in by_id.items():
        by_provider[account["provider"]].append(aid)
    models, limits = {}, {}
    scoped_catalog=defaultdict(set)
    paid = set()
    for provider, aid in db.execute("SELECT provider,account FROM quota_synced_accounts"):
        scoped_catalog[provider,aid] = set()
    for provider,key,aid in db.execute("SELECT provider,model,account FROM quota_members WHERE account!=''"):
        scoped_catalog[provider,aid].add(key)
    caps={(row[0],model_id(row[0],row[1])):row[2] for row in db.execute("SELECT provider,model,tools FROM caps")}
    def add(provider, key, aid, evidence, name=None, tools=None):
        if not key or provider not in by_provider or aid not in by_id or by_id[aid]["provider"] != provider:
            return
        row=models.setdefault((provider,key),{"provider":provider,"model":key,"name":key,
            "tools":caps.get((provider,key)),"accounts":{}})
        if name and name != key:
            row["name"]=name
        if row["tools"] is None and tools in (0,1):
            row["tools"]=int(tools)
        acct=row["accounts"].setdefault(aid,{"id":aid,"evidence":evidence,"limit_ids":[]})
        if evidence=="account":
            acct["evidence"]=evidence
    for provider,key,aid,name,tools,free in db.execute("SELECT * FROM quota_members ORDER BY account"):
        for candidate in ([aid] if aid else by_provider[provider]):
            known=scoped_catalog.get((provider,candidate))
            if known is None or key in known:
                if free==0:
                    paid.add((provider,key,candidate))
                add(provider,key,candidate,"account" if aid else "provider",name,tools)
    for provider,raw,aid in db.execute("SELECT DISTINCT provider,model,account FROM facts WHERE ok=1"):
        key=model_id(provider,raw)
        known=scoped_catalog.get((provider,aid))
        if key!="?" and (known is None or key in known):
            add(provider,key,aid,"account")
    for row in catalog:
        prefix, slash, key = row["id"].partition("/")
        provider=ALIASES.get(prefix,prefix)
        if not slash or provider not in by_provider:
            continue
        if (provider,row["id"]) in models or row["id"]=="openrouter/free":
            key=row["id"]
        # Exactly one router qualification removed. The rest can be an upstream vendor/model.
        for aid in by_provider[provider]:
            known=scoped_catalog.get((provider,aid))
            if known is None or key in known:
                add(provider,key,aid,"provider",row["name"],row["tools"])
    meta = {r[0]:(r[1],r[2]) for r in db.execute("SELECT * FROM quota_account_meta")}
    ceilings={}
    for aid in by_provider.get("gemini",[]):
        group=meta.get(aid,(None,None))[0] or aid
        for configured in by_id[aid].get("project_limits",[]):
            label=configured["model"]
            matching=gemini_model(label, [m for (p,m),v in models.items() if p=="gemini" and aid in v["accounts"]])
            if not matching and ("gemini",aid) in scoped_catalog:
                continue
            # Keep the verified ceiling even if the router hasn't supplied its model ID yet.
            key=matching or label
            add("gemini",key,aid,"account",label)
            for kind in ("rpm","input_tpm","rpd"):
                total=number(configured.get(kind))
                if total is None: continue
                stamp=configured["observed"]
                current=ceilings.get((group,key,kind))
                if not current or stamp>current[0] or (stamp==current[0] and total<current[1]):
                    ceilings[group,key,kind]=(stamp,total)
    model_cache={(r[0],r[1]):r[2:] for r in db.execute("SELECT account,model,remaining_pct,reset,observed FROM quota_model_cache")}
    for aid,account in by_id.items():
        for q in account.get("quota",[]):
            if q["kind"].startswith("tokens/"):
                add(account["provider"],model_id(account["provider"],q["kind"][7:]),aid,"account")

    def attach(member, identity, reading):
        ref=digest(*identity)
        previous=limits.get(ref)
        if previous is None or (reading["observed"] or "")>(previous["observed"] or ""):
            limits[ref]=reading
        elif reading["observed"]==previous["observed"]:
            # Shared scopes may arrive from multiple connections; retain a real observation
            # over an unknown and use the smaller remainder when timestamps agree.
            value, old=reading["remaining_pct"],previous["remaining_pct"]
            if value is not None and (old is None or value<old):
                limits[ref]=reading
        if ref not in member["limit_ids"]:
            member["limit_ids"].append(ref)

    gemini_accounts=[a["id"] for a in accounts if a["provider"]=="gemini"]
    estimate_gemini,polled,midnight=gemini_traffic(db,gemini_accounts,meta,now)
    free_usage = openrouter_traffic(db,meta,now,polled)
    cf={}
    for (provider,key),row in models.items():
        for aid,member in row["accounts"].items():
            a=by_id[aid]
            free=(key.endswith(":free") or key=="openrouter/free") and (provider,key,aid) not in paid
            group=meta.get(aid,(None,None))[0] or aid
            for q in a.get("quota",[]):
                kind=q["kind"]
                if kind.startswith("tokens/") and model_id(provider,kind[7:])==key:
                    attach(member,(aid,key,"tokens"),metric(now,scope="model",kind="tokens",unit="tokens",period="window",
                        source="local_budget",used=q["used_count"],total=q["total_count"],observed=q["observed"],reset=q["reset"]))
                elif provider=="openrouter" and free and kind in {"free_daily","free_rpm"}:
                    attach(member,(group,kind),free_usage(q,group))
                elif provider=="github" and kind in {"chat","ai_credits"}:
                    attach(member,(aid,kind),metric(now,scope="account",kind=kind,unit="credits" if kind=="ai_credits" else "requests",
                        period="window",source="provider",used=q["used_count"],total=q["total_count"],
                        pct=None if q["pct"] is None else 100-q["pct"],observed=q["observed"],reset=q["reset"]))
                elif provider=="cloudflare-ai" and kind in {"daily_neurons","neurons_daily","neurons_per_day","neurons"}:
                    attach(member,(aid,"daily_neurons"),metric(now,scope="account",kind="daily_neurons",unit="neurons",period="day",
                        source="provider",used=q["used_count"],total=q["total_count"],pct=None if q["pct"] is None else 100-q["pct"],
                        observed=q["observed"],reset=q["reset"]))
                elif kind==key:
                    attach(member,(aid,key,"model_quota"),metric(now,scope="model",kind="model_quota",unit="percent",period="window",
                        source="provider",pct=None if q["pct"] is None else 100-q["pct"],observed=q["observed"],reset=q["reset"]))
            if (aid,key) in model_cache:
                pct,reset,obs=model_cache[aid,key]
                ref=digest(aid,key,"model_quota")
                if ref not in limits or (timestamp(obs) and (not timestamp(limits[ref]["observed"]) or timestamp(obs)>=timestamp(limits[ref]["observed"]))):
                    attach(member,(aid,key,"model_quota"),metric(now,scope="model",kind="model_quota",unit="percent",period="window",
                        source="provider",pct=pct,observed=obs,reset=reset))
            if provider=="gemini":
                for kind,unit,period in [("rpm","requests","minute"),("input_tpm","input_tokens","minute"),("rpd","requests","day")]:
                    if (group,key,kind) not in ceilings: continue
                    observed,total=ceilings[group,key,kind]
                    used=estimate_gemini(group,key,kind) if total>0 else None
                    enough=used is not None
                    reset=midnight if period=="day" else None
                    attach(member,(group,key,kind),metric(now,scope="project",kind=kind,unit=unit,period=period,
                           source="local_usage" if enough else "configuration",state="estimated" if enough else "ceiling",
                           used=used,total=total,remaining=0 if total==0 else None,observed=polled if enough else observed,
                           reset=reset,ceiling_observed=observed))
            if provider=="cloudflare-ai":
                ref=digest(aid,"daily_neurons")
                existing=limits.get(ref,{})
                if existing.get("state")!="measured":
                    if aid not in cf:
                        cf[aid]=cloudflare_allowance(db,aid,now)
                    estimate=cf[aid]
                    next_day=datetime.combine(now.astimezone(timezone.utc).date()+timedelta(days=1),time.min,timezone.utc)
                    if estimate:
                        attach(member,(aid,"daily_neurons"),metric(now,scope="account",kind="daily_neurons",unit="neurons",period="day",
                            source="local_usage",state="estimated",used=estimate["used"],total=estimate["total"],remaining=estimate["remaining"],
                            pct=estimate["remaining_pct"],observed=polled,reset=estimate["reset"]))
                    elif not existing:
                        attach(member,(aid,"daily_neurons"),metric(now,scope="account",kind="daily_neurons",unit="neurons",period="day",
                            source="configuration",state="ceiling",total=10000,reset=iso(next_day)))
                    elif ref not in member["limit_ids"]:
                        member["limit_ids"].append(ref)
            reset=meta.get(aid,(None,None))[1]
            if reset and timestamp(reset)>now:
                attach(member,(aid,"cooldown"),metric(now,scope="account",kind="cooldown",unit="unknown",period="window",
                    source="local_budget",state="unknown",observed=polled,reset=reset))
        row["accounts"]=list(row["accounts"].values())
    return {"models":sorted(models.values(),key=lambda m:(m["provider"],m["name"].casefold(),m["model"])),"limits":limits}
