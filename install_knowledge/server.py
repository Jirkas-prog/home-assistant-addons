"""Install Knowledge the APP feed and analytics. No Home Assistant API access."""
import asyncio
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import ssl
import sqlite3
import stat
import subprocess
import tempfile
import unicodedata
from urllib.parse import urlsplit

from aiohttp import web
import analytics_db
from metadata import FIELDS as LEARNING_FIELDS, metadata

MAX_BYTES = 4 * 1024 * 1024
MAX_BATCH_BYTES = 256 * 1024
DEFAULT_FEED = Path(__file__).with_name("default-feed.json")
LIMITS = {"topic": 64, "title": 200, "summary": 800, "body": 12000,
          "question": 600, "answer": 2000}
FEED = Path("/share/install_knowledge/feed.json")
DATA = Path("/data")
SSL_DIR = Path("/ssl")


def checked_text(item, field, limit):
    value = item[field]
    if (not isinstance(value, str) or not value.strip()
            or len(value.encode("utf-16-le")) > limit * 2):
        raise ValueError(f"Invalid {field}")
    return value


def validate(raw, *, managed=False):
    if len(raw) > MAX_BYTES:
        raise ValueError("Feed too large")
    doc = json.loads(raw.decode("utf-8"))
    cards = doc["articles"]
    if (type(doc["version"]) is not int or doc["version"] != 1
            or not isinstance(cards, list) or not (0 if managed else 1) <= len(cards) <= 1000):
        raise ValueError("Invalid version or article count")
    ids = set()
    for item in cards:
        key = checked_text(item, "id", 96)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", key) or key in ids:
            raise ValueError("Invalid or duplicate id")
        ids.add(key)
        metadata(item)
        for field, limit in LIMITS.items():
            checked_text(item, field, limit)
        sources = item["sources"]
        if not isinstance(sources, list) or not (0 if managed else 1) <= len(sources) <= 5:
            raise ValueError("Invalid sources")
        for source in sources:
            checked_text(source, "title", 300)
            url = checked_text(source, "url", 2048)
            parsed = urlsplit(url)
            if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                    or re.search(r"[\s\\\x00-\x1f\x7f]", url) or parsed.port == 0):
                raise ValueError("Invalid source URL")


def read_feed(path):
    # The Linux container must not follow symlinks into /ssl, /data or other shares.
    if os.name == "posix":
        folder = os.open(path.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        finally:
            os.close(folder)
        stream = os.fdopen(fd, "rb")
    else:
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("Symlink")
        stream = path.open("rb")
    with stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Not a regular file")
        data = stream.read(MAX_BYTES + 1)
    validate(data)
    return data, '"' + hashlib.sha256(data).hexdigest() + '"'


def local_identity(data):
    identity = data / "identity.pem"
    if not identity.exists() or subprocess.run(
        ["openssl", "x509", "-in", str(identity), "-noout", "-checkend", "604800"],
        capture_output=True, timeout=10,
    ).returncode:
        # Keep the new key and its certificate together across crashes and restarts.
        with tempfile.TemporaryDirectory(dir=data) as tmp:
            key, cert = Path(tmp) / "key.pem", Path(tmp) / "cert.pem"
            subprocess.run(
                ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256",
                 "-days", "730", "-subj", "/CN=homeassistant.local",
                 "-addext", "subjectAltName=DNS:homeassistant.local",
                 "-addext", "extendedKeyUsage=serverAuth",
                 "-addext", "basicConstraints=critical,CA:FALSE",
                 "-keyout", str(key), "-out", str(cert)],
                check=True, capture_output=True, timeout=60,
            )
            with key.open("ab") as out:
                out.write(cert.read_bytes())
            key.chmod(0o600)
            os.replace(key, identity)
    return identity, identity


