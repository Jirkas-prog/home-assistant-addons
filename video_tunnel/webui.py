import json
import secrets
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import parse_qs
import studio
import computers
import monitor
import activity
import queue_limit
from pathlib import Path, PurePosixPath, PureWindowsPath


def path_mappings(options):
    mappings = []
    for pair in options.get("windows_paths", []):
        root = PurePosixPath(pair["source"])
        target = PureWindowsPath(pair["destination"])
        if root.is_absolute() and ".." not in root.parts and target.is_absolute() and ".." not in target.parts:
            mappings.append((root,target))
    return sorted(mappings,key=lambda pair:len(pair[0].parts),reverse=True)

def encoders(core):
    out=[]
    book=computers.registry()
    plans=book["plans"]
    for slug in core.targets():
        row=dict(slug=slug,paired=False,enabled=False,address=None,last=None,installed=False,order=plans.get(slug,{}).get("order",[]))
        plan=plans.get(slug,{"order":[],"enabled":False})
        row.update(localLimit=plan.get("localLimit",1),localPosition=plan.get("localPosition",0),
                   totalLimit=computers.total_slots(plan,book["peers"]),queueWrites=queue_limit.writable(slug),
                   queuePort=studio.read("queue-connections",{}).get(slug,{}).get("port",8080),
                   queueSync=queue_limit.states.get(slug,{"status":"unlinked"}))
        try:
            root=core.managed(slug)
            if root and (root/"peer.json").exists():
                peer=json.loads((root/"peer.json").read_text())
                row.update(installed=True,paired=bool(peer.get("secret")),enabled=bool(peer.get("enabled")),address=peer.get("address"))
                if (root/"last.json").exists():
                    last=json.loads((root/"last.json").read_text())
                    row["last"]={k:last.get(k) for k in ("at","engine","reason","seconds","peer_name","attempts")}
        except (OSError,ValueError,KeyError):
            row["issue"]=True
        out.append(row)
    return out

def snapshot(core):
    return {"encoders":encoders(core),"watchdogs":{k:studio.read("agent-"+k,{}) for k in studio.GUARDS}}

def state(core):
    with studio.LOCK:
        return dict(studio.config(),**snapshot(core),results=studio.read("results",{}),peers=computers.public(computers.registry()))

def handle(core,req):
    op=req["action"]
    if op in ("connectQueue","disconnectQueue","generateKey","queueWrites"):
        slug=req.get("slug")
        if slug not in core.targets() or slug not in computers.registry()["plans"]:
            raise ValueError("invalid")
        if op=="connectQueue":
            queue_limit.connect(slug,req.get("port"),req.get("key"))
        elif op=="generateKey":
            return {"message":queue_limit.generate(slug,req.get("port"),req.get("email"),req.get("password"))}
        elif op=="queueWrites":
            queue_limit.allow(slug,req.get("enabled"))
        else:
            queue_limit.disconnect(slug)
        return {"message":"saved"}
    if op=="skipVideo":
        folders=[core.managed(slug) for slug in computers.registry()["plans"]]
        if not activity.request_skip(filter(None,folders),req.get("id")):
            raise ValueError("videoFinished")
        return {"message":"skipRequested"}
    if op in ("pair","renamePeer","forgetPeer","probePeer","samplePeer","setDrain","routing","remove"):
        return computers.change(core,req)
    if op=="run":
        return {"result":studio.execute(req.get("id"),lambda:snapshot(core))}
    return {"id":studio.change(op,req)}

def live_status(book, readings):
    """Local video progress and the last authenticated PC response have independent clocks."""
    peers = book["peers"]
    result = monitor.live.snapshot(peers)
    try:
        progress = readings(book)
    except (OSError, sqlite3.Error):
        progress = {}
    for key, row in result.items():
        if key in progress:
            row.update(activity=progress[key], activityStale=False)
        else:
            # The UI timestamps its last good sample. Never return an older sample as fresh.
            row.pop("activity", None)
            row["activityStale"] = True
    return result


def conversions(core, book, mappings, compact=False):
    data = {}
    for slug in book["plans"]:
        data[slug] = {"stale": True}
        try:
            folder = core.managed(slug)
            if not folder:
                continue
            row = activity.snapshots([folder], ["@local"], all_videos=True, mappings=mappings).get("@local")
            if row is not None:
                if compact:
                    fields = ("id", "name", "duration", "position", "elapsed", "eta", "peer", "skipping", "canSkip")
                    row = {"videos": [{k: v.get(k) for k in fields} for v in row["videos"]]}
                data[slug] = row
        except (OSError, ValueError, sqlite3.Error):
            continue
    return data


def summary(core, book):
    """Project only the telemetry needed on the overview, with no per-video reads."""
    peer_fields = ("state", "healthy", "verifiedAgeSec", "rttMs", "retrying", "activitySynced",
                   "activityStale", "ready", "jobs", "send", "receive", "localDrain", "remoteDrain", "streams")
    peers = {key: {field: row[field] for field in peer_fields if field in row}
             for key, row in monitor.live.snapshot(book["peers"]).items()}
    limits = {slug: queue_limit.states.get(slug, {}).get("actual") for slug in book["plans"]}
    encoders = {}
    for slug in book["plans"]:
        encoders[slug] = {"stale": True}
        try:
            folder = core.managed(slug)
            if folder:
                counts = activity.running_counts(folder)
                encoders[slug] = {"counts": {key: count for key, count in counts.items()
                                             if key == "@local" or key in book["peers"]}}
        except (OSError, ValueError, sqlite3.Error):
            continue
    with studio.LOCK:
        cfg = studio.config()
        results = studio.read("results", {})
    guards = {}
    for key, (default_minutes, _, _) in studio.GUARDS.items():
        policy = cfg.get("guards", {}).get(key, {})
        report = studio.read("agent-" + key, {})
        guards[key] = {field: report.get(field) for field in
                       ("seen", "state", "mode", "count", "active", "waiting", "poll_seconds")}
        guards[key].update(enabled=policy.get("enabled", False), minutes=policy.get("minutes", default_minutes))
    scripts = {}
    for key, script in cfg.get("scripts", {}).items():
        last = results.get(key, {})
        scripts[key] = dict(name=script.get("name"), enabled=script.get("enabled", False),
                            interval=script.get("interval"), at=last.get("at"), ok=last.get("ok"))
    return dict(peers=peers, limits=limits, encoders=encoders, guards=guards, scripts=scripts)


