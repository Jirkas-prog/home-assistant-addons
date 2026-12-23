"""Ingress-only administrator operations for the Studio. No management routes on port 8765."""
import asyncio
import base64
import binascii
import json
import re
import secrets
import sqlite3
import time

from aiohttp import web
from nacl.exceptions import CryptoError
from nacl.public import Box, PrivateKey, PublicKey

import authoring
from accounts import DEFAULTS, NAME
from identity import check_folders

VERSION = "1.11.0"
READER_TTL = 3600
BODY_LIMITS = {"/api/studio/cards": 256 * 1024, "/api/studio/plan": 1024 * 1024,
               "/api/studio/import": 2 * authoring.IMPORT_BYTES + 8192}


def administrator(request):
    # Supervisor writes these headers after filtering browser-supplied values.
    # The outer Ingress middleware also verifies the immediate TCP peer.
    groups = request.headers.getall("X-Remote-User-Groups", [])
    users = request.headers.getall("X-Remote-User-Id", [])
    return (len(groups) == 1 and "system-admin" in {x.strip() for x in groups[0].split(",")}
            and len(users) == 1 and bool(re.fullmatch(r"[a-f0-9]{32}", users[0])))


def folder_names(accounts):
    names = set(DEFAULTS)
    names.update(name for folders in accounts.grants.values() for name in folders)
    if accounts.persistent:
        with accounts.connect() as db:
            names.update(authoring.local_folders(db))
    try:
        if not accounts.root.is_symlink():
            for child in accounts.root.iterdir():
                if child.is_symlink():
                    continue
                if child.name == "feed.json" and child.is_file():
                    names.add("root")
                elif (NAME.fullmatch(child.name) and child.name not in ("root", "none")
                      and child.is_dir() and (child / "feed.json").is_file()
                      and not (child / "feed.json").is_symlink()):
                    names.add(child.name)
    except OSError:
        pass  # Existing grants must remain editable during a storage outage.
    return names


def snapshot(accounts):
    folders = []
    with accounts.connect() as db:
        db.execute("BEGIN")
        local = authoring.local_folders(db)
        aliases = authoring.folder_aliases(db)
    for name in sorted(folder_names(accounts) - local.keys()):
        count, issue = 0, ""
        try:
            raw = accounts.read(name)
            accounts.validate(raw)
            rows = json.loads(raw)["articles"]
            count = sum(1 for c in rows if name not in ("starter-rf", "starter-world")
                        or (c["topic"] == "RF") == (name == "starter-rf"))
        except FileNotFoundError:
            issue = "missing"
        except OSError:
            issue = "unreadable"
        except (ValueError, KeyError, TypeError, RecursionError):
            issue = "invalid"
        alias, rev = aliases.get(name, ("", 0))
        folders.append(dict(authoring.external(name, alias), count=count, issue=issue, editable=False, revision=rev))
    folders.extend(local.values())
    return {"version": VERSION, "users": accounts.list_users(), "folders": folders}


def unbase(value, length=None):
    if not isinstance(value, str) or not 1 <= len(value) <= 1500:
        raise ValueError("Invalid packet")
    raw = base64.b64decode(value, validate=True)
    if length is not None and len(raw) != length:
        raise ValueError("Invalid size")
    return raw


