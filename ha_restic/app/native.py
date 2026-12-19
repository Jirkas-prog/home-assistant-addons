"""Read-only local integration. No HA Core API token or host port is required."""
from io import BytesIO
from pathlib import Path
import re
import secrets
import threading
import time
from zipfile import ZipFile, ZIP_DEFLATED

import supervisor
from storage import read_json, save
from telemetry import SENSORS, BINARY

DOMAIN = "restic_backup"
COMPONENT_FILES = (
    "__init__.py", "api.py", "binary_sensor.py", "config_flow.py", "const.py",
    "entity.py", "icons.json", "manifest.json", "sensor.py", "strings.json", "translations/cs.json", "translations/en.json",
)


def integration_archive(root):
    """Only distribute the bundled source. Never package state or credentials."""
    base = Path(root) / "custom_components" / DOMAIN
    out = BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as z:
        for name in COMPONENT_FILES:
            path = base / name
            if path.is_symlink() or not path.resolve().is_relative_to(base.resolve()):
                raise ValueError("Invalid integration file")
            z.writestr(f"custom_components/{DOMAIN}/{name}", path.read_bytes())
    return out.getvalue()


class Native:
    def __init__(self, data, snapshot, version):
        self.path = data / "native-pairing.json"
        self.snapshot = snapshot
        self.version = version
        self._stop = threading.Event()
        self._last_request = None
        self._pairing = None
        self._offered = False
        self._error = False

    def _identity(self):
        if self.path.exists():
            record = read_json(self.path)
            if (not isinstance(record, dict)
                    or not re.fullmatch(r"[a-f0-9]{32}", record.get("instance", ""))
                    or not re.fullmatch(r"[a-f0-9]{64}", record.get("token", ""))):
                raise ValueError("Invalid integration identity")
            return {k: record[k] for k in ("instance", "token")}
        identity = {"instance": secrets.token_hex(16), "token": secrets.token_hex(32)}
        save(self.path, identity)
        return identity

    def _offer(self):
        identity = self._identity()
        slug = supervisor._api("/addons/self/info")["slug"]
        if not re.fullmatch(r"(?:[a-f0-9]{8}|local)_ha_restic", slug):
            raise ValueError("Unexpected app slug")
        self._pairing = dict(identity, host=slug.replace("_", "-"), port=8099)
        supervisor._api("/discovery", "POST", {"service": DOMAIN, "config": self._pairing})
        self._offered = True

    def start(self):
        threading.Thread(target=self._run, daemon=True, name="native-discovery").start()

    def _run(self):
        delay = 15
        while not self._stop.is_set():
            try:
                self._offer()
                self._error = False
                return
            except Exception:
                # The scheduler and Ingress remain usable during HA maintenance.
                if not self._error:
                    print("Integration discovery unavailable. Retrying in the background.", flush=True)
                self._error = True
                self._stop.wait(delay)
                delay = min(300, delay * 2)

    def stop(self):
        self._stop.set()

    def authorized(self, header):
        pair = self._pairing
        return bool(pair and header.isascii() and secrets.compare_digest(header, "Bearer " + pair["token"]))

    def pairing(self):
        return dict(self._pairing) if self._pairing else None

    def read(self):
        values = self.snapshot()
        state = {k: values[k] for k in (*SENSORS, *BINARY)}
        self._last_request = time.monotonic()
        return dict(version=self.version, instance=self._pairing["instance"], state=state)

    def info(self):
        last = self._last_request
        if last is not None:
            status = "connected" if time.monotonic() - last < 45 else "unavailable"
        elif self._offered:
            status = "offered"
        else:
            status = "unavailable" if self._error else "waiting"
        return dict(status=status, host=(self._pairing or {}).get("host", ""))
