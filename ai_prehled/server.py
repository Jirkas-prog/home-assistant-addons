from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from pathlib import Path
import sqlite3
import threading
import time
from urllib.parse import parse_qs, urlsplit

import telemetry

ROOT = Path(__file__).resolve().parent
STORE = Path("/data/usage.sqlite")
SOURCE = Path("/sources/db21ed7f_omniroute/storage.sqlite")
JOURNAL = Path("/sources/b498db88_paseo/opencode/usage-modes.tsv")
FILES = {"/":("index.html","text/html"),"/dashboard.css":("dashboard.css","text/css"),
         "/dashboard.js":("dashboard.js","text/javascript"),
         "/language.js":("language.js","text/javascript"), "/icon.png":("icon.png","image/png")}
status = {"available":False}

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
    def send(self, code, body, mime):
        self.send_response(code)
        self.send_header("Content-Type", mime if mime.startswith("image/") else mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.client_address[0]!="172.30.32.2":
            self.send(403,b"Ingress only","text/plain")
            return
        req=urlsplit(self.path)
        if req.path in FILES:
            name,mime=FILES[req.path]
            self.send(200,(ROOT/name).read_bytes(),mime)
        elif req.path=="/api/report":
            try:
                q=parse_qs(req.query,max_num_fields=5)
                def arg(key,fallback): return q.get(key,[fallback])[0]
                data=telemetry.dashboard(STORE,arg("span","week"),arg("mode","all"),arg("account",""),int(arg("page","0")),asof=arg("asof",""))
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
