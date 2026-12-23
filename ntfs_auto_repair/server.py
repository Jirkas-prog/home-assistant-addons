"""Ingress UI and serialized disk maintenance."""
import hashlib
import json
import logging
import socket
import sqlite3
import subprocess
import threading
import time
from contextlib import closing, contextmanager, nullcontext
from pathlib import Path

from flask import Flask, abort, jsonify, request as incoming, send_from_directory
from waitress import serve

import mirror
from deep import DeepChecks
from disks import inspect_volume, inventory
from startup import API_ERRORS, SUCCESS, Startup, api, connection, identity

DATA = Path("/data")
WEB = Path(__file__).parent / "web"
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 32768
operation = threading.Lock()
dispatch = threading.Lock()
poll_requested = threading.Event()
selection_lock = threading.RLock()
selection = []
restarting = False
INTERRUPTED = {"deep": "deep_interrupted", "repair_links": "links_interrupted"}
STARTED = {"deep": "deep_started", "repair_links": "links_started"}
# No metadata verdict or write in these cases. Preserve any earlier failure.
NO_VERDICT = {"in_use", "identity", "offline", "access", "dirty", "hibernated",
              "mirror_difference", "mirror_extended", "mirror_unsafe", "mirror_interrupted", "check_error"}


@contextmanager
def database():
    with closing(sqlite3.connect(DATA / "repairs.db", timeout=10)) as connection, connection:
        connection.row_factory = sqlite3.Row
        yield connection