def local_activity(core, book, mappings, slug):
    if slug not in book["plans"]:
        raise ValueError("invalid")
    try:
        folder = core.managed(slug)
        if folder:
            view = activity.snapshots([folder], ["@local"], mappings=mappings).get("@local")
            if view is not None:
                # The existing conversions endpoint uses @local as a global history viewer.
                view["history"] = [row for row in view["history"] if row["peer"] == "@local"]
                return view
    except (OSError, ValueError, sqlite3.Error):
        pass
    return {"stale": True}


def serve(core):
    options = Path("/data/options.json")
    mappings = path_mappings(json.loads(options.read_text())) if options.exists() else []
    class Handler(BaseHTTPRequestHandler):
        def allowed(self):
            return self.client_address[0]=="172.30.32.2"

        def reply(self,status,content,mime):
            self.send_response(status)
            for key,val in {"Content-Type":mime,"Content-Length":str(len(content)),"Cache-Control":"no-store",
                            "Referrer-Policy":"no-referrer","X-Content-Type-Options":"nosniff",
                            "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'"} .items():
                self.send_header(key,val)
            self.end_headers()
            self.wfile.write(content)

        def json(self,status,value):
            self.reply(status,json.dumps(value,ensure_ascii=False).encode(),"application/json; charset=utf-8")

        def do_GET(self):
            if not self.allowed(): return self.send_error(403)
            path, _, query = self.path.partition("?")
            if path=="/api/summary":
                return self.json(200, summary(core, computers.registry()))
            if path=="/api/local":
                try:
                    slugs = parse_qs(query, keep_blank_values=True, max_num_fields=8).get("slug", [])
                    if len(slugs) != 1 or not slugs[0]:
                        raise ValueError("invalid")
                    return self.json(200, local_activity(core, computers.registry(), mappings, slugs[0]))
                except ValueError:
                    return self.json(400, {"error": "invalid"})
            if path=="/api/live":
                return self.json(200,live_status(computers.registry(), readings))
            if path=="/api/overview":
                book=computers.registry()
                peers=monitor.live.snapshot(book["peers"])
                for row in peers.values():
                    row.pop("activity", None)
                limits={slug:queue_limit.states.get(slug,{}).get("actual") for slug in book["plans"]}
                return self.json(200,dict(peers=peers,limits=limits,encoders=conversions(core,book,mappings,compact=True)))
            if path=="/api/conversions":
                return self.json(200,conversions(core,computers.registry(),mappings))
            if path=="/api/state": return self.json(200,state(core))
            files={"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),"/pairing.js":("pairing.js","text/javascript"),"/controls.js":("controls.js","text/javascript"),"/style.css":("style.css","text/css")}
            for asset in ("companion.css","companion.js","overview.js","shell.js","shell.css",
                          "devices.js","devices.css","automations.js","automations.css","rules.js","rules.css"):
                files["/"+asset]=(asset,"text/css" if asset.endswith(".css") else "text/javascript")
            if path not in files: return self.send_error(404)
            name,mime=files[path]
            body=(core.BUNDLE/name).read_bytes()
            if path=="/": body=body.replace(b"@@TOKEN@@",core.TOKEN.encode())
            self.reply(200,body,mime+"; charset=utf-8")

        def do_POST(self):
            if not self.allowed() or self.path!="/api/action" or not secrets.compare_digest(core.TOKEN,self.headers.get("X-Expander-Token","")):
                return self.send_error(403)
            try:
                size=int(self.headers.get("Content-Length",0))
                if not 0<size<=65536: return self.send_error(413)
                req=json.loads(self.rfile.read(size))
                if not isinstance(req,dict): raise ValueError("invalid")
                self.json(200,handle(core,req))
            except (ValueError,KeyError,TypeError,OSError,sqlite3.Error) as exc:
                code=str(exc)
                if code not in ("busy","params","invalid","peerName","peerDuplicate","peerInUse","routingInvalid","videoFinished","queueConnectFailed","queueRestoreFailed","queueLoginFailed","queuePermissions"):
                    code="actionFailed"
                self.json(400,{"error":code})

    def readings(book):
        folders = {}
        missing = set()
        for slug, plan in book["plans"].items():
            try:
                folder = core.managed(slug)
            except (OSError,ValueError):
                folder = None
            if folder:
                folders[folder] = plan.get("order", [])
            else:
                missing.update(plan.get("order", []))
        rows = activity.snapshots(folders, book["peers"], mappings=mappings, folder_peers=folders)
        return {key: row for key, row in rows.items() if key not in missing or row["videos"]}

    computers.initialize(core)
    threading.Thread(target=queue_limit.run,args=(core,),daemon=True).start()
    def peer_skip(book,key,job):
        folders=(core.managed(slug) for slug,plan in book["plans"].items() if key in plan["order"])
        activity.request_skip(filter(None,folders),job,peer=key)

    threading.Thread(target=monitor.live.run,args=(computers.registry,readings,peer_skip),daemon=True).start()
    threading.Thread(target=studio.scheduler,args=(lambda:snapshot(core),),daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0",8099),Handler).serve_forever()
