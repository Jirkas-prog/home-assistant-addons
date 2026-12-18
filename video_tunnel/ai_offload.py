"""Per-task ML routing. The original ML services remain installed as fallback."""
from collections import Counter
import concurrent.futures
import json
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import ai_transport as wire
import computers
import queue_limit
import studio

PORT = 3003
LOCK = threading.RLock()
CAPACITY = threading.Condition(LOCK)
# Bound memory used by buffered previews separately from per-device task limits.
PREVIEW_BUDGET = 96 * 1024 * 1024
buffered_bytes = 0
CHECKS = {}
HEALTH = {}
ACTIVE = Counter()
DONE = Counter()
FAILED = Counter()
MINUTES = {}
TASKS = tuple(wire.TASKS)


def configured(slug):
    return studio.read("ai-connections", {}).get(slug)


def current_plan(slug, book):
    saved = studio.read("ai-plans", {}).get(slug)
    if saved is None:
        # A first connection explicitly opts in existing assigned devices. Newly
        # paired computers never silently join an already saved plan.
        order = computers.assigned(book["plans"].get(slug, {"order":[]}))
        saved = {k: dict(enabled=True, parallel=order, backup=[], limits={p: 1 for p in order}) for k in TASKS}
    peers = book["peers"]
    return {k: dict(enabled=v["enabled"],
                    parallel=[p for p in v["parallel"] if p in peers],
                    backup=[p for p in v["backup"] if p in peers],
                    limits={p:n for p,n in v["limits"].items() if p in peers}) for k,v in saved.items()}


def validate(plan, peers):
    if not isinstance(plan, dict) or set(plan) != set(TASKS):
        raise ValueError("aiInvalid")
    for rule in plan.values():
        if not isinstance(rule, dict) or set(rule) != {"enabled", "parallel", "backup", "limits"}:
            raise ValueError("aiInvalid")
        if type(rule["enabled"]) is not bool or not isinstance(rule["limits"], dict):
            raise ValueError("aiInvalid")
        for group in ("parallel","backup"):
            if not isinstance(rule[group], list) or not all(isinstance(p,str) and p in peers for p in rule[group]):
                raise ValueError("aiInvalid")
        ids = rule["parallel"] + rule["backup"]
        if len(set(ids)) != len(ids) or set(ids) - rule["limits"].keys():
            raise ValueError("aiInvalid")
        for key, limit in rule["limits"].items():
            if key not in peers or type(limit) is not int or not 1 <= limit <= 8:
                raise ValueError("aiInvalid")
    return plan


def save_plan(slug, plan):
    saved = studio.read("ai-plans", {})
    saved[slug] = plan
    studio.write("ai-plans", saved)


def endpoint():
    host = socket.gethostname().lower().replace("_", "-")
    if not re.fullmatch(r"[a-z0-9-]+-video-tunnel", host):
        raise ValueError("aiFailed")
    # Require a resolvable local add-on name instead of a transient container IP.
    socket.gethostbyname(host)
    return f"http://{host}:{PORT}"


def addresses(config):
    urls = config["machineLearning"]["urls"]
    if not isinstance(urls, list) or not urls or not all(isinstance(u, str) and u for u in urls):
        raise ValueError("aiInvalid")
    return urls


def verify(slug, connection, record):
    try:
        ok = addresses(queue_limit.request(slug, connection)) == record["installed"]
    except queue_limit.API_ERRORS:
        ok = None
    with LOCK:
        CHECKS[slug] = (time.monotonic(), ok)
    return ok


def write_urls(slug, connection, record, restore):
    before, after = record["original"], record["installed"]
    if restore:
        before, after = after, before
    doc = queue_limit.request(slug, connection)
    actual = addresses(doc)
    if actual == after:
        return
    if actual != before:
        raise ValueError("aiConflict")
    doc["machineLearning"]["urls"] = after
    queue_limit.request(slug, connection, "PUT", doc)
    if addresses(queue_limit.request(slug, connection)) != after:
        raise ValueError("aiFailed")