def setup():
    global selection, startup, deep
    selection = json.loads((DATA / "options.json").read_text()).get("partitions", [])
    deep = DeepChecks()
    with database() as db:
        db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts INTEGER, label TEXT, device TEXT, action TEXT, result TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS prefs (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS mirror_auto (disk TEXT PRIMARY KEY, size INTEGER NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS mirror_guard (disk TEXT PRIMARY KEY, archive TEXT NOT NULL)")
        # Persist only a negative gate. A NULL result marks unfinished work.
        db.execute("CREATE TABLE IF NOT EXISTS deep_guard (disk TEXT PRIMARY KEY, "
                   "generation TEXT NOT NULL, action TEXT NOT NULL, result TEXT)")
        selected = {disk_key(row): row for row in selection}
        prune_grants(db, selected)
        for disk, action in db.execute("SELECT disk,action FROM deep_guard WHERE result IS NULL").fetchall():
            result = INTERRUPTED[action]
            event(selected.get(disk, {"device": "", "uuid": ""}), action, result, db=db)
            db.execute("UPDATE deep_guard SET result=? WHERE disk=?", (result, disk))
    startup = Startup(database)


def settings():
    with database() as db:
        return {"auto": True, "language": "auto"} | {key: json.loads(value) for key, value in db.execute("SELECT key,value FROM prefs")}


def prune_grants(db, selected):
    for (key,) in db.execute("SELECT disk FROM mirror_auto").fetchall():
        if key not in selected:
            db.execute("DELETE FROM mirror_auto WHERE disk=?", (key,))


def grants():
    with database() as db:
        return dict(db.execute("SELECT disk,size FROM mirror_auto"))


def revision(prefs):
    """Call under selection_lock. Ignore polling, hardware discovery and events."""
    snapshot = [prefs, sorted(map(identity, selection)), startup.config(), grants()]
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()


def check_revision():
    expected = incoming.headers.get("X-NTFS-Revision")
    if expected is not None and revision(settings()) != expected:
        abort(412)


def event(item, action, result, *, db=None):
    with database() if db is None else nullcontext(db) as db:
        db.execute("INSERT INTO events(ts,label,device,action,result) VALUES(?,?,?,?,?)",
                   (int(time.time()), item.get("label") or item["uuid"], identity(item)[0], action, result))
        db.execute("DELETE FROM events WHERE id <= (SELECT MAX(id)-250 FROM events)")
    logging.info("%s: %s (%s)", item.get("label", ""), result, action)


def disk_key(row):
    return hashlib.sha256(json.dumps(identity(row)).encode()).hexdigest()


def blocked_result(row):
    """A basic check cannot clear a failed or interrupted metadata check."""
    with database() as db:
        if db.execute("SELECT 1 FROM mirror_guard WHERE disk=?", (disk_key(row),)).fetchone():
            return "mirror_interrupted"
        saved = db.execute("SELECT result,action FROM deep_guard WHERE disk=? AND generation=?",
                           (disk_key(row), row["generation"])).fetchone()
    return (saved["result"] or INTERRUPTED[saved["action"]]) if saved else None


def finish_deep(row, action, result, previous):
    clean = result in ("deep_clean", "links_repaired")
    blocked = previous if result in NO_VERDICT else result
    try:
        with database() as db:
            event(row, action, result, db=db)
            if result == "deep_clean":
                db.execute("DELETE FROM mirror_guard WHERE disk=?", (disk_key(row),))
            if clean or not blocked:
                db.execute("DELETE FROM deep_guard WHERE disk=?", (disk_key(row),))
            else:
                db.execute("INSERT OR REPLACE INTO deep_guard VALUES(?,?,?,?)",
                           (disk_key(row), row["generation"], action, blocked))
    except sqlite3.Error:
        # A failed commit leaves the original marker for recovery after restart.
        logging.error("Could not save disk metadata result")
        clean = False
        result = deep.interrupt(action)
    startup.checks[connection(row)] = "clean" if clean else result
    startup.poll_at = 0
    poll_requested.set()


def run_deep(row, action, previous):
    try:
        try:
            result = deep.run(row, action)
            if not isinstance(result, str) or not result or result in SUCCESS:
                raise ValueError("Invalid metadata result")
        except Exception:
            # Exceptions from a checker may contain private filenames.
            logging.error("Disk metadata operation interrupted")
            result = deep.interrupt(action)
        finish_deep(row, action, result, previous)
    finally:
        operation.release()


def mirror_allowed(row):
    return (not restarting and settings()["auto"] and identity(row) in set(map(identity, selection))
            and row.get("size", 0) > 0 and grants().get(disk_key(row)) == row["size"]
            and not blocked_result(row))


def mark_mirror(row, archive):
    with selection_lock:
        if not mirror_allowed(row):
            raise ValueError("Approval expired")
        with database() as db:
            db.execute("INSERT INTO mirror_guard VALUES(?,?)", (disk_key(row), archive))


def perform(row, action):
    key = connection(row)
    startup.checks.pop(key, None)
    try:
        if action != "check" and blocked_result(row) == "mirror_interrupted":
            return "mirror_interrupted"
        result = inspect_volume(row, action != "check")
        if result == "mirror_extended" and action == "auto" and mirror_allowed(row):
            result = mirror.recover(row, DATA, lambda archive: mark_mirror(row, archive))
            if result == "mirror_restored":
                with database() as db:
                    db.execute("DELETE FROM mirror_guard WHERE disk=?", (disk_key(row),))
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError):
        logging.exception("Disk operation failed")
        result = blocked_result(row) or "check_error"
    event(row, action, result)
    startup.checks[key] = blocked_result(row) or result
    return result


def scan():
    rows = inventory()
    with selection_lock:
        allowed = {identity(row) for row in selection}
    enabled = settings()["auto"] and not restarting
    current = {connection(row) for row in rows if identity(row) in allowed}
    for key in list(startup.checks):
        if not enabled or key not in current:
            startup.checks.pop(key, None)
    if enabled:
        for row in rows:
            key = connection(row)
            if key in current and key not in startup.checks and settings()["auto"]:
                blocked = blocked_result(row)
                if blocked:
                    startup.checks[key] = blocked
                    if blocked == "mirror_interrupted":
                        event(row, "auto", blocked)
                else:
                    perform(row, "auto")


def watch():
    while True:
        try:
            with operation:
                if not restarting:
                    scan()
                    with dispatch:
                        startup.poll(settings()["auto"], set(map(identity, selection)), inventory)
        except Exception:
            logging.exception("Device discovery or startup failed")
        poll_requested.wait(10)
        poll_requested.clear()


def supervisor(path, data):
    return api("addons/self/" + path, data)


def restart():
    global restarting
    try:
        supervisor("restart", {})
    except API_ERRORS:
        logging.exception("Restart request failed")
        restarting = False


@app.before_request
def restrict_ingress():
    # Ingress is the only supported transport. No host ports are published.
    if incoming.remote_addr not in app.config["INGRESS_PEERS"]:
        abort(403)
    if incoming.method == "POST" and (not incoming.is_json or incoming.headers.get("X-NTFS-UI") != "1"):
        abort(403)


@app.after_request
def response_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'"
    return response


@app.get("/")
def index():
    return send_from_directory(WEB, "index.html")


@app.get("/asset/<path:file>")
def asset(file):
    return send_from_directory(WEB, file)


@app.get("/api/state")
def state():
    rows = inventory()
    with selection_lock:
        chosen = {identity(row): dict(row) for row in selection}
        prefs = settings()
        token = revision(prefs)
        approvals = grants()
        refresh_apps = startup.ui_until < time.monotonic()
        handoff = startup.snapshot()
        report = deep.snapshot()
        busy = operation.locked() or bool(report and report["running"])
        if refresh_apps:
            poll_requested.set()
    present = {identity(row) for row in rows}
    disks = [row | {"online": True, "selected": identity(row) in chosen} for row in rows]
    disks += [row | {"device": key[0], "online": False, "selected": True} for key, row in chosen.items() if key not in present]
    for row in disks:
        key = disk_key(row)
        row["mirror_auto"] = row["selected"] and key in approvals and (
            not row["online"] or approvals[key] == row.get("size"))
    with database() as db:
        history = [dict(result) for result in db.execute("SELECT * FROM events ORDER BY id DESC LIMIT 250")]
    return jsonify(disks=disks, events=history, settings=prefs, revision=token, startup=handoff,
                   deep=report, restarting=restarting, busy=busy)


@app.post("/api/settings")
def update_prefs():
    data = incoming.get_json()
    if not isinstance(data, dict) or type(data.get("auto")) is not bool or data.get("language") not in ("auto", "en", "cs"):
        abort(400)
    with dispatch, selection_lock:
        check_revision()
        if operation.locked() and data["auto"] != settings()["auto"]:
            abort(409)
        with database() as db:
            db.executemany("INSERT OR REPLACE INTO prefs VALUES(?,?)", [(k, json.dumps(data[k])) for k in ("auto", "language")])
        startup.poll_at = 0
        poll_requested.set()
    return jsonify(saved=True)


@app.post("/api/mirror")
def update_mirror():
    data = incoming.get_json()
    if (not isinstance(data, dict) or set(data) != {"device", "uuid", "enabled", "risk", "confirmation"}
            or not all(isinstance(data[k], str) and data[k] for k in ("device", "uuid"))
            or type(data["enabled"]) is not bool or data["risk"] is not data["enabled"]
            or data["confirmation"] != (data["uuid"] if data["enabled"] else "")):
        abort(400)
    if not operation.acquire(blocking=False):
        abort(409)
    try:
        with selection_lock:
            if not incoming.headers.get("X-NTFS-Revision"):
                abort(412)
            check_revision()
            key = identity(data)
            selected = [s for s in selection if identity(s) == key]
            if restarting or key != (data["device"], data["uuid"]) or len(selected) != 1:
                abort(409)
            rows = [r for r in inventory() if r["device"] == data["device"]]
            generation = incoming.headers.get("X-NTFS-Generation")
            if rows or data["enabled"] or generation:
                if (len(rows) != 1 or identity(rows[0]) != key
                        or not generation or rows[0].get("generation") != generation):
                    abort(409)
            disk = disk_key(selected[0])
            if data["enabled"]:
                row = rows[0]
                if (row.get("size", 0) <= 0 or not row["device"].startswith("/dev/disk/by-id/")
                        or blocked_result(row) or grants().get(disk) == row["size"]):
                    abort(409)
                with database() as db:
                    db.execute("INSERT OR REPLACE INTO mirror_auto VALUES(?,?)", (disk, row["size"]))
                startup.checks.pop(connection(row), None)
            else:
                with database() as db:
                    db.execute("DELETE FROM mirror_auto WHERE disk=?", (disk,))
            startup.poll_at = 0
            poll_requested.set()
        return jsonify(saved=True)
    finally:
        operation.release()


@app.post("/api/startup")
def update_startup():
    data = incoming.get_json()
    if not isinstance(data, dict) or set(data) != {"rules"}:
        abort(400)
    with dispatch, selection_lock:
        if restarting:
            abort(409)
        if not incoming.headers.get("X-NTFS-Revision"):
            abort(412)
        check_revision()
        try:
            startup.configure(data["rules"], set(map(identity, selection)))
        except ValueError:
            abort(400)
        except LookupError:
            abort(409)
    poll_requested.set()
    return jsonify(saved=True)


@app.post("/api/selection")
def update_selection():
    global selection, restarting
    wanted = incoming.get_json()
    if not isinstance(wanted, list) or not all(isinstance(pair, list) and len(pair) == 2 and all(isinstance(v, str) for v in pair) for pair in wanted):
        abort(400)
    if not operation.acquire(blocking=False):
        abort(409)
    try:
        with selection_lock:
            if restarting:
                abort(409)
            check_revision()
            choices = {identity(row): row for row in [*selection, *inventory()]}
            keys = sorted(set(map(tuple, wanted)))
            if any(tuple(pair) not in keys for disks in startup.rules.values() for pair in disks):
                abort(409)
            if any(key not in choices for key in keys):
                abort(409)
            if set(keys) == set(map(identity, selection)):
                return jsonify(restarting=False)
            options = [{"by_id": path, "device": path, "uuid": uuid,
                        "label": choices[(path, uuid)].get("label") or uuid} for path, uuid in keys]
            try:
                supervisor("options", {"options": {"partitions": options}})
            except API_ERRORS:
                logging.exception("Supervisor could not save the selected devices")
                abort(503)
            selection = options
            with database() as db:
                prune_grants(db, {disk_key(row) for row in selection})
            restarting = True
            threading.Timer(1, restart).start()
            return jsonify(restarting=True)
    finally:
        operation.release()


@app.post("/api/action")
def action():
    data = incoming.get_json()
    if (not isinstance(data, dict) or data.get("action") not in ("check", "repair", *STARTED)
            or not all(isinstance(data.get(k), str) for k in ("device", "uuid"))):
        abort(400)
    name = data["action"]
    if name in STARTED:
        fields = {"device", "uuid", "action"}
        if name == "repair_links":
            fields.update(("token", "confirmation", "backup"))
        if data.keys() - fields:
            abort(400)
    if not operation.acquire(blocking=False):
        abort(409)
    handed_off = False
    try:
        with selection_lock:
            key = data.get("device"), data.get("uuid")
            if restarting or key not in {identity(row) for row in selection}:
                abort(409)
            matches = [row for row in inventory() if identity(row) == key]
            if len(matches) != 1:
                abort(409)
            row = matches[0]
            generation = incoming.headers.get("X-NTFS-Generation")
            if name != "check" and (not generation or generation != row.get("generation")):
                abort(409)
            if name in ("repair", "repair_links") and blocked_result(row) == "mirror_interrupted":
                abort(409)
            if name in STARTED:
                blocked = blocked_result(row)
                if not deep.begin(row, name, data):
                    abort(409)
                for previous in list(startup.checks):
                    if previous[0] == key:
                        startup.checks.pop(previous)
                try:
                    with database() as db:
                        db.execute("INSERT OR REPLACE INTO deep_guard VALUES(?,?,?,NULL)",
                                   (disk_key(row), row["generation"], name))
                    threading.Thread(target=run_deep, args=(row, name, blocked), daemon=True).start()
                except (RuntimeError, OSError, sqlite3.Error):
                    finish_deep(row, name, deep.interrupt(name), blocked)
                    abort(503)
                handed_off = True
                return jsonify(result=STARTED[name]), 202
        return jsonify(result=perform(row, name))
    finally:
        if not handed_off:
            operation.release()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    setup()
    app.config["INGRESS_PEERS"] = {addr[4][0] for addr in socket.getaddrinfo("supervisor", None)}
    threading.Thread(target=watch, daemon=True).start()
    serve(app, host="0.0.0.0", port=8099, threads=6)
