"""Administrator authoring in the private SQLite directory. Never write into a shared feed."""
import csv
import io
import json
import re
import secrets
import time
import unicodedata

from identity import NAME, display_name
from metadata import key, labels, metadata

IMPORT_BYTES = 2 * 1024 * 1024
MAX_BYTES = 4 * 1024 * 1024
MAX_CARDS = 1000
MAX_FOLDERS = 256
MAX_DEPTH = 16
STARTER_PARTS = ("starter-rf", "starter-world")
FIELDS = ("topic", "title", "summary", "body", "question", "answer")
CARD_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
HEADERS = {("question", "answer"), ("front", "back"), ("term", "definition"),
           ("otázka", "odpověď"), ("přední strana", "zadní strana"), ("pojem", "definice")}


class Problem(Exception):
    """Only these fixed categories and record numbers are safe to show in API responses."""
    def __init__(self, status, reason, row=None):
        super().__init__(reason)
        self.status = status
        self.body = {"error": status, "reason": reason}
        if row is not None:
            self.body["row"] = row


def compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def unique_pairs(items):
    result = {}
    for field, value in items:
        if field in result:
            raise ValueError("Duplicate JSON field")
        result[field] = value
    return result


def require(form, *fields):
    if set(form) != set(fields):
        raise Problem(400, "invalid")


def check_id(value, pattern=NAME):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise Problem(400, "invalid")
    return value


def local_folders(db):
    rows = db.execute("""SELECT f.id, f.name, f.kind, COALESCE(f.parent, '') AS parent, f.revision,
                         (SELECT COUNT(*) FROM studio_cards WHERE folder=f.id) AS count
                         FROM studio_folders f ORDER BY f.lookup""")
    return {row["id"]: dict(row, editable=True, issue="") for row in rows}


def folder_aliases(db):
    return {f: (alias, rev) for f, alias, rev in db.execute("SELECT id,alias,revision FROM studio_aliases")}


def external(folder, alias=""):
    parent = "starter" if folder in STARTER_PARTS else ""
    return {"id": folder, "name": alias or folder, "alias": alias, "parent": parent, "kind": "fun"}


def expand(grants, folders, aliases=None):
    """Expand only downward. A child grant must not disclose siblings or a private ancestor."""
    children = {}
    for item in folders.values():
        children.setdefault(item["parent"], []).append(item["id"])
    selected = {}

    def visit(folder):
        if folder in selected:
            return
        if folder == "starter":
            for part in STARTER_PARTS:
                visit(part)
            return
        if folder in folders:
            selected[folder] = {k: folders[folder][k] for k in ("id", "name", "kind", "parent")}
        else:
            alias = aliases[folder][0] if aliases and folder in aliases else ""
            selected[folder] = external(folder, alias)
        for child in children.get(folder, ()):
            visit(child)

    for folder in grants:
        visit(folder)
    for folder, item in selected.items():
        if folder in folders and item["parent"] not in selected:
            item["parent"] = ""
    return list(selected.values())


def visible(accounts, uid, *, documents=False):
    """Read the grants, hierarchy and authorized local documents from one SQLite snapshot."""
    with accounts.connect() as db:
        db.execute("BEGIN")
        row = db.execute("SELECT folders FROM readers WHERE uid=?", (uid,)).fetchone()
        if not row:
            return [], {}
        local = local_folders(db)
        allowed = expand(json.loads(row[0]), local, folder_aliases(db))
        payloads = {}
        if documents:
            total = size = 0
            for item in allowed:
                folder = item["id"]
                if folder in local:
                    total += local[folder]["count"]
                    if total > MAX_CARDS:
                        raise ValueError("Too many articles")
                    rows = db.execute("""SELECT document, created FROM studio_cards
                                         WHERE folder=? ORDER BY created DESC, rowid""", (folder,))
                    cards = [dict(json.loads(doc), createdAt=ts) for doc, ts in rows]
                    raw = compact({"version": 1, "articles": cards}).encode()
                    size += len(raw)
                    if size > 2 * MAX_BYTES:
                        raise ValueError("Library too large")
                    payloads[folder] = raw
    return allowed, payloads


def owned(folders, folder, rev=None):
    check_id(folder)
    if folder not in folders:
        raise Problem(404 if folder.startswith("ik_") else 403, "read_only")
    item = folders[folder]
    if rev is not None:
        if type(rev) is not int or rev < 1:
            raise Problem(400, "invalid")
        if rev != item["revision"]:
            raise Problem(409, "stale")
    return item


def revision(form, *, minimum=1):
    rev = form.get("revision")
    if type(rev) is not int or rev < minimum:
        raise Problem(400, "invalid")
    return rev