def action(core, req):
    slug, op = req.get("slug"), req["action"]
    with core.LOCK, queue_limit.LOCK:
        book = computers.registry()
        if slug not in core.targets() or slug not in book["plans"]:
            raise ValueError("aiInvalid")
        if op == "ai-plan":
            # Compare the editable values under the same lock as the write.
            # Existing clients do not include the optional precondition.
            if "previous" in req:
                previous = req["previous"]
                current = current_plan(slug, book)
                for rule in current.values():
                    rule["limits"] = {p: rule["limits"][p] for p in rule["parallel"]+rule["backup"]}
                if previous != current:
                    raise ValueError("aiConflict")
            save_plan(slug, validate(req.get("tasks"), book["peers"]))
            return {"message":"aiSaved"}
        if op not in ("ai-connect", "ai-restore"):
            raise ValueError("aiInvalid")
        if not queue_limit.writable(slug):
            raise ValueError("aiReadOnly")
        connection = studio.read("queue-connections", {}).get(slug)
        if not connection:
            raise ValueError("aiUnlinked")
        records = studio.read("ai-connections", {})
        record = records.get(slug)
        try:
            if op == "ai-connect":
                plan = current_plan(slug, book)
                if not any(r["enabled"] and any(can_run(p, k, book) for p in r["parallel"] + r["backup"])
                           for k,r in plan.items()):
                    raise ValueError("aiNoWorker")
                if not record:
                    url = endpoint()
                    original = addresses(queue_limit.request(slug, connection))
                    if any(u.rstrip("/") == url for u in original):
                        raise ValueError("aiConflict")
                    save_plan(slug, plan)
                    record = {"original":original, "installed":[url, *original]}
                    records[slug] = record
                    # Persist recovery information before changing any remote setting.
                    studio.write("ai-connections", records)
                write_urls(slug, connection, record, False)
                result = "aiConnected"
            else:
                if record:
                    write_urls(slug, connection, record, True)
                    del records[slug]
                    studio.write("ai-connections", records)
                result = "aiRestored"
        except queue_limit.API_ERRORS as exc:
            if isinstance(exc, ValueError) and str(exc) in ("aiNoWorker","aiConflict","aiInvalid"):
                raise
            raise ValueError("aiFailed") from None
        finally:
            with LOCK:
                CHECKS.pop(slug, None)
        return {"message":result}


def health(peer_id, book):
    peer = book["peers"].get(peer_id)
    entry = HEALTH.get(peer_id)
    if (not entry or not peer or entry[0] != (peer["address"], peer["secret"])
            or time.monotonic() - entry[1] > 22):
        return {"state":"offline"}
    return entry[2]


def can_run(peer_id, task, book):
    info = health(peer_id, book)
    return bool(info.get("ready") and task in info["tasks"])


def poll():
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        pending = {}
        while True:
            try:
                peers = computers.registry()["peers"]
                with LOCK:
                    for key in list(HEALTH.keys()-peers.keys()):
                        del HEALTH[key]
                    for key, (identity, owned, future) in list(pending.items()):
                        if future.done():
                            del pending[key]
                            if key in peers:
                                info = future.result()
                                # A poll can finish after the job it observed. Only
                                # keep slots not already tracked by this router.
                                if info.get("ready"):
                                    info["external"] = max(0, info["active"] - max(owned, occupied(key)))
                                HEALTH[key] = (identity, time.monotonic(), info)
                                CAPACITY.notify_all()
                    for key, peer in peers.items():
                        identity = (peer["address"],peer["secret"])
                        previous = HEALTH.get(key)
                        if key not in pending and (not previous or identity != previous[0] or time.monotonic()-previous[1] >= 5):
                            pending[key] = identity, occupied(key), pool.submit(wire.status, peer)
            except (OSError,ValueError,TypeError,KeyError):
                pass
            time.sleep(1)


def capacity(tasks, key, info):
    assigned = {task: r["limits"][key] for task, r in tasks.items()
                if r["enabled"] and (key in r["parallel"] or key in r["backup"])}
    allowed = sum(n for task, n in assigned.items() if task in info.get("tasks", ()))
    limit = min(allowed, info["limit"]) if info.get("ready") else 0
    return dict(configuredLimit=sum(assigned.values()), taskLimit=allowed, effectiveLimit=limit)


