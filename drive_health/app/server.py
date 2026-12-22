"""Drive Health Ingress. There is deliberately no command or device path API."""
from __future__ import annotations

import json
import mimetypes
import os
from pathlib import Path
import re
import signal
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from discovery import Discovery
from monitor import Monitor

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config.yaml" if (ROOT / "config.yaml").exists() else ROOT.parent / "config.yaml"
VERSION = re.search(r'^version:\s*"([\d.]+)"', CONFIG.read_text(), re.M)[1]
FILES = {"/" + name: name for name in (
    "app.js", "styles.css", "dm-sans-latin.woff2", "dm-sans-latin-ext.woff2", "dm-sans-LICENSE.txt"
)}
FILES["/"] = "index.html"
INGRESS = "172.30.32.2"


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *_):
        pass

    def reply(self, status, body, mime="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime if mime.startswith("font/") else mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'self'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.client_address[0] != INGRESS:
            return self.reply(403, dict(error="forbidden"))
        path = urlsplit(self.path).path
        if path in FILES:
            file = ROOT / "static" / FILES[path]
            return self.reply(200, file.read_bytes(), mimetypes.guess_type(file)[0] or "application/octet-stream")
        if path == "/api/state":
            return self.reply(200, dict(version=VERSION, **self.server.monitor.state()))
        self.reply(404, dict(error="not_found"))

    def do_POST(self):
        if self.client_address[0] != INGRESS or self.headers.get("X-Drive-Health") != "1":
            return self.reply(403, dict(error="forbidden"))
        try:
            if (self.path not in ("/api/refresh", "/api/settings", "/api/rebind")
                    or self.headers.get_content_type() != "application/json"
                    or "Transfer-Encoding" in self.headers):
                raise ValueError
            length = int(self.headers.get("Content-Length", -1))
            if not 0 < length <= 2048:
                raise ValueError
            payload = json.loads(self.rfile.read(length))
            self.server.monitor.request(self.path[5:], payload)
        except (ValueError, TypeError, RecursionError):
            return self.reply(400, dict(error="invalid_request"))
        except RuntimeError as error:
            reason = str(error) if str(error) in ("busy", "identity_changed") else "busy"
            return self.reply(409, dict(error=reason))
        except OSError:
            return self.reply(503, dict(error="save_failed"))
        self.reply(200, dict(ok=True))


def main():
    os.umask(0o077)
    mqtt = Discovery()
    monitor = Monitor(Path("/data"), mqtt)
    server = ThreadingHTTPServer(("0.0.0.0", 8099), Handler)
    server.monitor = monitor

    def stop(*_):
        raise SystemExit

    signal.signal(signal.SIGTERM, stop)
    try:
        mqtt.start()
        threading.Thread(target=monitor.run, daemon=True).start()
        print(f"Drive Health {VERSION} ready for Ingress.", flush=True)
        server.serve_forever()
    finally:
        monitor.stopping.set()
        monitor.wake.set()
        server.server_close()
        mqtt.stop()


if __name__ == "__main__":
    main()
