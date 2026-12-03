from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import date, datetime, time as day_time, timedelta
import codecs
import json
import logging
from pathlib import Path
import sqlite3
import threading
import time
from urllib.parse import parse_qs, quote, urlsplit
from zoneinfo import ZoneInfo

import telemetry
import workspace

ROOT = Path(__file__).resolve().parent
STORE = Path("/data/usage.sqlite")
SOURCE = Path("/sources/db21ed7f_omniroute/storage.sqlite")
JOURNAL = Path("/sources/b498db88_paseo/opencode/usage-modes.tsv")
FILES = {"/":("index.html","text/html"),"/dashboard.css":("dashboard.css","text/css"),
         "/dashboard.js":("dashboard.js","text/javascript"),
         "/model-quotas.js":("model-quotas.js","text/javascript"),
         "/language.js":("language.js","text/javascript"), "/icon.png":("icon.png","image/png"),
         "/results":("results.html","text/html"), "/results.js":("results.js","text/javascript")}
status = {"available":False}


def attach_project_limits(accounts, options_path=Path("/data/options.json"), now=None):
    """Attach the verified AI Studio ceilings to their specific OmniRoute connections."""
    try:
        options = json.loads(options_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    pacific = ZoneInfo("America/Los_Angeles")
    today = (now or datetime.now(pacific)).astimezone(pacific).date()
    reset = datetime.combine(today + timedelta(days=1), day_time.min, pacific)
    by_id = {a["id"]: a for a in accounts if a["provider"] == "gemini"}
    rows = options.get("gemini_limits") if isinstance(options,dict) else None
    if not isinstance(rows,list):
        return
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("connection_id"),str) or not isinstance(row.get("model"),str):
            continue
        account = by_id.get(row["connection_id"])
        if account is None:
            continue
        try:
            observed = date.fromisoformat(row.get("observed_on"))
        except (ValueError, TypeError):
            continue
        if not row["model"].strip() or observed>today or any(type(row.get(k)) is not int or row[k]<0 for k in ("rpm","input_tpm","rpd")):
            continue
        account.setdefault("project_limits", []).append({
            "model": row["model"], "observed": observed.isoformat(),
            "rpm": row["rpm"], "input_tpm": row["input_tpm"], "rpd": row["rpd"],
        })
        account["project_daily_reset"] = reset.isoformat()

def collect():
    previous = None
    while True:
        try:
            telemetry.sync(STORE,telemetry.source_uri(SOURCE),JOURNAL)
            status["available"]=True
            previous=None
        except (OSError,ValueError,sqlite3.Error) as exc:
            status["available"]=False
            message=str(exc)
            if message!=previous:
                logging.warning("Could not refresh usage statistics: %s",message)
                previous=message
        time.sleep(60)

class Dashboard(BaseHTTPRequestHandler):
    def headers_for_body(self, code, length, mime, filename=None):
        self.send_response(code)
        self.send_header("Content-Type", mime if mime.startswith("image/") else mime+"; charset=utf-8")
        self.send_header("Content-Length",str(length))
        if filename is not None:
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(filename, safe=""))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
        self.end_headers()

    def send(self, code, body, mime):
        self.headers_for_body(code, len(body), mime)
        self.wfile.write(body)

    def results(self, req):
        try:
            query = parse_qs(req.query, max_num_fields=2)
            folder = query.get("folder", [""])[0]
            if req.path == "/api/results":
                data = workspace.list_results(folder)
            else:
                name = query.get("name", [""])[0]
                with workspace.open_result(folder, name) as (stream, size):
                    if req.path == "/api/download":
                        self.headers_for_body(200, size, "text/plain", filename=name)
                        remaining = size
                        try:
                            while remaining:
                                chunk = stream.read(min(65536, remaining))
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                                remaining -= len(chunk)
                        except OSError:
                            self.close_connection = True
                        return
                    content = stream.read(workspace.PREVIEW_BYTES + 1)
                    truncated = len(content) > workspace.PREVIEW_BYTES
                    decoder = codecs.getincrementaldecoder("utf-8-sig")(errors="replace")
                    data = {"text": decoder.decode(content[:workspace.PREVIEW_BYTES], final=not truncated),
                            "truncated": truncated}
            self.send(200, json.dumps(data).encode(), "application/json")
        except ValueError:
            self.send(400, b"Invalid result path", "text/plain")
        except (BrokenPipeError, ConnectionResetError):
            return
        except OSError:
            self.send(404, b"Workspace result unavailable", "text/plain")

    def do_GET(self):
        if self.client_address[0]!="172.30.32.2":
            self.send(403,b"Ingress only","text/plain")
            return
        req=urlsplit(self.path)
        if req.path in FILES:
            name,mime=FILES[req.path]
            self.send(200,(ROOT/name).read_bytes(),mime)
        elif req.path in {"/api/results", "/api/preview", "/api/download"}:
            self.results(req)
        elif req.path=="/api/report":
            try:
                q=parse_qs(req.query,max_num_fields=5)
                def arg(key,fallback): return q.get(key,[fallback])[0]
                data=telemetry.dashboard(STORE,arg("span","week"),arg("mode","all"),arg("account",""),int(arg("page","0")),
                                         asof=arg("asof",""),project_options=attach_project_limits)
                data["available"]=status["available"]
                self.send(200,json.dumps(data,ensure_ascii=False,allow_nan=False).encode(),"application/json")
            except ValueError:
                self.send(400,b"Invalid filter","text/plain")
            except sqlite3.Error:
                self.send(503,b"Statistics temporarily unavailable","text/plain")
        else:
            self.send(404,b"Not found","text/plain")

    def log_message(self, fmt, *args):
        return

if __name__=="__main__":
    telemetry.init(STORE)
    threading.Thread(target=collect,daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0",8099),Dashboard).serve_forever()
