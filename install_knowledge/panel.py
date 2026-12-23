"""Home Assistant Ingress dashboard and reader, separate from the phone's TLS API."""
import asyncio
import base64
import json
import logging
from pathlib import Path
import re
import secrets
import sqlite3
import time

from aiohttp import web

import analytics_db
import insights
import reader
import personal_feed
from studio import Studio, VERSION, administrator

SUPERVISOR_IP = "172.30.32.2"
SESSION_SECONDS = 900
EVENT_BYTES = 256 * 1024
FEEDBACK_PATH = "/api/reader/feedback"
READER_API = frozenset(("/api/reader", "/api/summary", "/api/events", "/api/preferences", FEEDBACK_PATH))
READER_FILES = {
    "text/html": ("index.html",),
    "text/javascript": ("web.js", "app.js", "design.js", "i18n.js"),
    "text/css": ("style.css", "web.css"),
    "font/ttf": ("Inter.ttf",),
    "image/png": ("brand.png",),
    "image/jpeg": ("analyzer.jpg", "antenna.jpg", "chip.jpg", "cover.jpg", "dock.jpg",
                   "fixture.jpg", "helix.jpg", "lab.jpg", "noise.jpg", "power.jpg",
                   "rack.jpg", "radar.jpg", "road.jpg", "satellite.jpg", "shaker.jpg",
                   "towers.jpg", "tracks.jpg"),
}
HEADERS = {
    "Cache-Control": "private, no-store",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                               "img-src 'self' data:; font-src 'self'; frame-src 'self'; "
                               "connect-src 'self'; base-uri 'none'; "
                               "form-action 'none'; frame-ancestors 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
READER_CSP = HEADERS["Content-Security-Policy"].replace("style-src 'self'", "style-src 'self' 'unsafe-inline'")


def ha_identity(request):
    headers = request.headers.getall("X-Remote-User-Id", [])
    if len(headers) == 1 and re.fullmatch(r"[a-f0-9]{32}", headers[0]):
        return headers[0]
    return ""


def fail(status, **extra):
    return web.json_response({"error": status, **extra}, status=status)


@web.middleware
async def ingress_only(request, handler):
    transport = request.transport
    peer = transport.get_extra_info("peername") if transport else None
    if not peer or peer[0] != SUPERVISOR_IP:
        result = fail(403)
    elif request.query_string or request.headers.get("Content-Encoding"):
        result = fail(400)
    elif request.method == "POST" and request.headers.getall("Sec-Fetch-Site", []) not in ([], ["same-origin"]):
        result = fail(403)
    elif request.method == "POST" and request.content_type != "application/json":
        result = fail(415)
    else:
        try:
            result = await handler(request)
        except web.HTTPException as exc:
            result = fail(exc.status)
        except (ValueError, RecursionError):
            result = fail(400)
    result.headers.update(HEADERS)
    if request.path == "/reader/index.html" and result.status == 200:
        result.headers["Content-Security-Policy"] = READER_CSP
    return result


def demo(accounts):
    raw = accounts.read("starter")
    accounts.validate(raw)
    return [dict(card, folder="starter") for card in json.loads(raw)["articles"]]


def diagnose(accounts, uid):
    local = set()
    if accounts.persistent:
        import authoring
        with accounts.connect() as db:
            local = set(authoring.local_folders(db))
    for folder in accounts.grants.get(uid, ()):
        if folder in local:
            continue
        try:
            accounts.validate(accounts.read(folder))
        except FileNotFoundError:
            return {"folder": folder, "issue": "missing"}
        except OSError:
            return {"folder": folder, "issue": "unreadable"}
        except (KeyError, TypeError, ValueError, RecursionError):
            return {"folder": folder, "issue": "invalid"}
    return {}


def create_panel(accounts, db_path, fingerprint):
    logger = logging.getLogger("install_knowledge.ingress")
    logger.disabled = True
    app = web.Application(client_max_size=2048, middlewares=[ingress_only], logger=logger,
                          handler_args={"auto_decompress": False})
    sessions = {}
    production = accounts.persistent
    if production:
        Studio(accounts, sessions, db_path).register(app)
    workers = asyncio.Semaphore(2)

    def asset(filename, mime):
        data = filename.read_bytes()
        if filename.name == "panel.html":
            icon = base64.b64encode(Path(__file__).with_name("icon.png").read_bytes())
            data = data.replace(b"<!-- app-icon -->", b'<img alt="" src="data:image/png;base64,' + icon + b'">')

        async def serve(request):
            return web.Response(body=data, content_type=mime,
                                charset="utf-8" if mime.startswith("text/") else None)
        return serve

    async def status(request):
        ha_id = ha_identity(request)
        if production:
            if not administrator(request):
                return fail(403)
            return web.json_response({"version": VERSION, "admin": True, "pin": fingerprint})
        return web.json_response({"version": VERSION, "haUserId": ha_id,
                                  "linked": ha_id in accounts.linked, "pin": fingerprint})

    def calculate(uid):
        if production:
            plan, cards = personal_feed.snapshot(accounts, db_path, uid)
        else:
            cards = accounts.cards(uid) if uid else demo(accounts)
        history = analytics_db.history(db_path, uid) if uid else []
        view = insights.build(cards, history, time.time_ns() // 1_000_000)
        if production and uid:
            allowed = {c["id"]: c for c in cards}
            view["preview"] = [dict(title=allowed[k]["title"], topic=allowed[k]["topic"],
                                    folder=allowed[k]["folder"], **allowed[k]["recommendation"])
                               for k in plan["order"][:insights.LIMIT]]
            view["feedback"] = analytics_db.studio_read(db_path, uid, cards, feedback=True)
        return view

    async def action(request):
        personal = request.path in READER_API
        writing = request.path == "/api/events"
        submitting = request.path == FEEDBACK_PATH
        planning = request.path == "/api/preferences"
        if planning and not production:
            return fail(403)
        if production and not administrator(request):
            return fail(403)
        # Leave the small request cap on login, status and reader lookups.
        payload = "settings" if planning else "events" if writing else "feedback" if submitting else None
        if payload:
            limit = 1024 * 1024 if planning else EVENT_BYTES if writing else analytics_db.FEEDBACK_BYTES
            request = request.clone(client_max_size=limit + 1)
        raw = await request.read()
        if payload and len(raw) > limit:
            return fail(413)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or any(not isinstance(value, str) for key, value in data.items()
                                             if key != payload):
            return fail(400)
        now = time.monotonic()
        for key in list(sessions):
            if sessions[key][2] <= now:
                del sessions[key]
        ha_id = ha_identity(request)
        if request.path == "/api/logout":
            if set(data) != {"session"}:
                return fail(400)
            session = sessions.get(data["session"])
            if session and session[1] == ha_id:
                del sessions[data["session"]]
            return web.json_response({"ok": True})

        mode = data.get("mode")
        if production and mode != "session":
            return fail(403)
        if mode not in ("demo", "linked", "token", "session") or (personal and mode not in ("linked", "session")):
            return fail(400)
        expected = {"mode", mode} if mode in ("token", "session") else {"mode"}
        if personal:
            expected.add("account")
        if payload:
            expected.add(payload)
        if set(data) != expected:
            return fail(400)
        if mode != "demo" and not ha_id:
            return fail(401)
        uid = None
        if mode == "token":
            uid = accounts.resolve(data["token"])
        elif mode == "linked":
            uid = accounts.linked.get(ha_id)
        elif mode == "session":
            session = sessions.get(data["session"])
            if session and session[1] == ha_id:
                uid = session[0]
        if mode != "demo":
            if not uid or (personal and data["account"] != uid):
                return fail(401)
            if not accounts.grants.get(uid):
                return fail(403)

        def authorized():
            if mode == "session":
                return (sessions.get(data["session"]) == session and session[2] > time.monotonic()
                        and (not production or session[4] == accounts.revision(uid)))
            return mode != "linked" or accounts.linked.get(ha_id) == uid

        if not authorized():
            return fail(401)
        if production and payload and session[3]:
            return fail(403)
        if writing:
            batch = reader.check_batch(data["events"])
        elif submitting:
            article = analytics_db.check_feedback(data["feedback"], "web")
        if workers.locked():
            return fail(429)
        async with workers:
            try:
                if planning:
                    if not isinstance(data["settings"], dict):
                        return fail(400)
                    try:
                        result = await asyncio.to_thread(personal_feed.get_plan, accounts, db_path, uid,
                                                         settings=data["settings"])
                    except ValueError:
                        return fail(400)
                elif request.path == "/api/reader":
                    result = await asyncio.to_thread(reader.state, accounts, db_path, uid,
                                                     save_plan=production and not session[3])
                elif production and request.path == "/api/summary":
                    cards = await asyncio.to_thread(accounts.cards, uid)
                    result = await asyncio.to_thread(analytics_db.studio_read, db_path, uid, cards)
                elif personal:
                    cards = await asyncio.to_thread(accounts.cards, uid) if not submitting or article else []
                    if not authorized():
                        return fail(401)
                    if submitting:
                        if article and not any(card["id"] == article for card in cards):
                            return fail(403)
                        op, arg = "feedback", (data["feedback"], ha_id)
                    elif writing:
                        if not reader.permitted(batch, cards):
                            return fail(403)
                        op, arg = "append", batch
                    else:
                        op, arg = "account_summary", cards
                    result = await asyncio.to_thread(
                        analytics_db.transaction, db_path, op, analytics_db.account_digest(uid), arg)
                    if submitting and result is None:
                        return fail(409)
                else:
                    result = await asyncio.to_thread(calculate, uid)
            except (OSError, KeyError, ValueError, TypeError, RecursionError, sqlite3.Error) as exc:
                if submitting and isinstance(exc, PermissionError) and exc.errno is None:
                    return fail(403)  # No cards remain after applying the current grants.
                issue = await asyncio.to_thread(diagnose, accounts, uid) if uid else {}
                return fail(503, **issue)
        if not authorized():
            return fail(401)
        if personal:
            return web.json_response(result)
        result.update(account=uid or "demo", mode="token" if mode == "session" else mode)
        if production:
            result.update(mode="session", invisible=session[3], name=session[5])
        elif uid:
            result["haUserId"] = ha_id
        if mode == "token":
            if len(sessions) >= 128:
                del sessions[next(iter(sessions))]
            secret = secrets.token_urlsafe(32)
            sessions[secret] = (uid, ha_id, time.monotonic() + SESSION_SECONDS)
            result.update(session=secret, ttl=SESSION_SECONDS)
        elif mode == "session":
            result["ttl"] = max(0, int(session[2] - time.monotonic()))
        return web.json_response(result)

    root = Path(__file__).parent
    app.router.add_get("/", asset(root / "panel.html", "text/html"))
    app.router.add_get("/panel.css", asset(root / "panel.css", "text/css"))
    app.router.add_get("/dock.jpg", asset(root / "dock.jpg", "image/jpeg"))
    app.router.add_get("/editor.js", asset(root / "editor.js", "text/javascript"))
    app.router.add_get("/password.js", asset(root / "password.js", "text/javascript"))
    app.router.add_get("/panel.js", asset(root / "panel.js", "text/javascript"))
    app.router.add_get("/client.js", asset(root / "client.js", "text/javascript"))
    # Register only packaged public files. No directory listing or request-derived file paths.
    directory = root / "reader"
    if not directory.is_symlink():
        for mime, names in READER_FILES.items():
            for name in names:
                filename = directory / name
                if filename.is_file() and not filename.is_symlink():
                    app.router.add_get("/reader/" + name, asset(filename, mime))
    app.router.add_get("/api/status", status)
    app.router.add_post("/api/overview", action)
    app.router.add_post("/api/logout", action)
    for path in READER_API:
        app.router.add_post(path, action)
    return app


def ingress_context(accounts, db_path, fingerprint):
    async def lifecycle(app):
        panel = create_panel(accounts, db_path, fingerprint)
        runner = web.AppRunner(panel, access_log=None, shutdown_timeout=5)
        await runner.setup()
        try:
            await web.TCPSite(runner, host="0.0.0.0", port=8099).start()
            yield
        finally:
            await runner.cleanup()
    return lifecycle