def snapshot(core, slug):
    book = computers.registry()
    if slug not in core.targets():
        raise ValueError("aiInvalid")
    record = configured(slug)
    connection = studio.read("queue-connections", {}).get(slug)
    checked = CHECKS.get(slug)
    installed = False
    if record:
        installed = (checked[1] if checked and time.monotonic()-checked[0]<30 else
                     verify(slug, connection, record) if connection else None)
    minute = int(time.monotonic() // 60)
    tasks = current_plan(slug, book)
    peers = {}
    with LOCK:
        for k,r in tasks.items():
            series = MINUTES.get((slug,k), {})
            recent = [series.get(m, 0) for m in range(minute-9,minute+1)]
            r.update(active=sum(n for (s,t,_),n in ACTIVE.items() if s==slug and t==k),
                     completed=DONE[slug,k], failed=FAILED[slug,k], series=recent,
                     perMinute=last_minute(slug,k))
        for key,peer in book["peers"].items():
            row = dict(name=peer["name"],ready=False,state="offline",active=0,limit=0,tasks=[],ms=None)
            row.update(health(key,book))
            row["byTask"] = {k: ACTIVE[slug,k,key] for k in TASKS}
            row["active"] = occupied(key) + row.pop("external",row["active"])
            row.update(capacity(tasks, key, row))
            if row["ready"]:
                row["state"] = ("busy" if row["effectiveLimit"] and row["active"] >= row["effectiveLimit"]
                                else "ready" if row["effectiveLimit"] else "unassigned")
            row["completed"] = DONE[slug,"peer",key]
            peers[key] = row
    return dict(enabled=bool(record), installed=installed, writable=queue_limit.writable(slug),
                linked=bool(connection),tasks=tasks,peers=peers)


SECONDS = {}


def last_minute(slug, task):
    sec = int(time.monotonic())
    previous = SECONDS.get((slug,task), {})
    return sum(n for t,n in previous.items() if sec-60 < t <= sec)


def track(slug, task, key):
    now = int(time.monotonic())
    DONE[slug,task] += 1
    DONE[slug,"peer",key] += 1
    for target, at, size in ((MINUTES,now//60,10),(SECONDS,now,60)):
        counts = target.setdefault((slug,task),{})
        counts[at] = counts.get(at,0) + 1
        for expired in [t for t in counts if t <= at-size]:
            del counts[expired]


def occupied(key):
    return sum(n for (_,_,p),n in ACTIVE.items() if p==key)


def reserve(slug, task, rule, book, attempted, plan=None):
    if plan is None:
        plan = current_plan(slug, book)
    with LOCK:
        for group in ("parallel","backup"):
            for key in rule[group]:
                if key in attempted or not can_run(key,task,book):
                    continue
                info = health(key,book)
                used = occupied(key) + info.get("external", info["active"])
                in_plan = sum(ACTIVE[slug,k,key] for k in TASKS)
                if (used >= info["limit"] or in_plan >= capacity(plan, key, info)["effectiveLimit"]
                        or ACTIVE[slug,task,key] >= rule["limits"][key]):
                    continue
                if group == "backup" and any(n for (s,k,p),n in ACTIVE.items()
                                             if s==slug and k==task and p in rule[group] and p!=key):
                    continue
                ACTIVE[slug,task,key] += 1
                return key
    return None


def route(slug, task, content_type, body, wait=0):
    attempted = set()
    deadline = time.monotonic() + wait
    while True:
        book = computers.registry()
        plan = current_plan(slug,book)
        rule = plan[task]
        if not rule["enabled"]:
            return None
        with CAPACITY:
            key = reserve(slug,task,rule,book,attempted,plan)
            if key is None:
                # Immich deprioritizes the entire URL on 503. Give an
                # in-flight request a chance to release its shared slot.
                left = deadline - time.monotonic()
                if left <= 0 or not any(p not in attempted and can_run(p,task,book) and occupied(p)
                                        for p in rule["parallel"] + rule["backup"]):
                    return None
                CAPACITY.wait(min(1, left))
                continue
        attempted.add(key)
        ok = False
        code = None
        try:
            code, result = wire.predict(book["peers"][key],task,content_type,body)
            if code == 200:
                ok = True
                return result
        except (ValueError, TypeError, OSError, EOFError, RecursionError):
            pass
        finally:
            with LOCK:
                ACTIVE[slug,task,key] -= 1
                if not ACTIVE[slug,task,key]:
                    del ACTIVE[slug,task,key]
                if ok:
                    track(slug,task,key)
                elif code != 429:
                    FAILED[slug,task] += 1
                    HEALTH.pop(key,None)
                CAPACITY.notify_all()


def caller(core, ip):
    for slug in studio.read("ai-connections", {}):
        if slug not in core.targets():
            continue
        try:
            if ip in socket.gethostbyname_ex(slug.replace("_","-"))[2]:
                return slug
        except OSError:
            continue
    return None


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *args):
        pass

    def reply(self,code,body=b"",mime="application/json"):
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        if self.path!="/ping" or not caller(self.server.core,self.client_address[0]):
            return self.reply(403)
        self.reply(200,b"pong","text/plain")

    def do_POST(self):
        global buffered_bytes
        slug = caller(self.server.core,self.client_address[0])
        if self.path!="/predict" or not slug:
            return self.reply(403)
        reserved = 0
        try:
            length = self.headers.get_all("Content-Length", [])
            types = self.headers.get_all("Content-Type", [])
            if ("Transfer-Encoding" in self.headers or len(length)!=1 or len(types)!=1
                    or not re.fullmatch(r"[0-9]{1,8}",length[0]) or not 0<int(length[0])<=wire.MAX_INPUT-256):
                return self.reply(400)
            # Charge a minimum per request as well, so tiny queries cannot
            # create an unbounded number of concurrent connections.
            cost = max(int(length[0]), 1024 * 1024)
            with LOCK:
                if buffered_bytes + cost <= PREVIEW_BUDGET:
                    buffered_bytes += cost
                    reserved = cost
            if not reserved:
                return self.reply(503)
            body = self.rfile.read(int(length[0]))
            if len(body)!=int(length[0]):
                return self.reply(400)
            task, kind = wire.classify(types[0], body)
            result = route(slug, task, kind, body, wait=5)
            # A non-2xx response lets Immich try its own remaining URLs.
            return self.reply(200,result) if result else self.reply(503)
        except (OSError,ValueError,TypeError,KeyError,RecursionError):
            return self.reply(503)
        finally:
            with LOCK:
                buffered_bytes -= reserved


def start(core):
    listener = ThreadingHTTPServer(("0.0.0.0", PORT),Handler)
    listener.core = core
    threading.Thread(target=poll, daemon=True).start()
    listener.serve_forever()
