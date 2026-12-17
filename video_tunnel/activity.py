"""One hour of per-computer encoding activity, recorded by the Immich router."""
import hmac
import json
import math
import re
from collections import deque
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import PurePosixPath, PureWindowsPath

WINDOWS = (1, 5, 10, 30, 60)
MIN_ETA_MEDIA_SECONDS = 1.0
DB = "activity.sqlite3"
WAIT_HEARTBEAT = 5
WAIT_EXPIRY = 20
OFFLINE_TTL = 15.0
FAILURE_DETAILS = frozenset({
    "ConnectionLost", "Timeout", "Refused", "Authentication", "Capacity", "VaapiDevice",
    "UnsupportedFormat", "FilterFailed", "InvalidInput", "InputOutput", "OutOfMemory",
    "EncoderInit", "EncoderFailed", "InvalidOutput", "NoDiagnostic", "TransferStalled",
})
# A newly installed router creates the database lazily on its first conversion.
# Remember its directory identity so a temporary disappearance is not an idle report.
_observed = {}
SCHEMA = """
CREATE TABLE IF NOT EXISTS peers (id TEXT PRIMARY KEY, since REAL NOT NULL);
CREATE TABLE IF NOT EXISTS offline_peers (pairing BLOB PRIMARY KEY, seen REAL NOT NULL, tick REAL NOT NULL);
CREATE TABLE IF NOT EXISTS running (
 id TEXT PRIMARY KEY, peer TEXT NOT NULL, name TEXT NOT NULL, duration REAL,
 position REAL NOT NULL, seen REAL NOT NULL);
CREATE TABLE IF NOT EXISTS waiting (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, started REAL NOT NULL, seen REAL NOT NULL,
 reason TEXT NOT NULL, peer TEXT, failures TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS work (peer TEXT, start REAL, end REAL, media REAL, completed INTEGER);
CREATE INDEX IF NOT EXISTS work_end ON work(end);
CREATE INDEX IF NOT EXISTS work_done_end ON work(end) WHERE completed=1;
CREATE TABLE IF NOT EXISTS timing (id TEXT PRIMARY KEY, started REAL, eta REAL, advanced REAL);
CREATE TABLE IF NOT EXISTS handoff (id TEXT PRIMARY KEY, reason TEXT, seen REAL, offered REAL);
CREATE TABLE IF NOT EXISTS skip_control (id TEXT PRIMARY KEY, requested INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS history (
 id INTEGER PRIMARY KEY, name TEXT, engine TEXT, peer TEXT, ended REAL, elapsed REAL,
 input_bytes INTEGER, output_bytes INTEGER, result TEXT, attempts TEXT);
CREATE TABLE IF NOT EXISTS source_paths (id TEXT PRIMARY KEY, path TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS remove_running_path AFTER DELETE ON running
 BEGIN DELETE FROM source_paths WHERE id=OLD.id; END;
CREATE TRIGGER IF NOT EXISTS remove_history_path AFTER DELETE ON history
 BEGIN DELETE FROM source_paths WHERE id='history:'||OLD.id; END;
"""


def _offline(folder, peer, action):
    """Best-effort negative cache shared by the routers of one installation."""
    try:
        key, address, secret = peer["id"], peer["address"], peer["secret"]
        if not all(isinstance(s, str) and s for s in (key, address, secret)):
            return 0.0
        pairing = hmac.digest(secret.encode(), json.dumps([key, address]).encode(), "sha256")
        path = folder / DB
        if path.is_symlink() or (action != "mark" and not path.is_file()):
            return 0.0
        mode = {"read": "ro", "clear": "rw", "mark": "rwc"}[action]
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True, timeout=.02)) as db, db:
            if action == "clear":
                db.execute("DELETE FROM offline_peers WHERE pairing=?", (pairing,))
                return 0.0
            now, tick = time.time(), time.monotonic()
            if not (math.isfinite(now) and math.isfinite(tick)):
                return 0.0
            if action == "mark":
                db.executescript(SCHEMA)
                db.execute("DELETE FROM offline_peers WHERE seen <= ? OR seen > ?", (now - OFFLINE_TTL, now))
                db.execute("INSERT OR REPLACE INTO offline_peers VALUES (?,?,?)", (pairing, now, tick))
            else:
                row = db.execute("SELECT seen,tick FROM offline_peers WHERE pairing=?", (pairing,)).fetchone()
                if row:
                    # Ignore entries surviving a clock jump, suspend or reboot.
                    wall_age, age = now - row[0], tick - row[1]
                    if min(wall_age, age) >= 0 and abs(wall_age - age) <= 1:
                        return max(0.0, OFFLINE_TTL - max(wall_age, age))
    except (OSError, sqlite3.Error, TypeError, KeyError, ValueError, OverflowError):
        pass  # An uncertain reading must never suppress a connection attempt.
    return 0.0