def folder_name(raw, *, reset=False):
    if reset and isinstance(raw, str) and not raw.strip():
        return ""
    try:
        name = display_name(raw)
    except ValueError:
        raise Problem(400, "invalid") from None
    if "/" in name or "\\" in name or name in (".", ".."):
        raise Problem(400, "invalid")
    return name


def check_siblings(uid, parent, lookup, folders, external_names, aliases):
    for f in folders.values():
        if f["id"] != uid and f["parent"] == parent and key(f["name"]) == lookup:
            raise Problem(409, "duplicate")
    for other in external_names:
        if other == uid or other in folders:
            continue
        # Reserve default names as well so that clearing an alias remains possible.
        same_level = parent == external(other)["parent"]
        if ((same_level or not parent) and key(other) == lookup
                or same_level and other in aliases and key(aliases[other][0]) == lookup):
            raise Problem(409, "duplicate")


def change_folder(accounts, form, external_names):
    op = form.get("op")
    with accounts.connect(write=True) as db:
        folders = local_folders(db)
        if op == "rename":
            require(form, "op", "id", "name", "revision")
            uid = check_id(form["id"])
            if uid in folders:
                raise Problem(403, "read_only")
            if uid not in external_names:
                raise Problem(404, "missing")
            aliases = folder_aliases(db)
            rev = revision(form, minimum=0)
            if rev != aliases.get(uid, ("", 0))[1]:
                raise Problem(409, "stale")
            alias = folder_name(form["name"], reset=True)
            if alias:
                check_siblings(uid, external(uid)["parent"], key(alias), folders, external_names, aliases)
            db.execute("""INSERT INTO studio_aliases(id,alias,revision) VALUES(?,?,?)
                          ON CONFLICT(id) DO UPDATE SET alias=excluded.alias, revision=excluded.revision""",
                       (uid, alias, rev + 1))
            return uid
        if op == "remove":
            require(form, "op", "id", "revision")
            folder = owned(folders, form["id"], revision(form))
            uid = folder["id"]
            if (folder["count"] or any(f["parent"] == uid for f in folders.values())
                    or any(uid in json.loads(r[0]) for r in db.execute("SELECT folders FROM readers"))):
                raise Problem(409, "in_use")
            db.execute("DELETE FROM studio_folders WHERE id=?", (uid,))
            return uid
        if op == "create":
            require(form, "op", "name", "parent", "kind")
            if len(folders) >= MAX_FOLDERS:
                raise Problem(409, "limit")
            uid = "ik_" + secrets.token_hex(12)
            if uid in external_names:
                raise Problem(409, "duplicate")
        elif op == "update":
            require(form, "op", "id", "revision", "name", "parent", "kind")
            uid = owned(folders, form["id"], revision(form))["id"]
        else:
            raise Problem(400, "invalid")

        name, parent, kind = folder_name(form["name"]), form["parent"], form["kind"]
        if kind not in ("study", "fun") or not isinstance(parent, str):
            raise Problem(400, "invalid")
        if parent and parent not in folders:
            raise Problem(400, "parent")
        lookup = key(name)
        check_siblings(uid, parent, lookup, folders, external_names, folder_aliases(db))

        tree = {k: f["parent"] for k, f in folders.items()}
        tree[uid] = parent
        for node in tree:
            depth = 0
            while node:
                depth += 1
                if depth > MAX_DEPTH:
                    raise Problem(400, "parent")
                node = tree[node]
        values = (name, lookup, parent or None, kind, uid)
        if op == "create":
            db.execute("INSERT INTO studio_folders(name,lookup,parent,kind,id) VALUES(?,?,?,?,?)", values)
        else:
            db.execute("""UPDATE studio_folders SET name=?, lookup=?, parent=?, kind=?,
                          revision=revision+1 WHERE id=?""", values)
            if folders[uid]["parent"] != parent:
                # Invalidate open readers that just lost inherited access, without
                # changing direct grants or disrupting other readers of the subtree.
                moved = local_folders(db)
                for reader, grants in db.execute("SELECT uid,folders FROM readers").fetchall():
                    grants = json.loads(grants)
                    before = {f["id"] for f in expand(grants, folders)}
                    after = {f["id"] for f in expand(grants, moved)}
                    if before - after:
                        db.execute("UPDATE readers SET revision=revision+1 WHERE uid=?", (reader,))
        return uid


def clip(text, limit):
    return text.encode("utf-16-le")[:limit * 2].decode("utf-16-le", "ignore").strip()


