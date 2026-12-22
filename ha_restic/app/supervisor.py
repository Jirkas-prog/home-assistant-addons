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
import stat
import tarfile
import tempfile
import time
import zlib
from collections.abc import Callable, Iterable, Mapping
from contextlib import contextmanager
from datetime import datetime, timezone

import direct
from metrics import PhaseProgress
from storage import read_json, regular, save


_BLOCK = 1024 * 1024
_JOB_TIMEOUT = 12 * 60 * 60
_KEY = Path("/data/recovery.key")
_SLUG = re.compile(r"[a-f0-9]{8}")
_OPTIONAL_FOLDERS = frozenset({"media", "share"})


class _NotFound(RuntimeError):
    """Distinguish a missing staging copy from an inaccessible Supervisor."""


@contextmanager
def _request(method, endpoint, payload=None, *, timeout=90):
    """Talk only to the local Supervisor. Never follow redirects with credentials."""
    headers = {"Content-Type": "application/json"}
    connection = http.client.HTTPConnection("supervisor", timeout=timeout)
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
                f"Previous unencrypted Drive Backup archive {slug} is still on the system disk. "
                "In Settings > System > Backups, save it elsewhere and remove its local copy before retrying."
            )
    # A moved copy, a restored marker or a different backup needs no cleanup.
    marker.unlink(missing_ok=True)


def _wait_for_backup(result, progress, marker, owner, *, export=None):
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
            if export is not None and isinstance(progress, PhaseProgress):
                # Sample the exact random filename already requested, without
                # opening the archive, following links or enumerating the disk.
                path, device = export
                try:
                    info = path.lstat()
                except OSError:
                    pass  # The writer may not have created its file yet.
                else:
                    if info.st_dev == device and stat.S_ISREG(info.st_mode):
                        progress.measure("archive", info.st_size)
            time.sleep(5)
        if not isinstance(slug, str) or not _SLUG.fullmatch(slug):
            raise RuntimeError("Invalid Home Assistant backup slug.")
        return slug
    finally:
        # Write after the job so the normal recovery .tar contains no pending state.
        # A failed job may still have published an incomplete archive.
        if marker is not None and isinstance(slug, str) and _SLUG.fullmatch(slug):
            save(marker, {"slug": slug, "owner": owner})


def _selected_folders(values):
    """Validate once before starting an export, including one-shot iterators."""
    invalid = "Invalid Home Assistant archive folder selection."
    if isinstance(values, (str, bytes, Mapping)):
        raise RuntimeError(invalid)
    selected = set()
    try:
        for folder in values:
            if not isinstance(folder, str) or folder not in _OPTIONAL_FOLDERS or folder in selected:
                raise RuntimeError(invalid)
            selected.add(folder)
    except TypeError as error:
        raise RuntimeError(invalid) from error
    return tuple(sorted(selected))


def _validate_metadata(meta, slug, owner, apps, archive_folders=()):
    if (meta["slug"] != slug or meta["extra"].get("ha_restic_run") != owner
            or meta["type"] != "partial" or meta["protected"] is not False
            or meta["compressed"] is not True):
        raise RuntimeError("Unexpected or encrypted Home Assistant backup.")
    folders = meta["folders"]
    expected = {"ssl", *archive_folders}
    if (not isinstance(folders, list) or len(folders) != len(expected) + 1
            or set(folders) not in (expected | {"apps/local"}, expected | {"addons/local"})
            or not apps.issubset({app["slug"] for app in meta["addons"]})):
        raise RuntimeError("Home Assistant backup is missing applications or folders.")


def _verify_inner(outer, entry, own_app, on_read=None):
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
                                raise RuntimeError("The archived backup recovery key does not match.")
                        required.remove(name)
        while unzipped.read(_BLOCK):
            if on_read is not None:
                on_read(raw.tell())
    if required:
        raise RuntimeError("Missing recovery key or settings in the Home Assistant backup.")