def offline_seconds(folder, peer):
    """Seconds until the next probe, or zero when no recent failure is known."""
    return _offline(folder, peer, "read")


def mark_offline(folder, peer):
    _offline(folder, peer, "mark")


def clear_offline(folder, peer):
    _offline(folder, peer, "clear")


def save_result(folder, source, engine, peer, started, input_bytes, output_bytes, result, attempts, source_path=None):
    try:
        with closing(sqlite3.connect(folder / DB, timeout=1)) as db:
            db.executescript(SCHEMA)
            with db:
                row = db.execute("INSERT INTO history VALUES (NULL,?,?,?,?,?,?,?,?,?)", (
                    source[:200], engine, peer, time.time(), max(0, time.monotonic() - started),
                    input_bytes, output_bytes, result, json.dumps(clean_attempts(attempts))))
                if source_path:
                    db.execute("INSERT INTO source_paths VALUES (?,?)", (f"history:{row.lastrowid}",source_path))
                db.execute("DELETE FROM history WHERE id <= (SELECT max(id) - 200 FROM history)")
    except (OSError, sqlite3.Error):
        pass


def history_attempts(raw):
    try:
        value = json.loads(raw)
    except (TypeError, ValueError, RecursionError):
        return []
    return clean_attempts(value)


def clean_attempts(attempts):
    """Keep bounded diagnostic codes only, never peer options, paths or stderr."""
    if not isinstance(attempts, (list, tuple)):
        return []
    out = []
    for item in attempts[-32:]:
        if not isinstance(item, dict):
            continue
        entry = {}
        key, name, reason = item.get("id"), item.get("name"), item.get("reason")
        if key is not None:
            if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9_@-]{1,64}", key):
                continue
            entry["id"] = key
        if isinstance(name, str) and name.isprintable():
            entry["name"] = name[:64]
        if isinstance(reason, str) and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,47}|EncoderExit:-?\d{1,10}", reason):
            entry["reason"] = reason
        detail, tries = item.get("detail"), item.get("tries")
        if isinstance(detail, str) and detail in FAILURE_DETAILS:
            entry["detail"] = detail
        if type(tries) is int and 1 <= tries <= 2:
            entry["tries"] = tries
        if entry:
            out.append(entry)
    return out