def prompts(question):
    line = " ".join(question.split())
    return {"title": clip(line, 200), "summary": line, "body": question}


def clean_card(raw, folder, validate):
    if not isinstance(raw, dict) or set(raw) - {*FIELDS, "id", "tags", "learning", "sources"}:
        raise ValueError("Unknown field")
    if "id" in raw and (not isinstance(raw["id"], str) or not CARD_ID.fullmatch(raw["id"])):
        raise ValueError("Invalid card identifier")
    card = {"id": raw.get("id") or secrets.token_hex(16)}
    for field in FIELDS:
        value = raw.get(field, "")
        if not isinstance(value, str) or any(unicodedata.category(c) in ("Cc", "Cs")
                                            and c not in "\r\n\t" for c in value):
            raise ValueError("Expected text")
        card[field] = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if folder["kind"] == "study":
        card["topic"] = card["topic"] or clip(folder["name"], 64)
        for field, value in prompts(card["question"]).items():
            card[field] = card[field] or value
    sources = raw.get("sources", [])
    if (not isinstance(sources, list) or len(sources) > 5
            or any(not isinstance(s, dict) or set(s) != {"title", "url"} for s in sources)):
        raise ValueError("Invalid sources")
    card["sources"] = sources
    labels(raw.get("tags", []), 0, 12)
    card.update(metadata(raw))
    validate(compact({"version": 1, "articles": [card]}).encode(), managed=True)
    return card


def parse_table(text, format_name):
    choices = {"csv": ",;", "tsv": "\t", "auto": "\t,;"}
    candidates = []
    for delimiter in choices[format_name]:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        try:
            rows = []
            for row in reader:
                if not row or len(row) == 1 and not row[0].strip():
                    continue
                if len(row) != 2:
                    break
                if len(rows) > MAX_CARDS:
                    raise Problem(413, "limit")
                rows.append(row)
            else:
                if rows:
                    header = tuple(key(v) for v in rows[0]) in HEADERS
                    candidates.append((header, rows))
        except csv.Error:
            continue
    recognized = [entry for entry in candidates if entry[0]]
    choices = recognized or candidates
    if len(choices) != 1:
        raise Problem(400, "invalid")
    header, rows = choices[0]
    return [{"question": q, "answer": a} for q, a in rows[int(header):]]


def parse_import(text, format_name, folder):
    if not isinstance(text, str) or format_name not in ("json", "csv", "tsv", "auto"):
        raise Problem(400, "invalid")
    if len(text.encode("utf-8")) > IMPORT_BYTES:
        raise Problem(413, "limit")
    text = text.removeprefix("\ufeff")
    if format_name == "json" or format_name == "auto" and text.lstrip().startswith("{"):
        data = json.loads(text, object_pairs_hook=unique_pairs)
        if (not isinstance(data, dict) or set(data) != {"version", "articles"}
                or type(data["version"]) is not int or data["version"] != 1):
            raise Problem(400, "invalid")
        rows = data["articles"]
    else:
        if folder["kind"] != "study":
            raise Problem(400, "study_required")
        rows = parse_table(text, format_name)
    if not isinstance(rows, list) or not rows:
        raise Problem(400, "invalid")
    if len(rows) > MAX_CARDS:
        raise Problem(413, "limit")
    return rows


def contents(db, folder):
    return [json.loads(row[0]) for row in db.execute(
        "SELECT document FROM studio_cards WHERE folder=? ORDER BY created DESC, rowid", (folder,))]


def prepare_cards(existing, incoming, folder, validate, *, importing=False):
    by_id = {card["id"]: card for card in existing}
    by_question = {key(card["question"]): card for card in existing}
    fresh, claimed = [], {}
    for i, raw in enumerate(incoming, 1):
        try:
            card = clean_card(raw, folder, validate)
        except (ValueError, KeyError, TypeError, RecursionError):
            raise Problem(400, "invalid", i) from None
        if claimed.setdefault(card["id"], card) != card:
            raise Problem(409, "duplicate", i)
        prior = by_id.get(card["id"]) or by_question.get(key(card["question"]))
        if prior:
            if importing and dict(prior, id=card["id"]) == card:
                continue
            raise Problem(409, "duplicate", i)
        by_id[card["id"]] = card
        by_question[key(card["question"])] = card
        fresh.append(card)
    if (len(by_id) > MAX_CARDS or len(compact({"version": 1, "articles": list(by_id.values())}).encode())
            > MAX_BYTES):
        raise Problem(413, "limit")
    return fresh


def insert_all(db, folder, cards):
    created = time.time_ns() // 1_000_000
    db.executemany("INSERT INTO studio_cards(folder,id,question,created,document) VALUES(?,?,?,?,?)",
                   ((folder, c["id"], key(c["question"]), created, compact(c)) for c in cards))


