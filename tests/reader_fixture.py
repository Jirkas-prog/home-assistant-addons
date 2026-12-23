"""Loopback-only backend for the nested Ingress browser test. No production config."""
import asyncio
import base64
import json
from pathlib import Path
import sys
import tempfile

import aiohttp
from aiohttp import web

sys.path.insert(0, "/opt/install_knowledge")
import accounts
import analytics_db
import panel
import reader
import server


USERS = {"alex": "a" * 32, "sam": "b" * 32, "kim": "c" * 32}
PREFIX = "/api/hassio_ingress/QA_reader-01/"


async def serve(temp):
    # The proxy and the real add-on run in the same container with --network=none.
    panel.SUPERVISOR_IP = "127.0.0.1"
    db = temp / "analytics.sqlite3"
    analytics_db.transaction(db, "init")
    # Separate external sources for directory tests. Neither source is granted
    # to the readers, and their card IDs cannot overlap the starter collection.
    samples = (("rf", "RF", "Převod frekvence", "Kolik kHz je 4 MHz?", "4 000 kHz."),
               ("svet", "Mapy", "Měřítko mapy", "Co odpovídá 1 cm v měřítku 1 : 100?", "Jeden metr."))
    for folder, topic, title, question, answer in samples:
        path = temp / folder
        path.mkdir()
        card = {"id": "fixture-" + folder, "topic": topic, "title": title, "summary": title,
                "body": question, "question": question, "answer": answer,
                "sources": [{"title": "QA", "url": "https://fixture.invalid/" + folder}]}
        (path / "feed.json").write_text(json.dumps({"version": 1, "articles": [card]}), encoding="utf-8")
    opts = {"accounts": [
        {"id": uid, "folders": "starter-rf,starter-world", "ha_user_id": ha}
        for uid, ha in USERS.items()
    ]}
    library = accounts.Accounts(opts, temp, server.DEFAULT_FEED, server.validate,
                                db_path=temp / "directory.sqlite")
    app = panel.create_panel(library, db, "d" * 64)
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=2)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        host, port = runner.addresses[0]
        assert host == "127.0.0.1"
        base = f"http://{host}:{port}"

        async def handle(client, message):
            uid = message["user"]
            ha = USERS[uid]
            if message["op"] == "inspect":
                # This channel exists only on stdin. The browser has no endpoint for it.
                state = reader.state(library, db, uid)
                summary = analytics_db.transaction(db, "account_summary",
                    analytics_db.account_digest(uid), state["articles"])
                return {"state": state, "summary": summary, "history": analytics_db.history(db, uid)}
            assert message["op"] == "request"
            path = message["path"]
            assert path.startswith("/") and not path.startswith("//") and "?" not in path
            method = message["method"]
            assert method in ("GET", "POST")
            headers = {k: v for k, v in message["headers"].items() if k in (
                "content-type", "sec-fetch-site", "sec-fetch-mode", "sec-fetch-dest", "origin", "user-agent")}
            headers.update({"X-Remote-User-Id": ha, "X-Remote-User-Groups": "system-admin",
                            "X-Ingress-Path": PREFIX.rstrip("/")})
            async with client.request(method, base + path, headers=headers,
                                      data=base64.b64decode(message["body"]) if method == "POST" else None,
                                      allow_redirects=False) as response:
                return {"status": response.status,
                        "headers": {k.lower(): v for k, v in response.headers.items()
                                    if k.lower() not in ("connection", "transfer-encoding", "content-length")},
                        "body": base64.b64encode(await response.read()).decode("ascii")}

        async with aiohttp.ClientSession(trust_env=False, cookie_jar=aiohttp.DummyCookieJar(),
                                         timeout=aiohttp.ClientTimeout(total=10)) as client:
            # One request per line keeps the ephemeral Python listener private.
            while line := await asyncio.to_thread(sys.stdin.buffer.readline):
                message = json.loads(line)
                if message == {"op": "close"}:
                    break  # Docker Desktop may keep a pipe open after the client exits.
                response = await handle(client, message)
                print(json.dumps(response, ensure_ascii=True, separators=(",", ":")), flush=True)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir="/tmp") as workdir:
        asyncio.run(serve(Path(workdir)))