class Waiting:
    """A router that has no encoder yet. Never contributes to speed or occupancy."""
    def __init__(self, folder, name):
        self.path = folder / DB
        self.name = name[:200]
        self.id = uuid.uuid4().hex
        self.started = self.last = self.db = None

    def give_priority(self):
        """Allow the stalled router one check before fresh work takes the last slot."""
        now = time.time()
        try:
            if self.path.is_symlink() or not self.path.is_file():
                return False
            with closing(sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw", uri=True, timeout=.1)) as db:
                # Older databases have no requests. A stale router cannot reserve a slot.
                with db:
                    row = db.execute("""SELECT h.id,h.offered FROM handoff h JOIN running r USING(id)
                        WHERE h.seen BETWEEN ? AND ? AND r.seen BETWEEN ? AND ?
                        ORDER BY h.offered IS NOT NULL,h.offered,h.id LIMIT 1""", (now-40,now+1,now-40,now+1)).fetchone()
                    if not row:
                        return False
                    job, offered = row
                    if offered is None or now-offered >= 300:
                        return bool(db.execute("UPDATE handoff SET offered=? WHERE id=? AND offered IS ?",
                                               (now, job, offered)).rowcount)
                    return 0 <= now-offered < 20
        except (OSError, sqlite3.Error):
            return False

    def update(self, reason, failures=(), peer=None):
        now = time.time()
        if self.started is None:
            self.started = now
        try:
            data = (reason, peer, json.dumps(clean_attempts(failures)))
            if self.last and self.last[1] == data and 0 <= now-self.last[0] < WAIT_HEARTBEAT:
                return
            if self.db is None:
                if self.path.is_symlink():
                    return
                self.db = sqlite3.connect(self.path, timeout=.2)
                self.db.executescript(SCHEMA)
            with self.db:
                if self.last is None:
                    self.db.execute("DELETE FROM waiting WHERE seen < ? OR seen > ?", (now-WAIT_EXPIRY, now+1))
                self.db.execute("INSERT OR REPLACE INTO waiting VALUES (?,?,?,?,?,?,?)",
                                (self.id, self.name, self.started, now, *data))
            self.last = now, data
        except (OSError, sqlite3.Error, TypeError, ValueError):
            # A locked telemetry database cannot block normal encoder selection.
            if self.db is not None:
                self.db.close()
                self.db = None

    def clear(self):
        if self.last is None:
            return
        try:
            if self.db is None:
                if self.path.is_symlink() or not self.path.is_file():
                    return
                self.db = sqlite3.connect(self.path, timeout=.2)
            with self.db:
                self.db.execute("DELETE FROM waiting WHERE id=?", (self.id,))
            self.last = None
        except (OSError, sqlite3.Error):
            pass  # A missed cleanup expires automatically if no heartbeat follows.

    def close(self):
        self.clear()
        if self.db is not None:
            self.db.close()
            self.db = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def waiting_rows(db, now):
    try:
        rows = db.execute("""SELECT id,name,started,reason,peer,failures FROM waiting
                             WHERE seen BETWEEN ? AND ? ORDER BY started,id""", (now-WAIT_EXPIRY, now+1))
        return [dict(id=job, name=name, elapsed=max(0, now-started), reason=reason, peer=peer,
                     failures=history_attempts(failures))
                for job,name,started,reason,peer,failures in rows]
    except (sqlite3.OperationalError, TypeError):
        # An old or incompatible waiting table must not hide current conversions.
        return None


def history_rows(db, paths):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='history'").fetchone():
        return []
    rows = db.execute("SELECT id,name,engine,peer,ended,elapsed,input_bytes,output_bytes,result,attempts FROM history ORDER BY id DESC LIMIT 200")
    return [dict(name=name,source_path=paths.get(f"history:{row_id}"),engine=engine,peer=peer,ended=ended,elapsed=elapsed,input_bytes=src,
                 output_bytes=dst,result=result,attempts=history_attempts(attempts))
            for row_id,name,engine,peer,ended,elapsed,src,dst,result,attempts in rows]


def windows_path(path, mappings):
    if not path or not PurePosixPath(path).is_absolute():
        return None
    source = PurePosixPath(path)
    if ".." in source.parts:
        return None
    for root, target in mappings:
        if source.is_relative_to(root):
            parts = source.relative_to(root).parts
            if not parts or any(re.search(r'[<>:"/\\|?*\x00-\x1f]', part) or part.endswith((".", " "))
                                or PureWindowsPath(part).is_reserved() for part in parts):
                return None
            return str(target.joinpath(*parts))
    return None


def request_skip(folders, job, peer=None):
    """Only a live, explicitly controllable transfer can receive a request."""
    if not isinstance(job, str) or not re.fullmatch(r"[a-f0-9]{32}", job):
        raise ValueError("invalid")
    for folder in folders:
        path = folder / DB
        if path.is_symlink() or not path.is_file():
            continue
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=1)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='skip_control'").fetchone():
                continue
            with db:
                changed = db.execute("""UPDATE skip_control SET requested=1 WHERE id=? AND EXISTS
                    (SELECT 1 FROM running WHERE id=? AND seen>=? AND (? IS NULL OR peer=?))""",
                    (job, job, time.time()-45, peer, peer)).rowcount
                if changed:
                    return True
    return False


