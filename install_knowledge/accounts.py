"""Resolve each request to a configured principal, then read only granted collections."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat

import analytics_db
from metadata import metadata
from ranking import recommend

NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{32,128}")
DEFAULTS = {"starter", "starter-rf", "starter-world"}
MAX_BYTES = 4 * 1024 * 1024
FIELDS = ("topic", "title", "summary", "body", "question", "answer")


class Accounts:
    def __init__(self, options, root, starter, validate):
        self.root, self.starter, self.validate = Path(root), Path(starter), validate
        self.grants, self.keys, self.linked = {}, {}, {}
        # A previous single-token installation can only read its own original document.
        entries = options.get("accounts", [])
        if not entries and options.get("token"):
            entries = [{"id": "owner", "token": options["token"], "folders": "root"}]
        if not isinstance(entries, list) or not 1 <= len(entries) <= 100:
            raise ValueError("Configure at least one account in the app options")
        for entry in entries:
            uid, token = entry.get("id"), entry.get("token")
            if not NAME.fullmatch(uid or "") or uid in self.grants:
                raise ValueError("Invalid or duplicate account ID")
            if not TOKEN.fullmatch(token or "") or token in self.keys:
                raise ValueError("Each account needs a unique 32 to 128 character token")
            names = entry.get("folders", "")
            if not isinstance(names, str):
                raise ValueError("Expected comma-separated folder names")
            folders = [name.strip() for name in names.split(",")] if names.strip() else []
            if folders == ["none"]:
                folders = []
            if (len(folders) > 32 or len(folders) != len(set(folders))
                    or any(name == "none" or not NAME.fullmatch(name) for name in folders)
                    or "starter" in folders and set(folders) & {"starter-rf", "starter-world"}):
                raise ValueError("Invalid or duplicate folder grant")
            ha_id = entry.get("ha_user_id")
            if ha_id is not None and ha_id != "":
                if (not isinstance(ha_id, str) or not re.fullmatch(r"[a-f0-9]{32}", ha_id)
                        or ha_id in self.linked):
                    raise ValueError("Invalid or duplicate Home Assistant user ID")
                self.linked[ha_id] = uid
            self.grants[uid] = folders
            self.keys[token] = uid

    def resolve(self, token):
        if not TOKEN.fullmatch(token):
            return None
        return next((uid for key,uid in self.keys.items() if hmac.compare_digest(token, key)), None)

    def read(self, folder):
        if folder in DEFAULTS:
            return self.starter.read_bytes()
        # The add-on runs on Linux. Use descriptor-relative opens to prevent a swapped
        # directory, symlink or special file from escaping the read-only library.
        flags = os.O_DIRECTORY | os.O_NOFOLLOW
        base = os.open(self.root, flags)
        try:
            sub = os.open(folder, flags, dir_fd=base) if folder != "root" else os.dup(base)
            try:
                fd = os.open("feed.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=sub)
            finally:
                os.close(sub)
        finally:
            os.close(base)
        with os.fdopen(fd,"rb") as stream:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("Expected regular file")
            return stream.read(MAX_BYTES+1)

    def cards(self, uid):
        folders = self.grants.get(uid, ())
        if not folders:
            raise PermissionError("No accessible collections")
        result = []
        size = 0
        for folder in folders:
            raw = self.read(folder)
            size += len(raw)
            if size > 2 * MAX_BYTES:
                raise ValueError("Reduce the configured library size")
            self.validate(raw)
            for original in json.loads(raw)["articles"]:
                if folder in ("starter-rf","starter-world") and (original["topic"] == "RF") != (folder=="starter-rf"):
                    continue
                a = {field: original[field] for field in FIELDS}
                a["sources"] = [{"url":s["url"], "title":s["title"]} for s in original["sources"]]
                a.update(metadata(original))
                a["folder"] = folder
                namespace = "starter" if folder in DEFAULTS else folder
                a["id"] = namespace + "." + hashlib.sha256(original["id"].encode()).hexdigest()[:32]
                result.append(a)
                if len(result)>1000:
                    raise ValueError("Too many articles")
        if not result:
            raise PermissionError("No accessible articles")
        return result

    def feed(self, uid, db_path):
        cards = self.cards(uid)
        events = analytics_db.history(db_path,uid)
        ordered = recommend(cards, events)
        data = {"version":1,"account":uid,"articles":ordered}
        body = json.dumps(data,ensure_ascii=False,separators=(",",":")).encode()
        if len(body)>MAX_BYTES:
            raise ValueError("Combined feed exceeds 4 MiB")
        return body
