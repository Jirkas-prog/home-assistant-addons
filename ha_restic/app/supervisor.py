"""Export an independently restorable Home Assistant backup through Supervisor."""

from __future__ import annotations

import gzip
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import tarfile
import tempfile
import time
import zlib
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timezone

from storage import read_json, save


_BLOCK = 1024 * 1024
_JOB_TIMEOUT = 12 * 60 * 60
_KEY = Path("/data/recovery.key")
_SLUG = re.compile(r"[a-f0-9]{8}")


class _NotFound(RuntimeError):
    """Distinguish a missing staging copy from an inaccessible Supervisor."""


@contextmanager
def _request(method, endpoint, payload=None):
    """Talk only to the local Supervisor. Never follow redirects with credentials."""
    headers = {"Content-Type": "application/json"}
    connection = http.client.HTTPConnection("supervisor", timeout=90)
    try:
        if address := os.environ.get("SUPERVISOR_SOCKET"):
            connection.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            connection.sock.settimeout(connection.timeout)
            connection.sock.connect(address)
        elif token := os.environ.get("SUPERVISOR_TOKEN"):
            headers["Authorization"] = f"Bearer {token}"
        else:
            raise RuntimeError("Home Assistant Supervisor credentials are missing.")
        body = json.dumps(payload).encode() if payload is not None else None
        connection.request(method, endpoint, body=body, headers=headers)
        with connection.getresponse() as response:
            if response.status == 404:
                raise _NotFound(f"Supervisor {method} {endpoint} failed (HTTP 404).")
            if response.status != 200:
                raise RuntimeError(f"Supervisor {method} {endpoint} failed (HTTP {response.status}).")
            yield response
    finally:
        connection.close()


def _api(path, method="GET", payload=None):
    with _request(method, path, payload) as response:
        result = json.loads(response.read(16 * _BLOCK))
    if result.get("result") != "ok" or not isinstance(result.get("data"), dict):
        raise RuntimeError(f"Supervisor rejected {method} {path}. Check the Supervisor log.")
    return result["data"]


def _job_failed(job):
    # Supervisor may publish an archive even if a single app or folder failed.
    return bool(job.get("errors")) or any(_job_failed(child) for child in job.get("child_jobs", []))


def _check_staging(marker):
    """Never start a second export while our previous copy occupies the SSD."""
    try:
        pending = read_json(marker)
    except FileNotFoundError:
        return
    slug, owner = pending["slug"], pending["owner"]
    if not _SLUG.fullmatch(slug) or not re.fullmatch(r"[a-f0-9]{32}", owner):
        raise RuntimeError("Invalid local Home Assistant export record.")
    try:
        info = _api(f"/backups/{slug}/info")
    except _NotFound:
        pass
    else:
        if (info["slug"] == slug and ".local" in info["location_attributes"]
                and info["extra"].get("ha_restic_run") == owner):
            raise RuntimeError(
                f"Previous unencrypted HA Restic backup {slug} is still on the system disk. "
                "In Settings > System > Backups, save it elsewhere and remove its local copy before retrying."
            )
    # A moved copy, a restored marker or a different backup needs no cleanup.
    marker.unlink(missing_ok=True)


def _wait_for_backup(result, progress, marker, owner):
    job_id = result.get("job_id")
    slug = result.get("slug")
    deadline = time.monotonic() + _JOB_TIMEOUT
    previous_stage = None
    try:
        while job_id:
            if time.monotonic() >= deadline:
                raise RuntimeError("Timed out waiting for the Home Assistant backup. Check Supervisor.")
            # The backup role permits the /info endpoints but not /jobs/<uuid>.
            jobs = _api("/jobs/info")["jobs"]
            job = next((item for item in jobs if item.get("uuid") == job_id), None)
            if job is None:
                if result.get("slug"):
                    break
                raise RuntimeError("Supervisor lost the Home Assistant backup job.")
            slug = job.get("reference") or slug
            if job.get("done") is True:
                if _job_failed(job) or not slug:
                    raise RuntimeError("Home Assistant backup was incomplete. Check the Supervisor log.")
                break
            if job.get("stage") and job["stage"] != previous_stage:
                previous_stage = job["stage"]
                progress(f"Creating Home Assistant backup ({previous_stage})")
            time.sleep(5)
        if not isinstance(slug, str) or not _SLUG.fullmatch(slug):
            raise RuntimeError("Invalid Home Assistant backup slug.")
        return slug
    finally:
        # Write after the job so the normal recovery .tar contains no pending state.
        # A failed job may still have published an incomplete archive.
        if isinstance(slug, str) and _SLUG.fullmatch(slug):
            save(marker, {"slug": slug, "owner": owner})