def _verify_archive(path, slug, owner, apps, self_slug, progress=None, *, archive_folders=()):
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
        _validate_metadata(meta, slug, owner, apps, archive_folders)
        # Metadata cannot stand in for the actual members. Require an exact
        # match even if an extra member uses different casing or compression.
        optional = {name for name in entries if name.partition(".")[0].casefold() in _OPTIONAL_FOLDERS}
        if optional != {f"{folder}.tar.gz" for folder in archive_folders}:
            raise RuntimeError("Unexpected media or share folder in the Home Assistant archive.")
        if not meta["homeassistant"]["version"] or meta["homeassistant"]["exclude_database"] is not False:
            raise RuntimeError("Home Assistant configuration or history was omitted.")
        parts = {"homeassistant", *(app["slug"] for app in meta["addons"])}
        parts.update(folder.replace("/", "_") for folder in meta["folders"])
        if not {f"{part}.tar.gz" for part in parts}.issubset(entries):
            raise RuntimeError("Missing data inside the Home Assistant archive.")
        # Count compressed input across members. The outer tar includes headers
        # and padding, and decompressed output can be much larger than either.
        total = sum(entry.size for entry in entries.values())
        checked = 0

        def reading(offset):
            progress.measure("verify", checked + offset, total)

        on_read = reading if isinstance(progress, PhaseProgress) else None
        if on_read:
            on_read(0)
        for name, entry in entries.items():
            _verify_inner(outer, entry, name == f"{self_slug}.tar.gz", on_read)
            checked += entry.size
            if on_read:
                on_read(0)


def _download(directory, slug, size, reserve_bytes, progress):
    with tempfile.NamedTemporaryFile(dir=directory, suffix=".part", delete=False) as output:
        path = Path(output.name)
        try:
            with _request("GET", f"/backups/{slug}/download?location=.local") as response:
                if int(response.getheader("Content-Length", size)) != size:
                    raise RuntimeError("Unexpected size for the Home Assistant archive.")
                copied = 0
                if isinstance(progress, PhaseProgress):
                    progress("Copying Home Assistant backup")
                    progress.measure("copy", copied, size)
                while True:
                    if copied % (64 * _BLOCK) == 0:
                        if shutil.disk_usage(directory).free < size - copied + reserve_bytes:
                            raise RuntimeError("Insufficient space for the Home Assistant archive.")
                        if not isinstance(progress, PhaseProgress):
                            progress(f"Copying Home Assistant backup ({copied * 100 // size}%)")
                    data = response.read(_BLOCK)
                    if not data:
                        break
                    copied += len(data)
                    if copied > size:
                        raise RuntimeError("Excess Home Assistant archive data.")
                    output.write(data)
                    if isinstance(progress, PhaseProgress):
                        progress.measure("copy", copied, size)
                if copied != size:
                    raise RuntimeError("Truncated Home Assistant archive.")
            output.flush()
            os.fsync(output.fileno())
        except BaseException:
            output.close()
            path.unlink(missing_ok=True)
            raise
    return path


def configure_archive(action, target, fingerprint, previous):
    """Only HA owns the credentials, mount configuration and other apps' defaults."""
    if action == "usb":
        if previous and previous["repository"] != fingerprint:
            raise RuntimeError(direct.DISK)
        return direct.usb(_api, target, fingerprint)
    if action == "prepare":
        return direct.prepare(_api, target, fingerprint, previous)
    if action != "verify" or not previous:
        raise ValueError(direct.INVALID)
    direct.verify(_api, target, previous, fingerprint)
    return dict(previous, mode="direct")


