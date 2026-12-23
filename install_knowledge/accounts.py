"""Resolve each request to a configured principal, then read only granted collections."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat

import analytics_db
import authoring
from identity import Directory, NAME, TOKEN, legacy_entries, option_folders
from metadata import metadata
from ranking import recommend

DEFAULTS = {"starter", "starter-rf", "starter-world"}
MAX_BYTES = 4 * 1024 * 1024
FIELDS = ("topic", "title", "summary", "body", "question", "answer")


class Accounts(Directory):
    def __init__(self, options, root, starter, validate, *, db_path=None):
        self.root, self.starter, self.validate = Path(root), Path(starter), validate
        self.persistent = db_path is not None
        if self.persistent:
            super().__init__(db_path, options)
            return
        # Compatibility for the original standalone in-memory API only. The add-on
        # always supplies a database. No option token ever resolves in that mode.
        self._grants, self._keys, self._linked = {}, {}, {}
        entries = legacy_entries(options)
        if not isinstance(entries, list) or not 1 <= len(entries) <= 100:
            raise ValueError("Configure at least one account in the app options")
        for entry in entries:
            uid, token = entry.get("id"), entry.get("token")
            if not NAME.fullmatch(uid or "") or uid in self.grants:
                raise ValueError("Invalid or duplicate account ID")
            if not TOKEN.fullmatch(token or ""):
                raise ValueError("Each account needs a unique 32 to 128 character token")
            digest = hashlib.sha256(token.encode("ascii")).digest()
            if digest in self._keys:
                raise ValueError("Duplicate account token")
            folders = option_folders(entry.get("folders", ""))
            ha_id = entry.get("ha_user_id")
            if ha_id is not None and ha_id != "":
                if (not isinstance(ha_id, str) or not re.fullmatch(r"[a-f0-9]{32}", ha_id)
                        or ha_id in self.linked):
                    raise ValueError("Invalid or duplicate Home Assistant user ID")
                self.linked[ha_id] = uid
            self.grants[uid] = folders
            self._keys[digest] = uid

    @property
    def grants(self):
        return super().grants if self.persistent else self._grants

    @property
    def linked(self):
        return super().linked if self.persistent else self._linked

    def revision(self, uid):
        if self.persistent:
            return super().revision(uid)
        return 1 if uid in self._grants else None

    def resolve(self, token):
        if self.persistent:
            return super().resolve(token)
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            return None
        return self._keys.get(hashlib.sha256(token.encode("ascii")).digest())

    def read(self, folder):
        if not isinstance(folder, str) or not NAME.fullmatch(folder) or folder == "none":
            raise ValueError("Invalid folder")
        if folder in DEFAULTS:
            return self.starter.read_bytes()
        if os.name == "nt":
            # Local Windows QA uses regular files only. Reject junctions as well as symlinks.
            directory = self.root if folder == "root" else self.root / folder
            path = directory / "feed.json"
            for node in (self.root, directory, path):
                if node.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise OSError("Unsafe feed path")
            if not path.is_file():
                raise OSError("Expected regular file")
            with path.open("rb") as stream:
                return stream.read(MAX_BYTES + 1)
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

    def folders_for(self, uid):
        if self.persistent:
            return authoring.visible(self, uid)[0]
        return authoring.expand(self.grants.get(uid, ()), {})

    def cards(self, uid):
        if self.persistent:
            folders, managed = authoring.visible(self, uid, documents=True)
        else:
            folders = [authoring.external(f) for f in self.grants.get(uid, ())]
            managed = {}
        if not folders:
            raise PermissionError("No accessible collections")
        result = []
        size, default = 0, None
        for info in folders:
            folder = info["id"]
            if folder in DEFAULTS and default is not None:
                originals = default
            else:
                if folder in managed:
                    raw = managed[folder]
                    self.validate(raw, managed=True)
                else:
                    raw = self.read(folder)
                    self.validate(raw)
                size += len(raw)
                if size > 2 * MAX_BYTES:
                    raise ValueError("Reduce the configured library size")
                originals = json.loads(raw)["articles"]
                if folder in DEFAULTS:
                    default = originals
            for original in originals:
                if folder in ("starter-rf","starter-world") and (original["topic"] == "RF") != (folder=="starter-rf"):
                    continue
                a = {field: original[field] for field in FIELDS}
                a["sources"] = [{"url":s["url"], "title":s["title"]} for s in original["sources"]]
                a.update(metadata(original))
                a["folder"] = folder
                if folder in managed:
                    a["type"] = "study" if info["kind"] == "study" else "article"
                    a["createdAt"] = original["createdAt"]
                namespace = "starter" if folder in DEFAULTS else folder
                a["id"] = namespace + "." + hashlib.sha256(original["id"].encode()).hexdigest()[:32]
                result.append(a)
                if len(result)>1000:
                    raise ValueError("Too many articles")
        if not result and not self.persistent:
            raise PermissionError("No accessible articles")
        return result

    def feed(self, uid, db_path):
        if self.persistent:
            from personal_feed import build_feed
            return build_feed(self, uid, db_path)
        cards = self.cards(uid)
        events = analytics_db.history(db_path,uid)
        ordered = recommend(cards, events)
        data = {"version":1,"account":uid,"articles":ordered}
        body = json.dumps(data,ensure_ascii=False,separators=(",",":")).encode()
        if len(body)>MAX_BYTES:
            raise ValueError("Combined feed exceeds 4 MiB")
        return body