def _validate_metadata(meta, slug, owner, apps):
    if (meta["slug"] != slug or meta["extra"].get("ha_restic_run") != owner
            or meta["type"] != "full" or meta["protected"] is not False
            or meta["compressed"] is not True):
        raise RuntimeError("Unexpected, partial or encrypted Home Assistant backup.")
    folders = set(meta["folders"])
    if (not {"share", "ssl", "media"} <= folders
            or not folders.intersection({"apps/local", "addons/local"})
            or not apps.issubset({app["slug"] for app in meta["addons"]})):
        raise RuntimeError("Home Assistant backup is missing applications or folders.")


def _verify_inner(outer, entry, own_app):
    """Read through the gzip trailer for its CRC. Never extract files to disk."""
    required = {"data/recovery.key", "data/settings.json"} if own_app else set()
    with outer.extractfile(entry) as raw, gzip.GzipFile(fileobj=raw) as unzipped:
        with tarfile.open(fileobj=unzipped, mode="r|", bufsize=_BLOCK) as inner:
            if own_app:
                for item in inner:
                    name = item.name.removeprefix("./")
                    if name in required and item.isfile() and item.size > 0:
                        if name == "data/recovery.key":
                            if item.size > 4096 or inner.extractfile(item).read() != _KEY.read_bytes():
                                raise RuntimeError("The archived Restic recovery key does not match.")
                        required.remove(name)
        while unzipped.read(_BLOCK):
            pass
    if required:
        raise RuntimeError("Missing recovery key or settings in the Home Assistant backup.")


def _verify_archive(path, slug, owner, apps, self_slug):
    with tarfile.open(path, "r:") as outer:
        entries = {}
        for item in outer:
            name = item.name.removeprefix("./")
            if not item.isfile() or name in entries or "/" in name:
                raise RuntimeError("Invalid Home Assistant archive member.")
            entries[name] = item
        metadata = entries.pop("backup.json")
        if metadata.size > 4 * _BLOCK:
            raise RuntimeError("Invalid Home Assistant backup metadata.")
        with outer.extractfile(metadata) as data:
            meta = json.load(data)
        _validate_metadata(meta, slug, owner, apps)
        if not meta["homeassistant"]["version"] or meta["homeassistant"]["exclude_database"] is not False:
            raise RuntimeError("Home Assistant configuration or history was omitted.")
        parts = {"homeassistant", *(app["slug"] for app in meta["addons"])}
        parts.update(folder.replace("/", "_") for folder in meta["folders"])
        if not {f"{part}.tar.gz" for part in parts}.issubset(entries):
            raise RuntimeError("Missing data inside the Home Assistant archive.")
        for name, entry in entries.items():
            _verify_inner(outer, entry, name == f"{self_slug}.tar.gz")