def tls_context(options, data=DATA, ssl_dir=SSL_DIR):
    certname, keyname = options.get("certfile"), options.get("keyfile")
    if certname or keyname:
        if not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", name or "")
                   for name in (certname, keyname)):
            raise ValueError("Specify both PEM filenames within /ssl")
        cert, key = ssl_dir / certname, ssl_dir / keyname
        if not all(p.resolve(strict=True).is_relative_to(ssl_dir.resolve()) for p in (cert, key)):
            raise ValueError("Certificate files must be within /ssl")
    else:
        cert, key = local_identity(data)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key, password=lambda: b"")
    leaf = re.search(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----",
                     cert.read_text(encoding="ascii"), re.DOTALL).group()
    return context, hashlib.sha256(ssl.PEM_cert_to_DER_cert(leaf)).hexdigest()


def endpoint_binding(options, fingerprint, ssl_dir=SSL_DIR):
    """RFC 5929 tls-server-end-point, distinct from the stable SHA-256 pin."""
    if not options.get("certfile"):
        return bytes.fromhex(fingerprint)  # local_identity uses SHA-256
    name = options["certfile"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", name):
        raise ValueError("Invalid TLS certificate filename")
    cert = ssl_dir / name
    # Only the public leaf certificate, never the secret key, is inspected here.
    pem = re.search(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----",
                    cert.read_text(encoding="ascii"), re.DOTALL).group()
    der = ssl.PEM_cert_to_DER_cert(pem)
    if not hmac.compare_digest(hashlib.sha256(der).hexdigest(), fingerprint):
        raise ValueError("Certificate changed during startup")
    description = subprocess.run(["openssl", "x509", "-noout", "-text"],
                                 input=pem.encode("ascii"), check=True, timeout=10,
                                 capture_output=True).stdout.decode("ascii", "replace")
    alg = re.search(r"Signature Algorithm:\s*([^\n]+)", description)
    if not alg:
        raise ValueError("Unknown TLS certificate signature")
    signature = alg[1].lower().replace("-", "")
    if "pss" in signature:
        pss = re.search(r"Hash Algorithm:\s*(\w+)", description)
        signature = pss[1].lower() if pss else "sha1"
    if "sha384" in signature:
        return hashlib.sha384(der).digest()
    if "sha512" in signature:
        return hashlib.sha512(der).digest()
    if not any(d in signature for d in ("sha256", "sha1", "md5", "ed25519", "ed448")):
        raise ValueError("Unsupported channel-binding algorithm")
    return bytes.fromhex(fingerprint)


def load_feed(path, fallback):
    try:
        return read_feed(path)
    except FileNotFoundError:
        return read_feed(fallback)


def normalized(text):
    letters = unicodedata.normalize("NFD", text.casefold())
    return "".join(char for char in letters if not unicodedata.combining(char))


def search_feed(body, query):
    hits = []
    for article in json.loads(body)["articles"]:
        values = [article.get(field) for field in ("title", "summary", "body", "topic", "folder")]
        tags = article.get("tags", [])
        values.extend(tags if isinstance(tags, list) else [tags])
        for field in LEARNING_FIELDS:
            values.extend(article.get("learning", {}).get(field, []))
        if any(query in normalized(value) for value in values if isinstance(value, str)):
            hits.append(article)
            if len(hits) == 50:
                break
    return {"version": 1, "articles": hits}


def create_app(token, path=FEED, data=DATA, fallback=DEFAULT_FEED, *,
               resolve=None, feed_provider=None, summary_cards=None, account_ids=None,
               login=None, revoke=None, directory=None):
    if resolve is None:
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
            raise ValueError("Set a 32–128 character token (letters, digits, _ or -)")

        def resolve(value):
            return "owner" if hmac.compare_digest(token, value) else None
    elif feed_provider is None:
        raise ValueError("Account mode requires an access-controlled feed provider")
    read_lock = asyncio.Lock()
    db_lock = asyncio.Lock()
    database = data / "analytics.sqlite3"

    async def execute(*args):
        async with db_lock:
            return await asyncio.to_thread(analytics_db.transaction, database, *args)

    async def prune_loop():
        while True:
            await asyncio.sleep(3600)
            try:
                await execute("prune")
            except sqlite3.Error:
                print("Analytics retention check failed. Verify data storage.", flush=True)

    async def lifecycle(_app):
        await execute("init", None, account_ids)
        tasks = [asyncio.create_task(prune_loop())]
        if directory is not None:
            from personal_feed import run_scheduler
            tasks.append(asyncio.create_task(run_scheduler(directory, database)))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    # No verifier, proof or token is ever logged. These endpoints are served
    # only by the existing TLS listener, never by the Ingress asset server.
    auth_slots = asyncio.Semaphore(4)

    async def sign_in(request):
        if request.method != "POST" or request.query or request.headers.getall("Authorization", []):
            return web.Response(status=400)
        if request.content_type != "application/json" or "Content-Encoding" in request.headers:
            return web.Response(status=415)
        if auth_slots.locked():
            return web.Response(status=429, headers={"Retry-After": "30"})
        async with auth_slots:
            raw = await request.clone(client_max_size=4097).read()
            if len(raw) > 4096:
                return web.Response(status=413)
            data = json.loads(raw.decode("utf-8"))
            method = login.start if request.path == "/v1/login/start" else login.finish
            peer = request.remote or "unknown"
            try:
                result = await asyncio.to_thread(method, data, peer)
            except BlockingIOError:
                return web.Response(status=429, headers={"Retry-After": "60"})
            except PermissionError:
                return web.Response(status=401)
            return web.json_response(result)

    async def logout(request):
        if request.query or "Content-Encoding" in request.headers:
            return web.Response(status=400)
        body = await request.clone(client_max_size=65).read()
        if body and json.loads(body.decode("utf-8")) != {}:
            return web.Response(status=400)
        await asyncio.to_thread(revoke, request["auth_session"])
        return web.json_response({"ok": True})

    @web.middleware
    async def authenticate(request, handler):
        headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
        if login is not None and request.path in ("/v1/login/start", "/v1/login/finish"):
            try:
                result = await sign_in(request)
            except web.HTTPException as exc:
                result = web.Response(status=exc.status)
            except (ValueError, KeyError, TypeError, RecursionError):
                result = web.Response(status=400)
            except (OSError, sqlite3.Error):
                result = web.Response(status=503)
            result.headers.update(headers)
            return result
        auth = request.headers.getall("Authorization", [])
        bearer = re.fullmatch(r"Bearer ([A-Za-z0-9._~-]{1,512})", auth[0]) if len(auth) == 1 else None
        try:
            account = await asyncio.to_thread(resolve, bearer[1]) if bearer else None
        except (ValueError, KeyError, OSError, sqlite3.Error):
            return web.Response(status=503, headers=headers)
        expected_account = request.headers.getall("X-Knowledge-Account", [])
        if (not isinstance(account, str) or not account.strip()
                or expected_account and expected_account != [account]):
            return web.Response(status=401, headers={**headers, "WWW-Authenticate": "Bearer"})
        request["account_id"] = account
        request["auth_session"] = bearer[1]
        try:
            result = await handler(request)
        except web.HTTPException as exc:
            result = web.Response(status=exc.status)
        except (ValueError, RecursionError):
            result = web.json_response({"error": "invalid_request"}, status=400)
        except sqlite3.Error:
            result = web.json_response({"error": "storage_unavailable"}, status=503)
        result.headers.update(headers)
        return result

    def account_feed(account):
        if feed_provider is None:
            return load_feed(path, fallback)
        body = feed_provider(account, database)
        validate(body, managed=directory is not None)
        return body, '"' + hashlib.sha256(body).hexdigest() + '"'

    async def preferences(request):
        from personal_feed import get_plan
        if request.query or request.headers.get("Content-Encoding"):
            return web.Response(status=400)
        options = {}
        if request.method == "POST":
            if request.content_type != "application/json":
                return web.Response(status=415)
            raw = await request.clone(client_max_size=1024 * 1024 + 1).read()
            if len(raw) > 1024 * 1024:
                return web.Response(status=413)
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict) or set(data) != {"settings"} or not isinstance(data["settings"], dict):
                return web.Response(status=400)
            options["settings"] = data["settings"]
        try:
            result = await asyncio.to_thread(get_plan, directory, database, request["account_id"], **options)
        except PermissionError:
            return web.Response(status=403)
        except (OSError, KeyError):
            return web.Response(status=503)
        return web.json_response(result)

    async def serve(request):
        query = None
        if request.path == "/v1/search":
            if (set(request.query) != {"q"} or len(request.query.getall("q")) != 1
                    or not 1 <= len(request.query["q"]) <= 128):
                return web.Response(status=400)
            query = normalized(request.query["q"].strip())
            if not query:
                return web.Response(status=400)
        elif request.raw_path != "/v1/feed":
            return web.Response(status=404)
        try:
            async with read_lock:
                body, etag = await asyncio.to_thread(account_feed, request["account_id"])
                if query is not None:
                    hits = await asyncio.to_thread(search_feed, body, query)
                    return web.json_response(hits, dumps=lambda obj: json.dumps(obj, ensure_ascii=False))
        except PermissionError:
            return web.json_response({"error": "access_denied"}, status=403)
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            return web.json_response({"error": "feed_unavailable"}, status=503)
        headers = {"ETag": etag}
        if request.headers.get("If-None-Match") == etag:
            return web.Response(status=304, headers=headers)
        return web.Response(body=body, content_type="application/json",
                            charset="utf-8", headers=headers)

    def visible_cards(uid):
        if summary_cards is not None:
            return summary_cards(uid)
        return json.loads(account_feed(uid)[0])["articles"]

    async def feedback(request):
        uid = request["account_id"]
        client = analytics_db.account_digest(uid)
        writing = request.method == "POST"
        if writing:
            if request.query:
                return web.Response(status=400)
            if request.content_type != "application/json" or "Content-Encoding" in request.headers:
                return web.Response(status=415)
            raw = await request.clone(client_max_size=analytics_db.FEEDBACK_BYTES + 1).read()
            if len(raw) > analytics_db.FEEDBACK_BYTES:
                return web.Response(status=413)
            body = json.loads(raw.decode("utf-8"))
            article = analytics_db.check_feedback(body, "android")
        else:
            if (set(request.query) - {"limit", "before"} or
                    any(len(request.query.getall(k)) != 1 for k in request.query)):
                return web.Response(status=400)
            before = request.query.get("before")
            if before is not None and not re.fullmatch(r"[a-f0-9]{32}", before):
                return web.Response(status=400)
            limit = request.query.get("limit", "50")
            if not re.fullmatch(r"[1-9][0-9]?|100", limit):
                return web.Response(status=400)

        if not writing or article:
            try:
                async with read_lock:
                    cards = await asyncio.to_thread(visible_cards, uid)
            except PermissionError as exc:
                if exc.errno is not None:
                    return web.json_response({"error": "feed_unavailable"}, status=503)
                cards = []  # An authenticated account can still access its general submissions.
            except (OSError, ValueError, TypeError, KeyError, RecursionError):
                return web.json_response({"error": "feed_unavailable"}, status=503)
        if writing:
            if article and not any(card["id"] == article for card in cards):
                return web.json_response({"error": "access_denied"}, status=403)
            result = await execute("feedback", client, (body, ""))
            if result is None:
                return web.json_response({"error": "feedback_conflict"}, status=409)
            return web.json_response(result)
        rows = await execute("feedback_list", client, (cards, int(limit), before))
        return web.json_response({"account": uid, "feedback": [dict(row, account=uid) for row in rows]})

    async def analytics(request):
        # Older clients may send X-Install-Key. Only the authenticated account selects the data.
        client = analytics_db.account_digest(request["account_id"])
        if request.method == "POST" and not request.query:
            if request.content_type != "application/json" or "Content-Encoding" in request.headers:
                return web.Response(status=415)
            raw = await request.read()
            if len(raw) > MAX_BATCH_BYTES:
                return web.Response(status=413)
            batch = analytics_db.check_batch(json.loads(raw.decode("utf-8")))
            if directory is not None:
                personal = [row for row in batch if row["scope"] == "account" and row["article"]]
                if personal:
                    try:
                        allowed = {c["id"] for c in await asyncio.to_thread(visible_cards, request["account_id"])}
                    except PermissionError:
                        return web.Response(status=403)
                    except (OSError, KeyError):
                        return web.Response(status=503)
                    # A queued article can legitimately disappear between two syncs.
                    # Drop stale rows without blocking the rest of the phone's queue.
                    batch = [e for e in batch if e["scope"] != "account" or not e["article"]
                             or e["article"] in allowed]
            result = await execute("append", client, batch)
        elif request.method == "DELETE" and not request.query:
            result = await execute("erase", client)
        elif (request.path == "/v1/summary" and set(request.query) == {"scope"}
              and len(request.query.getall("scope")) == 1):
            scope = request.query["scope"]
            if not analytics_db.SCOPE.fullmatch(scope):
                return web.Response(status=400)
            if scope == "account" and summary_cards is not None:
                # Re-read the current grants and library even when the phone has
                # an old snapshot. Never fall back to unfiltered history on error.
                try:
                    async with read_lock:
                        cards = await asyncio.to_thread(summary_cards, request["account_id"])
                except PermissionError as exc:
                    if exc.errno is not None:  # Filesystem access failed.
                        return web.json_response({"error": "feed_unavailable"}, status=503)
                    return web.json_response({"error": "access_denied"}, status=403)
                except (OSError, ValueError, TypeError, KeyError, RecursionError):
                    return web.json_response({"error": "feed_unavailable"}, status=503)
                if not cards and directory is None:
                    return web.json_response({"error": "access_denied"}, status=403)
                result = await execute("account_summary", client, cards)
            else:
                result = await execute("summary", client, scope)
        elif (request.method == "GET" and request.path == "/v1/events" and set(request.query) == {"after"}
              and len(request.query.getall("after")) == 1):
            cursor = request.query["after"]
            if not re.fullmatch(r"[0-9]{1,19}", cursor) or int(cursor) > 2**63 - 1:
                return web.Response(status=400)
            result = await execute("export", client, int(cursor))
        else:
            return web.Response(status=400)
        return web.json_response(result)

    # Do not let malformed requests, headers or access logs expose client credentials.
    logger = logging.getLogger("install_knowledge.requests")
    logger.disabled = True
    app = web.Application(client_max_size=MAX_BATCH_BYTES + 1, logger=logger,
                          middlewares=[authenticate], handler_args={"auto_decompress": False})
    app.cleanup_ctx.append(lifecycle)
    if login is not None:
        if revoke is None:
            raise ValueError("Login requires revocable sessions")
        app.router.add_post("/v1/login/start", sign_in)
        app.router.add_post("/v1/login/finish", sign_in)
        app.router.add_post("/v1/logout", logout)
    if directory is not None:
        app.router.add_get("/v1/preferences", preferences, allow_head=False)
        app.router.add_post("/v1/preferences", preferences)
    app.router.add_get("/v1/feed", serve, allow_head=False)
    app.router.add_get("/v1/search", serve, allow_head=False)
    app.router.add_get("/v1/summary", analytics, allow_head=False)
    app.router.add_get("/v1/feedback", feedback, allow_head=False)
    app.router.add_post("/v1/feedback", feedback)
    app.router.add_get("/v1/events", analytics, allow_head=False)
    app.router.add_post("/v1/events", analytics)
    app.router.add_delete("/v1/events", analytics)
    return app


if __name__ == "__main__":
    from accounts import Accounts
    from panel import ingress_context

    os.umask(0o077)
    options = json.loads((DATA / "options.json").read_text(encoding="utf-8"))
    from login import Login
    accounts = Accounts(options, FEED.parent, DEFAULT_FEED, validate, db_path=DATA / "accounts.sqlite3")
    context, fingerprint = tls_context(options)
    login = Login(accounts, endpoint_binding(options, fingerprint))
    app = create_app(None, resolve=accounts.resolve, feed_provider=accounts.feed,
                     summary_cards=accounts.cards, login=login, revoke=accounts.revoke, directory=accounts)
    app.cleanup_ctx.append(ingress_context(accounts, DATA / "analytics.sqlite3", fingerprint))
    print("Install Knowledge the APP • HTTPS 8765 • feed and analytics ready")
    print("SHA-256 (DER):", fingerprint, flush=True)
    web.run_app(app, host="0.0.0.0", port=8765, ssl_context=context,
                access_log=None, print=None, shutdown_timeout=5)
