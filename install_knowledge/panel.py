"""Read-only Home Assistant Ingress server, separate from the phone's TLS API."""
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

SUPERVISOR_IP = "172.30.32.2"
SESSION_SECONDS = 900
HEADERS = {
    "Cache-Control": "private, no-store",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                               "img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
                               "form-action 'none'; frame-ancestors 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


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
    return result


def demo(accounts):
    raw = accounts.read("starter")
    accounts.validate(raw)
    return [dict(card, folder="starter") for card in json.loads(raw)["articles"]]


def diagnose(accounts, uid):
    for folder in accounts.grants[uid]:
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
    workers = asyncio.Semaphore(2)

    def asset(name, mime):
        data = Path(__file__).with_name(name).read_bytes()
        if name == "panel.html":
            icon = base64.b64encode(Path(__file__).with_name("icon.png").read_bytes())
            data = data.replace(b"<!-- app-icon -->", b'<img alt="" src="data:image/png;base64,' + icon + b'">')

        async def serve(request):
            return web.Response(body=data, content_type=mime,
                                charset="utf-8" if mime.startswith("text/") else None)
        return serve

    async def status(request):
        ha_id = ha_identity(request)
        return web.json_response({"version": "1.5.0", "haUserId": ha_id,
                                  "linked": ha_id in accounts.linked, "pin": fingerprint})

    def calculate(uid):
        cards = accounts.cards(uid) if uid else demo(accounts)
        history = analytics_db.history(db_path, uid) if uid else []
        return insights.build(cards, history, time.time_ns() // 1_000_000)

    async def action(request):
        data = json.loads((await request.read()).decode("utf-8"))
        if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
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
        if mode not in ("demo", "linked", "token", "session"):
            return fail(400)
        expected = {"mode", mode} if mode in ("token", "session") else {"mode"}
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
            if not uid:
                return fail(401)
            if not accounts.grants.get(uid):
                return fail(403)
        if workers.locked():
            return fail(429)
        async with workers:
            try:
                result = await asyncio.to_thread(calculate, uid)
            except (OSError, KeyError, ValueError, TypeError, RecursionError, sqlite3.Error):
                issue = await asyncio.to_thread(diagnose, accounts, uid) if uid else {}
                return fail(503, **issue)
        result.update(account=uid or "demo", mode="token" if mode == "session" else mode)
        if uid:
            result["haUserId"] = ha_id
        if mode == "token":
            if len(sessions) >= 128:
                del sessions[next(iter(sessions))]
            secret = secrets.token_urlsafe(32)
            sessions[secret] = (uid, ha_id, time.monotonic() + SESSION_SECONDS)
            result.update(session=secret, ttl=SESSION_SECONDS)
        elif mode == "session":
            if sessions.get(data["session"]) != session or session[2] <= time.monotonic():
                return fail(401)
            result["ttl"] = max(0, int(session[2] - time.monotonic()))
        return web.json_response(result)

    app.router.add_get("/", asset("panel.html", "text/html"))
    app.router.add_get("/panel.css", asset("panel.css", "text/css"))
    app.router.add_get("/dock.jpg", asset("dock.jpg", "image/jpeg"))
    app.router.add_get("/panel.js", asset("panel.js", "text/javascript"))
    app.router.add_get("/api/status", status)
    app.router.add_post("/api/overview", action)
    app.router.add_post("/api/logout", action)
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
