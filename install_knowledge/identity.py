"""Private, restart-safe account directory. Public names never select learning history."""
import base64
from collections import Counter
from contextlib import contextmanager, closing
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
import unicodedata

NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{32,128}")
SESSION = re.compile(r"[A-Za-z0-9_-]{43}")
ITERATIONS = 600_000
SESSION_LIFETIME = 30 * 86400
MAX_SESSIONS = 12
MAX_ACCOUNTS = 100


def display_name(value):
    if not isinstance(value, str) or len(value) > 4096:
        raise ValueError("Invalid name")
    name = unicodedata.normalize("NFKC", value).strip()
    if (not 1 <= len(name) <= 64
            or any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") for c in name)):
        raise ValueError("Invalid name")
    return name


def check_id(uid):
    if not isinstance(uid, str) or not NAME.fullmatch(uid):
        raise ValueError("Invalid account identifier")


def check_folders(folders):
    if (not isinstance(folders, list) or len(folders) > 32
            or any(not isinstance(f, str) or f == "none" or not NAME.fullmatch(f) for f in folders)
            or len(folders) != len(set(folders))):
        raise ValueError("Invalid or duplicate folder grant")
    return folders


def option_folders(raw):
    if not isinstance(raw, str):
        raise ValueError("Expected comma-separated folder names")
    folders = [name.strip() for name in raw.split(",")] if raw.strip() else []
    # Never expand a previously invalid legacy option into a new grant on migration.
    if "starter" in folders and set(folders) & {"starter-rf", "starter-world"}:
        raise ValueError("Overlapping legacy grants")
    return check_folders([] if folders == ["none"] else folders)


def decode64(value, size):
    if not isinstance(value, str) or len(value) != 4 * ((size + 2) // 3):
        raise ValueError("Invalid encoding")
    raw = base64.b64decode(value, validate=True)
    if len(raw) != size or base64.b64encode(raw).decode("ascii") != value:
        raise ValueError("Invalid encoding")
    return raw


def check_verifier(data):
    if (not isinstance(data, dict) or set(data) != {"salt", "storedKey", "serverKey", "iterations"}
            or type(data["iterations"]) is not int or data["iterations"] != ITERATIONS):
        raise ValueError("Invalid verifier")
    return decode64(data["salt"], 16), decode64(data["storedKey"], 32), decode64(data["serverKey"], 32)


def legacy_entries(options):
    entries = options.get("accounts", [])
    token = options.get("token")
    if entries == [] and isinstance(token, str) and TOKEN.fullmatch(token):
        return [{"id": "owner", "token": token, "folders": "root"}]
    return entries


def new_id():
    return "u" + secrets.token_hex(16)


def migrate(db, options):
    """Import once. Never salvage privileges by combining partly valid entries."""
    entries = legacy_entries(options)
    if not isinstance(entries, list):
        return
    entries = [e for e in entries if isinstance(e, dict)]
    links = Counter(e.get("ha_user_id") for e in entries if isinstance(e.get("ha_user_id"), str))
    candidates = {}
    for entry in entries[:MAX_ACCOUNTS]:
        raw = entry.get("id")
        try:
            name = display_name(raw)
        except ValueError:
            continue
        key = name.casefold()
        # A normalized display name that resembles a legacy ID cannot claim its history.
        uid = raw if NAME.fullmatch(raw) else new_id()
        prior = candidates.get(key)
        if prior:
            if prior[0] == key and uid != key:
                continue  # Keep a valid legacy ID ahead of a colliding display-only alias.
            if (prior[0] == key) == (uid == key):
                candidates[key] = (prior[0], prior[1], [], None)
                continue  # Ambiguous entries get no automatic access.
        ha = entry.get("ha_user_id")
        try:
            folders = option_folders(entry.get("folders", ""))
        except ValueError:
            folders, ha = [], None
        if (not isinstance(ha, str) or not re.fullmatch(r"[a-f0-9]{32}", ha)
                or links[ha] != 1):
            ha = None
        candidates[key] = uid, name, folders, ha
    for key, (uid, name, folders, ha) in candidates.items():
        db.execute("INSERT INTO readers(uid, name, lookup, folders, ha) VALUES(?, ?, ?, ?, ?)",
                   (uid, name, key, json.dumps(folders), ha))


class Directory:
    """One SQLite transaction per call. Revocation and credential changes commit together."""

    def __init__(self, path, options):
        self.path = Path(path)
        # Create with private permissions even when embedded outside the add-on.
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if self.path.is_symlink() or not self.path.is_file():
                raise ValueError("Invalid account database")
        else:
            os.close(fd)
        with self.connect(write=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.execute("""CREATE TABLE readers (
                    uid TEXT PRIMARY KEY, name TEXT NOT NULL, lookup TEXT NOT NULL UNIQUE,
                    folders TEXT NOT NULL, ha TEXT UNIQUE, revision INTEGER NOT NULL DEFAULT 1,
                    salt BLOB, stored_key BLOB, server_key BLOB)""")
                db.execute("""CREATE TABLE sessions (
                    digest BLOB NOT NULL UNIQUE, uid TEXT NOT NULL REFERENCES readers(uid) ON DELETE CASCADE,
                    expires INTEGER NOT NULL)""")
                db.execute("CREATE INDEX sessions_by_reader ON sessions(uid, expires)")
                db.execute("CREATE TABLE settings (mask BLOB NOT NULL)")
                db.execute("INSERT INTO settings VALUES(?)", (secrets.token_bytes(32),))
                migrate(db, options)
                db.execute("PRAGMA user_version = 1")
            elif version != 1:
                raise ValueError("Unsupported account database version")
            # Additive schema keeps the one-time options import and all existing IDs intact.
            db.execute("""CREATE TABLE IF NOT EXISTS studio_folders (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, lookup TEXT NOT NULL,
                parent TEXT REFERENCES studio_folders(id) ON DELETE RESTRICT,
                kind TEXT NOT NULL CHECK(kind IN ('study', 'fun')),
                revision INTEGER NOT NULL DEFAULT 1)""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS sibling_name
                          ON studio_folders(COALESCE(parent, ''), lookup)""")
            # External folder IDs always point to the original read-only source.
            # Retain a revision even after clearing its display name.
            db.execute("""CREATE TABLE IF NOT EXISTS studio_aliases (
                id TEXT PRIMARY KEY, alias TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0))""")
            db.execute("""CREATE TABLE IF NOT EXISTS studio_cards (
                folder TEXT NOT NULL REFERENCES studio_folders(id) ON DELETE RESTRICT,
                id TEXT NOT NULL, question TEXT NOT NULL, created INTEGER NOT NULL,
                document TEXT NOT NULL, PRIMARY KEY(folder, id), UNIQUE(folder, question))""")
            self._mask = db.execute("SELECT mask FROM settings").fetchone()[0]
            db.execute("DELETE FROM sessions WHERE expires<=?", (int(time.time()),))

    @contextmanager
    def connect(self, write=False):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            if write:
                db.execute("PRAGMA secure_delete=ON")
                db.execute("BEGIN IMMEDIATE")
            yield db

    def list_users(self):
        with self.connect() as db:
            rows = db.execute("SELECT uid, name, folders, salt IS NOT NULL AS ready FROM readers ORDER BY lookup")
            return [{"id": r["uid"], "name": r["name"], "folders": json.loads(r["folders"]),
                     "hasPassword": bool(r["ready"])} for r in rows]

    @property
    def grants(self):
        with self.connect() as db:
            return {uid: json.loads(folders) for uid, folders in db.execute("SELECT uid, folders FROM readers")}

    @property
    def linked(self):
        with self.connect() as db:
            return dict(db.execute("SELECT ha, uid FROM readers WHERE ha IS NOT NULL AND folders != '[]'"))

    def revision(self, uid):
        if not isinstance(uid, str) or not NAME.fullmatch(uid):
            return None
        with self.connect() as db:
            row = db.execute("SELECT revision FROM readers WHERE uid=?", (uid,)).fetchone()
            return row[0] if row else None

    def add_user(self, name, folders, verifier):
        name = display_name(name)
        grants = json.dumps(check_folders(folders))
        keys = check_verifier(verifier)
        uid = new_id()
        with self.connect(write=True) as db:
            if db.execute("SELECT 1 FROM readers WHERE lookup=?", (name.casefold(),)).fetchone():
                raise FileExistsError("Name in use")
            if db.execute("SELECT COUNT(*) FROM readers").fetchone()[0] >= MAX_ACCOUNTS:
                raise ValueError("Account limit reached")
            db.execute("""INSERT INTO readers(uid, name, lookup, folders, salt, stored_key, server_key)
                          VALUES(?, ?, ?, ?, ?, ?, ?)""", (uid, name, name.casefold(), grants, *keys))
        return uid

    def update_user(self, uid, name, folders, verifier=None):
        check_id(uid)
        name = display_name(name)
        grants = json.dumps(check_folders(folders))
        keys = check_verifier(verifier) if verifier is not None else None
        with self.connect(write=True) as db:
            if db.execute("SELECT 1 FROM readers WHERE lookup=? AND uid<>?", (name.casefold(), uid)).fetchone():
                raise FileExistsError("Name in use")
            changed = db.execute("""UPDATE readers SET name=?, lookup=?, folders=?, revision=revision+1
                                    WHERE uid=?""", (name, name.casefold(), grants, uid))
            if not changed.rowcount:
                raise KeyError("Unknown account")
            if keys:
                db.execute("UPDATE readers SET salt=?, stored_key=?, server_key=? WHERE uid=?", (*keys, uid))
            if keys or not folders:
                db.execute("DELETE FROM sessions WHERE uid=?", (uid,))

    def remove_user(self, uid):
        check_id(uid)
        with self.connect(write=True) as db:
            if not db.execute("DELETE FROM readers WHERE uid=?", (uid,)).rowcount:
                raise KeyError("Unknown account")

    def credentials(self, lookup):
        # Repeat requests must see a stable salt even for unknown or disabled readers.
        # Derive all placeholders for every request, independently of the lookup outcome.
        fake = hmac.digest(self._mask, lookup.encode("utf-8"), "sha512")
        salt = hmac.digest(self._mask, lookup.encode("utf-8"), "sha256")[:16]
        with self.connect() as db:
            row = db.execute("""SELECT uid, revision, salt, stored_key, server_key FROM readers
                                WHERE lookup=? AND salt IS NOT NULL AND folders != '[]'""",
                             (lookup,)).fetchone()
        return tuple(row) if row else (None, 0, salt, fake[:32], fake[32:])

    def issue(self, uid, revision):
        """Check the account generation in the same transaction that issues the session."""
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode("ascii")).digest()
        now = int(time.time())
        expiry = now + SESSION_LIFETIME
        with self.connect(write=True) as db:
            row = db.execute("""SELECT name FROM readers WHERE uid=? AND revision=?
                                AND salt IS NOT NULL AND folders != '[]'""", (uid, revision)).fetchone()
            if not row:
                raise PermissionError("Login failed")
            db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
            db.execute("INSERT INTO sessions VALUES(?, ?, ?)", (digest, uid, expiry))
            db.execute("""DELETE FROM sessions WHERE rowid IN
                          (SELECT rowid FROM sessions WHERE uid=? ORDER BY rowid DESC LIMIT -1 OFFSET ?)""",
                       (uid, MAX_SESSIONS))
        return {"account": uid, "name": row[0], "token": token, "expires": expiry}

    def resolve(self, token):
        if not isinstance(token, str) or not SESSION.fullmatch(token):
            return None
        digest = hashlib.sha256(token.encode("ascii")).digest()
        with self.connect() as db:
            row = db.execute("SELECT uid FROM sessions WHERE digest=? AND expires>?",
                             (digest, int(time.time()))).fetchone()
            return row[0] if row else None

    def revoke(self, token):
        if isinstance(token, str) and SESSION.fullmatch(token):
            digest = hashlib.sha256(token.encode("ascii")).digest()
            with self.connect(write=True) as db:
                db.execute("DELETE FROM sessions WHERE digest=?", (digest,))