class Studio:
    def __init__(self, accounts, sessions, db_path=None):
        self.accounts, self.sessions = accounts, sessions
        self.db_path = db_path or self.accounts.path.parent / "analytics.sqlite3"
        self.lock = asyncio.Lock()
        self.pending = {}
        self.imports = authoring.Imports()
        self.key = PrivateKey.generate()

    def password_key(self, actor):
        now = time.monotonic()
        self.pending = {tag: item for tag, item in self.pending.items() if item[1] > now}
        if len(self.pending) >= 128:
            raise web.HTTPTooManyRequests()
        tag = secrets.token_urlsafe(24)
        self.pending[tag] = (actor, now + 180)
        return {"challenge": tag, "publicKey": base64.b64encode(bytes(self.key.public_key)).decode("ascii")}

    def unwrap(self, obj, actor):
        if not isinstance(obj, dict) or set(obj) != {"sealed", "nonce", "publicKey"}:
            raise ValueError("Only sealed verifiers are accepted")
        other = PublicKey(unbase(obj["publicKey"], 32))
        raw = Box(self.key, other).decrypt(unbase(obj["sealed"]), unbase(obj["nonce"], Box.NONCE_SIZE))
        packet = json.loads(raw.decode("utf-8"))
        if not isinstance(packet, dict) or set(packet) != {"verifier", "challenge"}:
            raise ValueError("Wrong packet")
        valid = self.pending.pop(packet["challenge"], None)
        if not valid or valid[0] != actor or valid[1] <= time.monotonic() or not isinstance(packet["verifier"], dict):
            raise ValueError("Expired submission")
        return packet["verifier"]

    async def users(self, form, actor):
        operation = form.get("op")
        uid = form.get("id")
        required = {"op", "name", "folders"}
        if operation != "create" and (not isinstance(uid, str) or not NAME.fullmatch(uid)):
            raise ValueError("Missing user")
        if operation == "remove" and set(form) == {"op", "id"}:
            await asyncio.to_thread(self.accounts.remove_user, uid)
        else:
            if operation == "update":
                required.add("id")
            elif operation != "create":
                raise ValueError("Wrong operation")
            if operation == "create" or "verifier" in form:
                required.add("verifier")
            if set(form) != required:
                raise ValueError("Wrong fields")
            folders = check_folders(form["folders"])
            if set(folders) - await asyncio.to_thread(folder_names, self.accounts):
                raise ValueError("Unknown folder")
            verifier = self.unwrap(form["verifier"], actor) if "verifier" in form else None
            if operation == "create":
                await asyncio.to_thread(self.accounts.add_user, form["name"], folders, verifier)
            else:
                await asyncio.to_thread(self.accounts.update_user, uid, form["name"], folders, verifier)
        if uid:
            for key, row in list(self.sessions.items()):
                if row[0] == uid:
                    self.sessions.pop(key, None)

    def select(self, form, actor):
        if set(form) != {"account", "invisible"} or type(form["invisible"]) is not bool:
            raise ValueError("Choose a reader and mode")
        uid = form["account"]
        account = next((a for a in self.accounts.list_users() if a["id"] == uid), None)
        if not account:
            raise KeyError("Unknown reader")
        if not account["folders"]:
            raise web.HTTPForbidden()
        now = time.monotonic()
        for key, row in list(self.sessions.items()):
            if row[2] <= now:
                self.sessions.pop(key, None)
        if len(self.sessions) >= 128:
            raise web.HTTPTooManyRequests()
        token = secrets.token_urlsafe(32)
        self.sessions[token] = (uid, actor, now + READER_TTL, form["invisible"],
                                self.accounts.revision(uid), account["name"])
        return {"session": token, "account": uid, "name": account["name"],
                "invisible": form["invisible"], "ttl": READER_TTL}

    async def handle(self, request):
        if not administrator(request):
            return web.json_response({"error": 403}, status=403)
        if request.headers.getall("Sec-Fetch-Site", []) not in ([], ["same-origin"]):
            return web.json_response({"error": 403}, status=403)
        actor = request.headers["X-Remote-User-Id"]
        try:
            if request.path == "/api/studio/password-key":
                return web.json_response(self.password_key(actor))
            form = None
            if request.method == "POST":
                limit = BODY_LIMITS.get(request.path, 8192)
                raw = await request.clone(client_max_size=limit + 1).read()
                if len(raw) > limit:
                    return web.json_response({"error": 413, "reason": "limit"}, status=413)
                form = json.loads(raw.decode("utf-8"), object_pairs_hook=authoring.unique_pairs)
                if not isinstance(form, dict):
                    raise ValueError("Object required")
            async with self.lock:
                if request.path == "/api/studio/plan":
                    from personal_feed import studio_plan
                    return web.json_response(await asyncio.to_thread(
                        studio_plan, self.accounts, self.db_path, form))
                if request.path == "/api/studio/folders":
                    names = await asyncio.to_thread(folder_names, self.accounts)
                    uid = await asyncio.to_thread(authoring.change_folder, self.accounts, form, names)
                    data = await asyncio.to_thread(snapshot, self.accounts)
                    return web.json_response({"id": uid, "folders": data["folders"]})
                if request.path == "/api/studio/cards":
                    return web.json_response(await asyncio.to_thread(authoring.change_cards, self.accounts, form))
                if request.path == "/api/studio/import":
                    return web.json_response(await asyncio.to_thread(self.imports.handle, self.accounts, form, actor))
                if request.path == "/api/studio/select":
                    return web.json_response(self.select(form, actor))
                if request.path == "/api/studio/users":
                    await self.users(form, actor)
                return web.json_response(await asyncio.to_thread(snapshot, self.accounts))
        except authoring.Problem as exc:
            return web.json_response(exc.body, status=exc.status)
        except FileExistsError:
            return web.json_response({"error": 409}, status=409)
        except PermissionError as exc:
            status = 403 if exc.errno is None else 503
            return web.json_response({"error": status}, status=status)
        except KeyError:
            return web.json_response({"error": 404}, status=404)
        except (CryptoError, TypeError, ValueError, RecursionError, binascii.Error):
            return web.json_response({"error": 400}, status=400)
        except (sqlite3.Error, OSError):
            return web.json_response({"error": 503}, status=503)

    def register(self, app):
        app.router.add_get("/api/studio", self.handle, allow_head=False)
        app.router.add_get("/api/studio/password-key", self.handle, allow_head=False)
        app.router.add_post("/api/studio/users", self.handle)
        app.router.add_post("/api/studio/select", self.handle)
        for route in ("folders", "cards", "import", "plan"):
            app.router.add_post("/api/studio/" + route, self.handle)
