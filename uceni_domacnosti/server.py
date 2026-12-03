"""Admin-only ingress application. All voice execution stays in native Assist."""
import json
import os
import re
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib import error, request
from urllib.parse import urlsplit

from core import Core
from db_backup import ManualBackup, send_database
from learning import Learning
from rules import TeachingError


ROOT=Path(__file__).parent
STATIC={"":("index.html","text/html"),"index.html":("index.html","text/html"),
        "style.css":("style.css","text/css"),"app.js":("app.js","text/javascript"),
        "devices.js":("devices.js","text/javascript"),"database_download.js":("database_download.js","text/javascript"),
        "icon.png":("icon.png","image/png")}


def unique_fields(pairs):
    result=dict(pairs)
    if len(result)!=len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def optional_paraphrase(options):
    model=options.get("llm_model","").strip()
    if not model:
        return None
    address=options.get("llm_base_url","").rstrip("/")
    url=urlsplit(address)
    if (url.scheme not in {"http","https"} or not re.fullmatch(r"[a-z0-9-]*omniroute",url.hostname or "")
            or url.username or url.password or url.path not in {"/v1","/api/v1"} or url.query or url.fragment):
        raise ValueError("Invalid internal OmniRoute base URL")
    class NoRedirect(request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):
            return None
    opener=request.build_opener(request.ProxyHandler({}),NoRedirect())
    def paraphrase(text,catalog,existing):
        system=("Rewrite the Czech correction as one or more Czech sentences in the form "
                "'Když řeknu EXACT ORIGINAL VOICE PHRASE, rozsviť LIGHT' or '..., zhasni LIGHT'. "
                "Only rephrase clear requests about the supplied lights. Keep every phrase and action. "
                "Separate rules with a period. If uncertain, answer '?'. Return plain text only.")
        prompt={"room":catalog["name"],"lights":list(catalog["names"].values()),
                "current_phrases":[r["phrase"] for r in existing],"message":text}
        body={"model":model,"messages":[{"role":"system","content":system},{"role":"user","content":json.dumps(prompt,ensure_ascii=False)}],
              "temperature":0,"max_tokens":450,"stream":False}
        headers={"Content-Type":"application/json"}
        if options.get("llm_api_key"):
            headers["Authorization"]="Bearer "+options["llm_api_key"]
        req=request.Request(address+"/chat/completions",data=json.dumps(body).encode(),headers=headers)
        try:
            with opener.open(req,timeout=15) as result:
                content=json.loads(result.read(48_000))["choices"][0]["message"]["content"]
                if not isinstance(content,str) or len(content)>1200:
                    raise ValueError()
                return content
        except (OSError,ValueError,TypeError,KeyError,IndexError):
            raise TeachingError("OmniRoute neodpověděl. Použijte tvar „Když řeknu …, rozsviť …“.",
                                "OmniRoute did not answer. Use the Czech form “Když řeknu …, rozsviť …”.") from None
    return paraphrase


class Handler(BaseHTTPRequestHandler):
    def send(self,status,data,mime="application/json",filename=None):
        if mime=="application/json":
            data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",mime+("; charset=utf-8" if mime.startswith("text/") or mime=="application/json" else ""))
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(data)))
        if filename:
            self.send_header("Content-Disposition",'attachment; filename="'+filename+'"')
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self,method):
        en=self.headers.get("Accept-Language","cs").lower().startswith("en")
        if self.client_address[0]!="172.30.32.2" or self.headers.get("Sec-Fetch-Site")=="cross-site":
            self.send(403,{"error":"Ingress only."});return
        path=urlsplit(self.path).path.removeprefix("/")
        app=self.server.learning
        try:
            if method=="GET" and path in STATIC:
                file,mime=STATIC[path]
                self.send(200,(ROOT/file).read_bytes(),mime);return
            if method=="GET" and path=="api/state":
                self.send(200,app.state());return
            if method=="GET" and path=="api/database":
                send_database(self,app);return
            if method=="GET" and path=="api/manual-backup":
                self.send(200,self.server.manual_backup.status());return
            if method=="GET" and path=="api/manual-backup/file":
                self.server.manual_backup.download(self);return
            if method=="GET" and path=="api/export":
                self.send(200,app.export(),filename="learned-home-records.json");return
            if method=="GET" and path=="api/health":
                exists=app.core.resource() is not None
                if app.catalog:
                    app.core.validate_exposure(app.catalog["entities"])
                self.send(200,{"core":True,"automation_present":exists,"configured":bool(app.catalog)});return
            if method!="POST" or path not in {"api/chat","api/restore","api/confirm","api/discard","api/preview","api/import","api/record","api/manual-backup"}:
                self.send(404,{"error":"Not found."});return
            size=int(self.headers.get("Content-Length","0"))
            limit=512*1024 if path=="api/import" else 12000
            if self.headers.get_content_type()!="application/json" or not 1<=size<=limit:
                raise ValueError()
            body=json.loads(self.rfile.read(size),object_pairs_hook=unique_fields)
            if not isinstance(body,dict):
                raise ValueError()
            if path=="api/chat":
                result=app.chat(body,en)
            elif path=="api/manual-backup":
                result=self.server.manual_backup.save(body)
            elif path=="api/record":
                result=app.edit_record(body,en)
            elif path=="api/import":
                result=app.import_document(body,en)
            elif path=="api/restore":
                result=app.restore(body,en)
            elif path=="api/confirm":
                result=app.confirm(body)
            elif path=="api/discard":
                result=app.discard(body)
            else:
                result=app.preview(body.get("text"),en)
            self.send(200,result)
        except TeachingError as exc:
            self.send(exc.status,{"error":exc.en if en else exc.cs})
        except (ValueError,TypeError,UnicodeError,RecursionError):
            self.send(400,{"error":"Invalid request." if en else "Neplatný požadavek."})
        except (OSError,sqlite3.Error):
            self.send(503,{"error":"Storage unavailable." if en else "Úložiště není dostupné."})

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def log_message(self,*args):
        return


if __name__=="__main__":
    data=Path("/data")
    options=json.loads((data/"options.json").read_text(encoding="utf-8"))
    app=Learning(data/"learning.sqlite",options,Core(os.environ.get("SUPERVISOR_TOKEN")),optional_paraphrase(options))
    def recover():
        while True:
            try:
                app.finish()
            except (TeachingError,sqlite3.Error,OSError):
                pass
            threading.Event().wait(45)
    threading.Thread(target=recover,daemon=True).start()
    server=ThreadingHTTPServer(("0.0.0.0",8099),Handler)
    server.learning=app
    server.manual_backup=ManualBackup(app)
    server.serve_forever()