def _external_archive(directory, progress, reserve, ensure_space, route, guard, apps, self_slug, stamp, body,
                      on_started, archive_folders, before_export):
    if route["mode"] != "direct" or guard is None:
        raise RuntimeError(direct.PENDING)
    guard()
    progress("Checking the external backup folder")
    target = directory.parent.parent
    workspace = direct.verify(_api, target, route, route["repository"])
    budget = direct.check_capacity(_KEY.parent, workspace, reserve)
    # Finish all estimates and possible retention work before either writer
    # runs. A slow preflight can outlive a mount, so challenge it again.
    if ensure_space is not None and ensure_space(budget):
        guard()
        workspace = direct.verify(_api, target, route, route["repository"])
        direct.check_capacity(_KEY.parent, workspace, reserve)
    initial = directory.stat()
    folder = workspace.stat()
    if initial.st_dev != folder.st_dev:
        raise RuntimeError(direct.DISK)
    owner = body["extra"]["ha_restic_run"]
    location = route["location"]
    path = workspace / f"export-{owner}.tar"
    if os.path.lexists(path):
        raise RuntimeError(direct.BUSY)
    guard()
    progress("Writing the Home Assistant archive directly to the backup disk")
    if isinstance(progress, PhaseProgress):
        progress.measure("archive", 0)
    # Exactly one named Backup mount. Never retry with .local or the HA default.
    if before_export:
        before_export()
    result = _api("/backups/new/partial", "POST", dict(body, location=location, filename=path.name))
    if on_started is not None and isinstance(result.get("job_id"), str) and result["job_id"]:
        on_started()
    slug = _wait_for_backup(result, progress, None, owner, export=(path, initial.st_dev))
    endpoint = f"/backups/{slug}/info"
    info = _api(endpoint)
    _validate_metadata(info, slug, owner, apps, archive_folders)
    places = info["location_attributes"]
    if (set(places) != {location} or places[location]["protected"] is not False
            or not info["homeassistant"] or info["homeassistant_exclude_database"] is not False):
        raise RuntimeError(direct.UNAVAILABLE)
    size = places[location]["size_bytes"]
    destination = directory / f"ha-{stamp}-{slug}.tar"

    def check_file():
        guard()
        if not (os.path.samestat(initial, directory.stat()) and os.path.samestat(folder, workspace.stat())):
            raise RuntimeError(direct.DISK)
        if os.path.lexists(destination):
            raise RuntimeError("Refusing to overwrite an existing Home Assistant archive.")
        file = regular(path).stat()
        if type(size) is not int or size <= 0 or file.st_size != size or file.st_dev != initial.st_dev:
            raise RuntimeError(direct.UNAVAILABLE)
        return file

    before = check_file()
    progress("Verifying Home Assistant backup and recovery key")
    _verify_archive(path, slug, owner, apps, self_slug, progress, archive_folders=archive_folders)
    if shutil.disk_usage(directory).free < reserve:
        raise RuntimeError(direct.FULL)
    current = _api(endpoint)
    _validate_metadata(current, slug, owner, apps, archive_folders)
    after = check_file()
    if (current["location_attributes"] != places or not os.path.samestat(before, after)
            or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
        raise RuntimeError(direct.UNAVAILABLE)
    with path.open("r+b" if os.name == "nt" else "rb") as stream:
        if not os.path.samestat(after, os.fstat(stream.fileno())):
            raise RuntimeError(direct.UNAVAILABLE)
        os.fsync(stream.fileno())
    direct.publish(path, destination)
    # The published archive is outside the HA-managed folder. Refresh metadata
    # only. DELETE by slug could delete a different copy after a concurrent rescan.
    try:
        _api("/backups/reload", "POST", {})
    except (OSError, RuntimeError, ValueError, http.client.HTTPException):
        progress("External archive verified. Refresh the backup list in Home Assistant.")
    return destination


def create_archive(directory: Path, progress: Callable[[str], None], reserve_bytes: int,
                   ensure_space: Callable[[int], bool | None] | None = None, *,
                   route=None, guard=None, on_started=None, archive_folders: Iterable[str] = (),
                   before_export=None) -> Path:
    """Export the system and only explicitly selected media/share folders."""
    archive_folders = _selected_folders(archive_folders)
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
        body = {
            "name": f"Drive Backup {stamp}", "password": None,
            "homeassistant": True, "addons": sorted(apps), "folders": ["ssl", "addons/local", *archive_folders],
            "compressed": True, "homeassistant_exclude_database": False,
            "background": True, "extra": {"ha_restic_run": owner},
        }
        if route is not None:
            return _external_archive(directory, progress, reserve_bytes, ensure_space, route,
                                     guard, apps, self_slug, stamp, body, on_started, archive_folders, before_export)
        progress("Creating Home Assistant system backup")
        if before_export:
            before_export()
        result = _api("/backups/new/partial", "POST", dict(body, location=".local"))
        slug = _wait_for_backup(result, progress, marker, owner)
        endpoint = f"/backups/{slug}"
        info = _api(endpoint + "/info")
        _validate_metadata(info, slug, owner, apps, archive_folders)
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
            _verify_archive(temporary, slug, owner, apps, self_slug, progress, archive_folders=archive_folders)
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
        _validate_metadata(current, slug, owner, apps, archive_folders)
        if current["location_attributes"][".local"] != local:
            raise RuntimeError("Staging backup identity changed.")
        _api(endpoint, "DELETE", {"location": ".local"})
        marker.unlink(missing_ok=True)
    except (OSError, http.client.HTTPException, RuntimeError, ValueError, TypeError, KeyError, AttributeError):
        progress("Verified archive saved. Check Supervisor for a remaining local copy.")
    return destination