def _download(directory, slug, size, reserve_bytes, progress):
    with tempfile.NamedTemporaryFile(dir=directory, suffix=".part", delete=False) as output:
        path = Path(output.name)
        try:
            with _request("GET", f"/backups/{slug}/download?location=.local") as response:
                if int(response.getheader("Content-Length", size)) != size:
                    raise RuntimeError("Unexpected size for the Home Assistant archive.")
                copied = 0
                while True:
                    if copied % (64 * _BLOCK) == 0:
                        if shutil.disk_usage(directory).free < size - copied + reserve_bytes:
                            raise RuntimeError("Insufficient space for the Home Assistant archive.")
                        progress(f"Copying Home Assistant backup ({copied * 100 // size}%)")
                    data = response.read(_BLOCK)
                    if not data:
                        break
                    copied += len(data)
                    if copied > size:
                        raise RuntimeError("Excess Home Assistant archive data.")
                    output.write(data)
                if copied != size:
                    raise RuntimeError("Truncated Home Assistant archive.")
            output.flush()
            os.fsync(output.fileno())
        except BaseException:
            output.close()
            path.unlink(missing_ok=True)
            raise
    return path


def create_archive(directory: Path, progress: Callable[[str], None], reserve_bytes: int,
                   ensure_space: Callable[[int], None] | None = None) -> Path:
    """Create, verify and publish a full unencrypted .tar in a validated directory."""
    try:
        disk = directory.stat()
        marker = _KEY.parent / "pending-ha-export.json"
        _check_staging(marker)
        self_slug = _api("/addons/self/info")["slug"]
        apps = {app["slug"] for app in _api("/supervisor/info")["addons"]}
        if not self_slug.endswith("_ha_restic") or self_slug not in apps:
            raise RuntimeError("Unable to identify this app in Supervisor.")
        owner = secrets.token_hex(16)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        progress("Creating full Home Assistant backup")
        result = _api("/backups/new/full", "POST", {
            "name": f"HA Restic {stamp}", "location": ".local", "password": None,
            "compressed": True, "homeassistant_exclude_database": False,
            "background": True, "extra": {"ha_restic_run": owner},
        })
        slug = _wait_for_backup(result, progress, marker, owner)
        endpoint = f"/backups/{slug}"
        info = _api(endpoint + "/info")
        _validate_metadata(info, slug, owner, apps)
        local = info["location_attributes"][".local"]
        size = local["size_bytes"]
        if (not info["homeassistant"] or info["homeassistant_exclude_database"] is not False
                or local["protected"] is not False or type(size) is not int or size <= 0):
            raise RuntimeError("Incomplete or protected local Home Assistant backup.")
        destination = directory / f"ha-{stamp}-{slug}.tar"
        def verify_destination():
            if not os.path.samestat(disk, directory.stat()):
                raise RuntimeError("Backup directory changed during the operation.")
            if os.path.lexists(destination):
                raise RuntimeError("Refusing to overwrite an existing Home Assistant archive.")

        verify_destination()
        if ensure_space is not None:
            ensure_space(size)
            verify_destination()
        temporary = _download(directory, slug, size, reserve_bytes, progress)
        try:
            progress("Verifying Home Assistant backup and recovery key")
            _verify_archive(temporary, slug, owner, apps, self_slug)
            verify_destination()
            temporary.replace(destination)
            if os.name == "posix":
                fd = os.open(directory, os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
        finally:
            temporary.unlink(missing_ok=True)
    except (OSError, EOFError, http.client.HTTPException, tarfile.TarError, zlib.error,
            ValueError, TypeError, KeyError, AttributeError) as error:
        raise RuntimeError(f"Failed to create or verify Home Assistant backup ({type(error).__name__}).") from error

    # Only remove the exact staging copy we created. Other locations are untouched.
    try:
        current = _api(endpoint + "/info")
        if (current.get("slug") != slug or current.get("extra", {}).get("ha_restic_run") != owner
                or current["location_attributes"][".local"] != local):
            raise RuntimeError("Staging backup identity changed.")
        _api(endpoint, "DELETE", {"location": ".local"})
        marker.unlink(missing_ok=True)
    except (OSError, http.client.HTTPException, RuntimeError, ValueError, TypeError, KeyError, AttributeError):
        progress("Verified archive saved. Check Supervisor for a remaining local copy.")
    return destination
