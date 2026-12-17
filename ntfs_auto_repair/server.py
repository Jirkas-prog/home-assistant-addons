"""Ingress UI and serialized disk maintenance."""
import hashlib
import json
import logging
import os
import socket
import sqlite3
import subprocess
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path
from urllib import request
from urllib.error import URLError

from flask import Flask, abort, jsonify, request as incoming, send_from_directory
from waitress import serve

from disks import inspect_volume, inventory

DATA = Path("/data")
WEB = Path(__file__).parent / "web"
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 32768
operation = threading.Lock()
selection_lock = threading.RLock()
selection = []
restarting = False


@contextmanager
def database():
    with closing(sqlite3.connect(DATA / "repairs.db", timeout=10)) as connection, connection:
        connection.row_factory = sqlite3.Row
        yield connection


def setup():
    global selection
    with database() as db:
        db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts INTEGER, label TEXT, device TEXT, action TEXT, result TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS prefs (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    selection = json.loads((DATA / "options.json").read_text()).get("partitions", [])


def settings():
    with database() as db:
        return {"auto": True, "language": "auto"} | {key: json.loads(value) for key, value in db.execute("SELECT key,value FROM prefs")}


def identity(row):
    return row.get("by_id") or row["device"], row["uuid"].upper()


def revision(prefs):
    """Call under selection_lock. Ignore polling, hardware discovery and events."""
    snapshot = [prefs, sorted(map(identity, selection))]
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()


def check_revision():
    expected = incoming.headers.get("X-NTFS-Revision")
    if expected is not None and revision(settings()) != expected:
        abort(412)


def event(item, action, result):
    with database() as db:
        db.execute("INSERT INTO events(ts,label,device,action,result) VALUES(?,?,?,?,?)",
                   (int(time.time()), item.get("label") or item["uuid"], identity(item)[0], action, result))
        db.execute("DELETE FROM events WHERE id <= (SELECT MAX(id)-250 FROM events)")
    logging.info("%s: %s (%s)", item.get("label", ""), result, action)


def perform(row, action):
    try:
        result = inspect_volume(row, action != "check")
    except (OSError, ValueError, subprocess.SubprocessError):
        logging.exception("Disk operation failed")
        result = "check_error"
    event(row, action, result)
    return result


def watch():
    seen = set()
    while True:
        try:
            rows = inventory()
            with selection_lock:
                allowed = {identity(row) for row in selection}
            enabled = settings()["auto"] and not restarting
            current = {(identity(row), row["generation"]) for row in rows if identity(row) in allowed}
            seen.intersection_update(current if enabled else set())
            for row in rows:
                key = identity(row), row["generation"]
                if enabled and key in current and key not in seen and operation.acquire(blocking=False):
                    try:
                        with selection_lock:
                            active = not restarting and identity(row) in {identity(item) for item in selection}
                        if active and settings()["auto"]:
                            perform(row, "auto")
                            seen.add(key)
                    finally:
                        operation.release()
        except Exception:
            logging.exception("Device discovery failed")
        time.sleep(10)


def supervisor(path, data):
    req = request.Request("http://supervisor/addons/self/" + path,
                          data=json.dumps(data).encode(), method="POST",
                          headers={"Authorization": "Bearer " + os.environ["SUPERVISOR_TOKEN"],
                                   "Content-Type": "application/json"})
    with request.urlopen(req, timeout=20) as resp:
        if json.load(resp).get("result") != "ok":
            raise ValueError("Supervisor declined request")


def restart():
    global restarting
    try:
        supervisor("restart", {})
    except (URLError, OSError, ValueError):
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
    present = {identity(row) for row in rows}
    disks = [row | {"online": True, "selected": identity(row) in chosen} for row in rows]
    disks += [row | {"device": key[0], "online": False, "selected": True} for key, row in chosen.items() if key not in present]
    with database() as db:
        history = [dict(result) for result in db.execute("SELECT * FROM events ORDER BY id DESC LIMIT 250")]
    return jsonify(disks=disks, events=history, settings=prefs, revision=token,
                   restarting=restarting, busy=operation.locked())


@app.post("/api/settings")
def update_prefs():
    data = incoming.get_json()
    if not isinstance(data, dict) or type(data.get("auto")) is not bool or data.get("language") not in ("auto", "en", "cs"):
        abort(400)
    with selection_lock:
        check_revision()
        with database() as db:
            db.executemany("INSERT OR REPLACE INTO prefs VALUES(?,?)", [(k, json.dumps(data[k])) for k in ("auto", "language")])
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
            if any(key not in choices for key in keys):
                abort(409)
            if set(keys) == set(map(identity, selection)):
                return jsonify(restarting=False)
            options = [{"by_id": path, "device": path, "uuid": uuid,
                        "label": choices[(path, uuid)].get("label") or uuid} for path, uuid in keys]
            try:
                supervisor("options", {"options": {"partitions": options}})
            except (URLError, ValueError):
                logging.exception("Supervisor could not save the selected devices")
                abort(503)
            selection = options
            restarting = True
            threading.Timer(1, restart).start()
            return jsonify(restarting=True)
    finally:
        operation.release()


@app.post("/api/action")
def action():
    data = incoming.get_json()
    if not isinstance(data, dict) or data.get("action") not in ("check", "repair"):
        abort(400)
    if not operation.acquire(blocking=False):
        abort(409)
    try:
        with selection_lock:
            key = data.get("device"), data.get("uuid")
            if restarting or key not in {identity(row) for row in selection}:
                abort(409)
            row = next((row for row in inventory() if identity(row) == key), None)
            if not row:
                abort(409)
            if data["action"] == "repair" and incoming.headers.get("X-NTFS-Generation") != row["generation"]:
                abort(409)
        return jsonify(result=perform(row, data["action"]))
    finally:
        operation.release()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    setup()
    app.config["INGRESS_PEERS"] = {addr[4][0] for addr in socket.getaddrinfo("supervisor", None)}
    threading.Thread(target=watch, daemon=True).start()
    serve(app, host="0.0.0.0", port=8099, threads=6)
