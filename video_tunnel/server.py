import base64
import html
import ipaddress
import json
import os
import re
import secrets
import socket
import subprocess
import tempfile
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

APPS = Path("/app_configs")
BUNDLE = Path(__file__).resolve().parent
MARKER = "video-tunnel-managed-v1"
NAME = "video-tunnel"
TOKEN = secrets.token_urlsafe(32)
LOCK = threading.Lock()
KNOWN = {".owner", "route.py", "isolation.py", "client", "peer.json", "last.json"}

def targets():
    return sorted(p.name for p in APPS.glob("*_immich") if not p.is_symlink() and p.is_dir()
                  and re.fullmatch(r"[a-z0-9_]+", p.name))

def managed(slug, create=False):
    if slug not in targets():
        raise ValueError("Vyber nainstalovaný Immich.")
    target = APPS / slug / NAME
    if target.is_symlink():
        raise ValueError("Cílová cesta je odkaz.")
    if not target.exists():
        if not create:
            return None
        target.mkdir(mode=0o700)
        atomic(target / ".owner", MARKER.encode(), 0o600)
    marker = target / ".owner"
    if marker.is_symlink() or not marker.is_file() or marker.read_text() != MARKER:
        raise ValueError("Složku již používá jiná aplikace.")
    if any(f.is_symlink() for f in target.iterdir()):
        raise ValueError("Ve složce tunelu je neočekávaný odkaz.")
    return target

def atomic(path, content, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            os.chmod(tmp, mode)
            out.write(content)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)

def pairing(code):
    if not code.startswith(("VT1.", "VT2.")):
        raise ValueError("Vlož celý párovací údaj z aplikace.")
    try:
        address, secret = base64.b64decode(code[4:],validate=True).decode("ascii").split("|")
        host, port = address.rsplit(":",1)
        ip = ipaddress.IPv4Address(host)
        networks = ("100.64.0.0/10",) if code.startswith("VT2.") else ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")
        if not any(ip in ipaddress.ip_network(n) for n in networks):
            raise ValueError()
        if not 1024 <= int(port) <= 65535 or not re.fullmatch(r"[A-Za-z0-9+/=]{40,64}",secret):
            raise ValueError()
        if code.startswith("VT2.") and len(base64.b64decode(secret,validate=True)) != 32:
            raise ValueError()
        return dict(address=f"{ip}:{int(port)}",secret=secret,enabled=True)
    except (ValueError, UnicodeError) as error:
        raise ValueError("Neplatná adresa nebo párovací údaj.") from error

def action(form):
    choice = form["action"]
    if choice in ("setup", "local"):
        peer = pairing(form["code"].strip()) if choice == "setup" else None
        target = managed(form["slug"], True)
        if peer is None:
            path = target/"peer.json"
            peer = json.loads(path.read_text()) if path.exists() else {}
            peer["enabled"] = False
        for name in ("route.py","client"):
            atomic(target/name,(BUNDLE/name).read_bytes(),0o700)
        atomic(target/"peer.json",json.dumps(peer).encode(),0o600)
        return "Tunel je připravený. Dokonči krok 3 v nastavení Immichu."
    target = managed(form["slug"])
    if not target:
        raise ValueError("Tento Immich zatím není spárovaný.")
    if choice in ("disable", "resume", "probe"):
        peer = json.loads((target/"peer.json").read_text())
        if choice != "disable" and not peer.get("secret"):
            raise ValueError("Nejdřív vlož párovací údaj z notebooku.")
        if choice == "probe":
            host, port = peer["address"].rsplit(":",1)
            try:
                with socket.create_connection((host,int(port)),timeout=1.5):
                    pass
                result = subprocess.run([target/"client", "-version"], env={
                    "PATH": "/usr/bin:/bin", "HOME": "/nonexistent",
                    "FFMPEG_OVER_IP_CLIENT_ADDRESS":peer["address"],
                    "FFMPEG_OVER_IP_CLIENT_AUTH_SECRET":peer["secret"]},
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=6)
            except (OSError,subprocess.TimeoutExpired):
                return "Notebook nyní neodpovídá. Raspberry může kódovat místně."
            if result.returncode == 0 and b"ffmpeg version" in result.stdout.lower():
                return "Spojení i párovací klíč ověřeny. FFmpeg na notebooku odpověděl."
            return "Ověření na notebooku selhalo. Zkontroluj párovací údaj a dostupnost kodéru."
        peer["enabled"] = choice == "resume"
        atomic(target/"peer.json", json.dumps(peer).encode(), 0o600)
        return "Tunel povolen." if peer["enabled"] else "Tunel pozastaven. Párování je uloženo."
    if choice == "remove":
        if form.get("restored") != "yes" or json.loads((target/"peer.json").read_text()).get("enabled"):
            raise ValueError("Nejdřív odpoj tunel a potvrď obnovení původního nastavení.")
        entries = list(target.iterdir())
        if any(f.name not in KNOWN or not f.is_file() for f in entries):
            raise ValueError("Ve složce jsou další soubory. Zůstala zachována.")
        for f in sorted(entries,key=lambda p:p.name==".owner"):
            f.unlink()
        target.rmdir()
        return "Soubory tunelu byly odebrány."
    raise ValueError("Neznámá akce.")

def page(message=""):
    slugs = targets()
    options = "".join(f"<option>{html.escape(s)}</option>" for s in slugs)
    states = []
    for slug in slugs:
        root = managed(slug)
        state = "Čeká na párování"
        if root and (root/"peer.json").exists():
            peer = json.loads((root/"peer.json").read_text())
            state = ("Spárováno · " + peer["address"] + (" · povoleno" if peer.get("enabled") else " · pozastaveno")) if peer.get("secret") else "Pouze místní FFmpeg"
            if (root/"last.json").exists():
                result = json.loads((root/"last.json").read_text())
                from datetime import datetime, timezone
                when = datetime.fromtimestamp(result["at"],timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                reason = result["reason"]
                if result["engine"] == "Raspberry" and reason in ("TimeoutError","ConnectionRefusedError","ConnectionResetError"):
                    reason = "Notebook byl nedostupný"
                state += f' · {when} · {result["engine"]} · {reason}'
                if result["engine"]=="Notebook":
                    state += f' · {result["seconds"]} s'
        states.append("<li>"+html.escape(slug+" · "+state)+"</li>")
    return ((BUNDLE/"index.html").read_text().replace("@@TOKEN@@",TOKEN).replace("@@SLUGS@@",options)
            .replace("@@STATES@@","".join(states) or "<li>Konfigurační složka doplňku Immich nebyla nalezena.</li>")
            .replace("@@MESSAGE@@",html.escape(message)))

class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        # Supervisor ingress proxy is the only supported entry point.
        return self.client_address[0] == "172.30.32.2"

    def send_page(self,message="",status=200):
        body = page(message).encode()
        self.send_response(status)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path.split("?")[0] != "/":
            return self.send_error(404)
        with LOCK:
            self.send_page()

    def do_POST(self):
        if not self.allowed() or self.path != "/":
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length",0))
            if not 0 < size <= 4096:
                return self.send_error(413)
            form = {k:v[0] for k,v in parse_qs(self.rfile.read(size).decode(),max_num_fields=8).items()}
            if not secrets.compare_digest(TOKEN,form.get("csrf","")):
                return self.send_error(403)
            with LOCK:
                self.send_page(action(form))
        except (ValueError,KeyError,OSError) as exc:
            self.send_page(str(exc),HTTPStatus.BAD_REQUEST)

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0",8099),Handler).serve_forever()
