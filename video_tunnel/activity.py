"""One hour of per-computer encoding activity, recorded by the Immich router."""
import sqlite3
import time
import uuid
from contextlib import closing

WINDOWS = (1, 5, 10, 30, 60)
DB = "activity.sqlite3"
SCHEMA = """
CREATE TABLE IF NOT EXISTS peers (id TEXT PRIMARY KEY, since REAL NOT NULL);
CREATE TABLE IF NOT EXISTS running (
 id TEXT PRIMARY KEY, peer TEXT NOT NULL, name TEXT NOT NULL, duration REAL,
 position REAL NOT NULL, seen REAL NOT NULL);
CREATE TABLE IF NOT EXISTS work (peer TEXT, start REAL, end REAL, media REAL, completed INTEGER);
CREATE INDEX IF NOT EXISTS work_end ON work(end);
"""


class Recording:
    """A monitoring failure must never change the result of encoding a video."""
    def __init__(self, folder, peer, name, duration):
        self.db = None
        self.id = uuid.uuid4().hex
        self.peer = peer
        self.at = time.time()
        self.position = 0.0
        self.pruned = self.at
        try:
            self.db = sqlite3.connect(folder / DB, timeout=.5)
            self.db.executescript(SCHEMA)
            with self.db:
                self.prune(self.at)
                self.db.execute("INSERT OR IGNORE INTO peers VALUES (?,?)", (peer, self.at))
                self.db.execute("INSERT INTO running VALUES (?,?,?,?,?,?)",
                                (self.id, peer, name[:200], duration, 0, self.at))
        except (OSError, sqlite3.Error):
            self.close()

    def prune(self, now):
        self.db.execute("DELETE FROM work WHERE end <= ?", (now - 3600,))
        self.db.execute("DELETE FROM running WHERE seen < ?", (now - 120,))
        self.pruned = now

    def update(self, position, outcome=None):
        if self.db is None:
            return
        now = time.time()
        position = max(self.position, position)
        try:
            with self.db:
                if position > self.position or outcome == "done":
                    self.db.execute("INSERT INTO work VALUES (?,?,?,?,?)",
                                    (self.peer, min(now, self.at), now, position - self.position,
                                     int(outcome == "done")))
                if outcome:
                    self.db.execute("DELETE FROM running WHERE id=?", (self.id,))
                else:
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


def snapshots(folders, peers, now=None):
    now = time.time() if now is None else now
    result = {key: {"videos": [], "averages": [], "coverage": 0} for key in peers}
    totals = {key: [[0, 0.] for _ in WINDOWS] for key in peers}
    since = {}
    for folder in folders:
        path = folder / DB
        if not path.is_file() or path.is_symlink():
            continue
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=.3)) as db:
                db.execute("BEGIN")
                for key, first in db.execute("SELECT id,since FROM peers"):
                    if key in result:
                        since[key] = min(since.get(key, now), first)
                rows = db.execute("SELECT peer,id,name,duration,position FROM running WHERE seen >= ? ORDER BY id", (now - 45,))
                for key, job, name, duration, position in rows:
                    if key in result:
                        result[key]["videos"].append(dict(id=job, name=name, duration=duration, position=position))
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
            # Report a gap rather than a zero rate from an unreadable history.
            return {}
    for key, first in since.items():
        coverage = max(0., now - first)
        result[key]["coverage"] = int(coverage)
        for minutes, (done, media) in zip(WINDOWS, totals[key]):
            elapsed = min(coverage, minutes * 60)
            if elapsed > 0:
                result[key]["averages"].append(dict(minutes=minutes, per_min=60 * done / elapsed,
                                                    realtime=media / elapsed))
    return result