class Recording:
    """A monitoring failure must never change the result of encoding a video."""
    def __init__(self, folder, peer, name, duration, location=None):
        self.db = None
        self.id = uuid.uuid4().hex
        self.peer = peer
        self.at = time.time()
        self.position = 0.0
        self.duration = duration
        self.location = location
        self.last_path = None
        self.advanced = self.at
        self.pending = False
        self.points = deque([(self.at, 0.)])
        self.pruned = self.at
        try:
            self.db = sqlite3.connect(folder / DB, timeout=.5)
            self.db.executescript(SCHEMA)
            with self.db:
                self.prune(self.at)
                self.db.execute("INSERT OR IGNORE INTO peers VALUES (?,?)", (peer, self.at))
                self.db.execute("INSERT INTO running VALUES (?,?,?,?,?,?)",
                                (self.id, peer, name[:200], duration, 0, self.at))
                self.db.execute("INSERT INTO timing VALUES (?,?,NULL,?)",(self.id,self.at,self.at))
                self.db.execute("INSERT INTO skip_control(id) VALUES (?)", (self.id,))
                self.record_path()
        except (OSError, sqlite3.Error):
            self.close()

    def prune(self, now):
        self.db.execute("DELETE FROM handoff WHERE seen < ? OR seen > ?", (now-40, now+1))
        self.db.execute("DELETE FROM work WHERE end <= ?", (now - 3600,))
        self.db.execute("DELETE FROM waiting WHERE seen < ? OR seen > ?", (now-WAIT_EXPIRY, now+1))
        self.db.execute("DELETE FROM running WHERE seen < ?", (now - 120,))
        self.db.execute("DELETE FROM timing WHERE id NOT IN (SELECT id FROM running)")
        self.db.execute("DELETE FROM skip_control WHERE id NOT IN (SELECT id FROM running)")
        self.pruned = now

    def record_path(self):
        if not self.location:
            return
        path = self.location()
        if path != self.last_path:
            if path:
                self.db.execute("INSERT OR REPLACE INTO source_paths VALUES (?,?)", (self.id,path))
            else:
                self.db.execute("DELETE FROM source_paths WHERE id=?", (self.id,))
            self.last_path = path

    def skipped(self, finish=False):
        if self.db is None:
            return False
        with self.db:
            if finish:
                # Close admission atomically before committing an output or trying another encoder.
                row = self.db.execute("DELETE FROM skip_control WHERE id=? RETURNING requested", (self.id,)).fetchone()
            else:
                try:
                    row = self.db.execute("SELECT requested FROM skip_control WHERE id=?", (self.id,)).fetchone()
                except sqlite3.OperationalError as err:
                    # A busy poll can wait for the next heartbeat. The final
                    # DELETE above must still succeed before publishing output.
                    code = getattr(err, "sqlite_errorcode", None)
                    if code is not None and (code & 0xFF) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                        return False
                    raise
        return bool(row and row[0])

    def handoff(self, reason):
        if self.db is None or (not reason and not self.pending):
            return
        try:
            with self.db:
                if reason:
                    self.db.execute("""INSERT INTO handoff(id,reason,seen) VALUES(?,?,?)
                        ON CONFLICT(id) DO UPDATE SET reason=excluded.reason, seen=excluded.seen""",
                        (self.id,reason,time.time()))
                else:
                    self.db.execute("DELETE FROM handoff WHERE id=?", (self.id,))
            self.pending = bool(reason)
        except sqlite3.Error:
            pass

    def update(self, position, outcome=None):
        if self.db is None:
            return
        now = time.time()
        position = max(self.position, position)
        if position > self.position:
            self.advanced = now
        if self.pending and (position > self.position or outcome):
            self.handoff(None)
        self.points.append((now, position))
        while len(self.points) > 1 and self.points[1][0] <= now - 30:
            self.points.popleft()
        first, baseline = self.points[0]
        eta = None
        if (self.duration and self.duration > position and position - baseline >= MIN_ETA_MEDIA_SECONDS
                and now-first >= 4 and now-self.advanced < 10):
            eta = (self.duration-position)*(now-first)/(position-baseline)
        try:
            with self.db:
                if position > self.position or outcome == "done":
                    self.db.execute("INSERT INTO work VALUES (?,?,?,?,?)",
                                    (self.peer, min(now, self.at), now, position - self.position,
                                     int(outcome == "done")))
                if outcome:
                    self.db.execute("DELETE FROM skip_control WHERE id=?", (self.id,))
                    self.db.execute("DELETE FROM running WHERE id=?", (self.id,))
                    self.db.execute("DELETE FROM timing WHERE id=?", (self.id,))
                else:
                    self.record_path()
                    self.db.execute("UPDATE timing SET eta=?,advanced=? WHERE id=?", (eta,self.advanced,self.id))
                    self.db.execute("UPDATE running SET position=?,seen=? WHERE id=?",
                                    (position, now, self.id))
                if now - self.pruned > 300:
                    self.prune(now)
            self.position, self.at = position, now
        except sqlite3.Error:
            pass

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None


def activity_path(folder):
    """Return None only for a fresh installation. An unavailable known DB is a gap."""
    path = folder / DB
    owner = folder.stat()
    identity = owner.st_dev, owner.st_ino
    if path.is_symlink():
        raise OSError("Unexpected activity database link")
    if not path.is_file():
        if path.exists() or _observed.get(folder) == identity or (folder / "last.json").exists():
            raise OSError("Activity database unavailable")
        return None
    _observed[folder] = identity
    return path


def running_counts(folder, now=None):
    """Read only active peer counts, never names, history, paths or transfer IDs."""
    path = activity_path(folder)
    if path is None:
        return {}
    cutoff = (time.time() if now is None else now) - 45
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=.3)) as db:
        return dict(db.execute("SELECT peer,COUNT(*) FROM running WHERE seen >= ? GROUP BY peer", (cutoff,)))