def change_cards(accounts, form):
    op, uid = form.get("op"), check_id(form.get("folder"))
    with accounts.connect(write=op != "list") as db:
        if op == "list":
            require(form, "op", "folder")
            db.execute("BEGIN")
        folder = owned(local_folders(db), uid, None if op == "list" else revision(form))
        cards = contents(db, uid)
        result = {"folder": uid, "revision": folder["revision"], "cards": cards}
        if op == "list":
            return result
        if op == "create":
            require(form, "op", "folder", "revision", "card")
            if isinstance(form["card"], dict) and "id" in form["card"]:
                raise Problem(400, "invalid")
            fresh = prepare_cards(cards, [form["card"]], folder, accounts.validate)
            insert_all(db, uid, fresh)
            identifier = fresh[0]["id"]
        elif op in ("update", "remove"):
            require(form, "op", "folder", "revision", "id", *(("card",) if op == "update" else ()))
            identifier = check_id(form["id"], CARD_ID)
            others = [c for c in cards if c["id"] != identifier]
            if len(others) == len(cards):
                raise Problem(404, "missing")
            if op == "remove":
                db.execute("DELETE FROM studio_cards WHERE folder=? AND id=?", (uid, identifier))
            else:
                if not isinstance(form["card"], dict) or "id" in form["card"]:
                    raise Problem(400, "invalid")
                prior = next(c for c in cards if c["id"] == identifier)
                inherited = {k: prior[k] for k in ("sources", "tags", "learning") if k in prior}
                updated = {**inherited, **form["card"], "id": identifier}
                if folder["kind"] == "study" and updated.get("question") != prior["question"]:
                    # The editor echoes generated prompts. Refresh those only, retaining authored context.
                    for field, old in prompts(prior["question"]).items():
                        if updated.get(field) == prior[field] == old:
                            del updated[field]
                card, = prepare_cards(others, [updated], folder, accounts.validate)
                db.execute("UPDATE studio_cards SET question=?,document=? WHERE folder=? AND id=?",
                           (key(card["question"]), compact(card), uid, identifier))
        else:
            raise Problem(400, "invalid")
        db.execute("UPDATE studio_folders SET revision=revision+1 WHERE id=?", (uid,))
        return dict(result, id=identifier, revision=folder["revision"] + 1, cards=contents(db, uid))


class Imports:
    """Short-lived previews, serialized by Studio.lock. No uploaded file is written to disk."""
    def __init__(self):
        self.pending = {}

    def handle(self, accounts, form, actor):
        now = time.monotonic()
        self.pending = {tag: p for tag, p in self.pending.items() if p["expires"] > now}
        op, uid = form.get("op"), check_id(form.get("folder"))
        if op == "preview":
            require(form, "op", "folder", "text", "format")
            with accounts.connect() as db:
                db.execute("BEGIN")
                folder = owned(local_folders(db), uid)
                existing = contents(db, uid)
            rows = parse_import(form["text"], form["format"], folder)
            fresh = prepare_cards(existing, rows, folder, accounts.validate, importing=True)
            token = ""
            if fresh:
                size = len(compact(fresh).encode())
                if (len(self.pending) >= 32
                        or sum(p["size"] for p in self.pending.values()) + size > 16 * 1024 * 1024):
                    raise Problem(429, "limit")
                token = secrets.token_urlsafe(32)
                self.pending[token] = {"actor": actor, "folder": uid, "revision": folder["revision"],
                                       "expires": time.monotonic() + 600, "size": size, "cards": fresh}
            return {"folder": uid, "revision": folder["revision"], "preview": token,
                    "count": len(fresh), "items": fresh[:12], "duplicates": len(rows) - len(fresh)}
        if op != "commit":
            raise Problem(400, "invalid")
        require(form, "op", "folder", "revision", "preview")
        token, rev = form["preview"], revision(form)
        preview = self.pending.get(token) if isinstance(token, str) else None
        if not preview or preview["actor"] != actor or preview["folder"] != uid:
            raise Problem(409, "expired")
        if rev != preview["revision"]:
            raise Problem(409, "stale")
        with accounts.connect(write=True) as db:
            owned(local_folders(db), uid, rev)
            insert_all(db, uid, preview["cards"])
            db.execute("UPDATE studio_folders SET revision=revision+1 WHERE id=?", (uid,))
            result = {"folder": uid, "revision": rev + 1, "cards": contents(db, uid),
                      "added": len(preview["cards"])}
        del self.pending[token]
        return result