def snapshots(folders, peers, now=None, all_videos=False, mappings=(), folder_peers=None, compact=False):
    now = time.time() if now is None else now
    result = {key: {"videos": [], "averages": [], "coverage": 0, "history": []} for key in peers}
    if all_videos and "@local" in result:
        result["@local"]["waiting"] = []
        if compact:
            result["@local"]["completedLastHour"] = 0
    totals = {key: [[0, 0.] for _ in WINDOWS] for key in peers}
    since = {}
    gaps = set()
    for folder in folders:
        try:
            path = activity_path(folder)
            if path is None:
                continue
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=.3)) as db:
                db.execute("BEGIN")
                if all_videos and "@local" in result:
                    if compact:
                        # One completion per accepted output, independent of history limits and current pairings.
                        result["@local"]["completedLastHour"] += db.execute(
                            "SELECT COUNT(*) FROM work WHERE completed=1 AND end > ? AND end <= ?",
                            (now - 3600, now)).fetchone()[0]
                    waiting = waiting_rows(db, now)
                    if waiting is None:
                        result["@local"]["waiting"] = None
                    elif result["@local"]["waiting"] is not None:
                        result["@local"]["waiting"].extend(waiting)
                for key, first in (() if compact else db.execute("SELECT id,since FROM peers")):
                    if key in result:
                        since[key] = min(since.get(key, now), first)
                paths = {}
                if not compact and db.execute("SELECT 1 FROM sqlite_master WHERE name='source_paths'").fetchone():
                    paths = dict(db.execute("SELECT id,path FROM source_paths"))
                for item in (() if compact else history_rows(db, paths)):
                    item["windows_path"] = windows_path(item["source_path"], mappings)
                    viewers = {item["peer"], *(a.get("id") for a in item["attempts"])}
                    for key in result:
                        if key == "@local" or key in viewers:
                            result[key]["history"].append(item if key in ("@local",item["peer"])
                                else dict(item,source_path=None,windows_path=None))
                timings = {}
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='timing'").fetchone():
                    timings = {job:(max(0,now-started),eta if now-advanced < 10 else None)
                               for job,started,eta,advanced in db.execute("SELECT id,started,eta,advanced FROM timing")}
                controls = {}
                holds = {}
                if all_videos and db.execute("SELECT 1 FROM sqlite_master WHERE name='handoff'").fetchone():
                    holds = dict(db.execute("SELECT id,reason FROM handoff WHERE seen BETWEEN ? AND ?",(now-40,now+1)))
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='skip_control'").fetchone():
                    controls = dict(db.execute("SELECT id,requested FROM skip_control"))
                rows = db.execute("SELECT peer,id,name,duration,position FROM running WHERE seen >= ? ORDER BY id", (now - 45,))
                for key, job, name, duration, position in rows:
                    target = "@local" if all_videos else key
                    if target in result:
                        elapsed,eta = timings.get(job,(None,None))
                        # A router already running during the update can still write
                        # an estimate based on a single introductory audio packet.
                        if position < MIN_ETA_MEDIA_SECONDS:
                            eta = None
                        result[target]["videos"].append(dict(id=job, name=name, duration=duration, position=position,
                            source_path=paths.get(job),windows_path=windows_path(paths.get(job),mappings),
                            elapsed=elapsed,eta=eta,peer=key,canSkip=job in controls,skipping=bool(controls.get(job))))
                        if job in holds:
                            result[target]["videos"][-1]["handoff"] = holds[job]
                if compact:
                    continue
                for key, start, end, media, done in db.execute(
                    "SELECT peer,start,end,media,completed FROM work WHERE end > ? AND end <= ?", (now - 3600, now)
                ):
                    if key not in result:
                        continue
                    for i, minutes in enumerate(WINDOWS):
                        cutoff = now - minutes * 60
                        if end > cutoff:
                            portion = 1 if start >= cutoff or end <= start else (end - cutoff) / (end - start)
                            totals[key][i][0] += done
                            totals[key][i][1] += media * portion
        except (OSError, sqlite3.Error):
            gaps.update(folder_peers.get(folder, result) if folder_peers is not None else result)
    for key, data in result.items():
        data["history"] = sorted(data["history"],key=lambda row:row["ended"],reverse=True)[:200 if key == "@local" else 15]
    for key, first in since.items():
        coverage = max(0., now - first)
        result[key]["coverage"] = int(coverage)
        for minutes, (done, media) in zip(WINDOWS, totals[key]):
            elapsed = min(coverage, minutes * 60)
            if elapsed > 0:
                result[key]["averages"].append(dict(minutes=minutes, per_min=60 * done / elapsed,
                                                    realtime=media / elapsed))
    # A missing plan must not erase a live transfer read from a different plan.
    return {key: row for key, row in result.items() if key not in gaps or row["videos"]}
