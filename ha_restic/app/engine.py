"""A generation links one independent HA archive to one complete Restic snapshot."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from copy import copy, deepcopy
from datetime import datetime, timezone
from pathlib import Path
import re
import secrets
import shutil
import tempfile
import uuid

from restic import Restic
from retention import Generation, make_room, normal_removals
from storage import (atomic, digest, list_mounts, read_json, regular, save, subdir, same_drive,
                     sync_dir, validate_pair)
from supervisor import create_archive

DEFAULTS = dict(source="", target="", schedule="01:00", enabled=False,
                accepted=False, reserve_gb=50)
GB = 1_000_000_000
APP_FOLDER = "ResticBackup"
MANAGED_FIELDS = {"jobs", "accepted", "enabled", "schedule", "reserve_gb"}
DISK = re.compile(r"/(?:media|share)/[A-Za-z0-9_-]+")
DISK_ERRORS = (ValueError, KeyError, TypeError, OSError, RuntimeError)


def job_list(config):
    """A 0.2.0 pair is active even when the global timer is disabled."""
    if "jobs" in config:
        return config["jobs"]
    if config["source"]:
        return [dict(source=config["source"], target=config["target"], enabled=True)]
    return []


def _managed_config(config):
    if not isinstance(config, dict) or set(config) != MANAGED_FIELDS or not isinstance(config["jobs"], list):
        raise ValueError("Invalid backup jobs")
    config = deepcopy(config)
    seen, sources, targets = set(), set(), set()
    for job in config["jobs"]:
        if not isinstance(job, dict) or set(job) != {"source", "target", "enabled"}:
            raise ValueError("Invalid backup job")
        src, dst = job["source"], job["target"]
        if (not isinstance(src, str) or not DISK.fullmatch(src) or not isinstance(dst, str)
                or (dst and (not DISK.fullmatch(dst) or not dst.startswith("/share/")))
                or type(job["enabled"]) is not bool):
            raise ValueError("Invalid job source or destination")
        if (src, dst) in seen:
            raise ValueError("Duplicate backup job")
        seen.add((src, dst))
        sources.add(src)
        if dst:
            targets.add(dst)
        else:
            job["enabled"] = False
    if sources & targets:
        raise ValueError("A backup disk cannot also be a source.")
    if type(config["enabled"]) is not bool or type(config["accepted"]) is not bool:
        raise ValueError("Invalid backup settings")
    if not any(j["enabled"] for j in config["jobs"]):
        config["enabled"] = False
    first = next((j for j in config["jobs"] if j["target"]), None)
    first = first or next(iter(config["jobs"]), DEFAULTS)
    config.update(source=first["source"], target=first["target"])
    validate_settings(config)
    return config


def _row_sources(row):
    return row.get("sources", [row["source"]])


def validate_settings(config):
    if not isinstance(config, dict) or set(config) not in (set(DEFAULTS), set(DEFAULTS) | {"jobs"}):
        raise ValueError("Invalid settings")
    if (type(config["accepted"]) is not bool or (not config["accepted"] and ("jobs" not in config or config["target"]))
            or type(config["enabled"]) is not bool):
        raise ValueError("Confirm that the backup disk will contain readable secrets.")
    if not isinstance(config["schedule"], str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", config["schedule"]):
        raise ValueError("Invalid schedule")
    if type(config["reserve_gb"]) is not int or not 1 <= config["reserve_gb"] <= 1000:
        raise ValueError("Reserve must be between 1 and 1000 GB.")
    if not all(isinstance(config[k], str) for k in ("source", "target")):
        raise ValueError("Invalid disk selection")


def signature(key, row):
    return hmac.new(key, json.dumps(row, sort_keys=True).encode(), hashlib.sha256).hexdigest()


def generation(row):
    return Generation(row['id'], datetime.fromisoformat(row['time']).astimezone())


def _retention(rows, sources):
    """Plan one target's rotation from its verified manifests, newest first.

    A shared generation survives if any of its sources needs it. A paused or
    detached source keeps its history until it is explicitly included again.
    """
    active = set(sources)
    cohorts = {}
    protected = set()
    versions = []
    for row in rows:
        paths = _row_sources(row)
        if not active.issuperset(paths):
            continue
        version = generation(row)
        versions.append(version)
        for path in paths:
            if path not in cohorts:
                protected.add(version.id)
                cohorts[path] = []
            cohorts[path].append(version)

    # Days and weeks without a backup of this particular source do not count.
    keep = set()
    for versions_for_source in cohorts.values():
        expired = set(normal_removals(versions_for_source))
        keep.update(v.id for v in versions_for_source if v not in expired)
    normal = [v for v in reversed(versions) if v.id not in keep]
    # make_room always leaves its newest element in place. Also withhold
    # other sources' newest copies when assembling the first shared backup.
    pressure = [v for i, v in enumerate(versions) if i == 0 or v.id not in protected]
    return protected, normal, pressure


class Engine:
    def __init__(self, data: Path, log):
        self.data = data
        self.log = log
        self.settings = data / "settings.json"
        self.key = data / "recovery.key"
        self.config = read_json(self.settings, limit=None) if self.settings.exists() else DEFAULTS.copy()
        # Keep the repository binding in the same atomic file as the schedule.
        # It is restored by HA, but is never part of editable UI settings.
        self._fingerprint = self.config.pop("repository_sha256", None)
        self._bindings = self.config.pop("repositories", {})
        if not isinstance(self._bindings, dict):
            raise ValueError("Invalid repository identities in settings.")
        if self._fingerprint is not None:
            self._bindings.setdefault(self.config["target"], self._fingerprint)
        if (any(not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value)
                for value in self._bindings.values())
                or self._bindings.get(self.config["target"]) != self._fingerprint):
            raise ValueError("Invalid repository identity in settings.")
        if "jobs" in self.config:
            self.config = _managed_config({k: self.config[k] for k in MANAGED_FIELDS})
        elif self.config != DEFAULTS:
            validate_settings(self.config)

    def _commit(self, config, fingerprint, bindings=None):
        stored = deepcopy(config)
        if bindings is None:
            bindings = {config["target"]: fingerprint} if fingerprint else {}
        if "jobs" in stored:
            stored["repositories"] = bindings
        if fingerprint is not None:
            stored["repository_sha256"] = fingerprint
        save(self.settings, stored)
        self._bindings = bindings.copy()
        self._fingerprint = fingerprint
        self.config = deepcopy(config)

    def set_schedule(self, enabled, schedule, reserve_gb):
        """A missing drive must not prevent the operator pausing the schedule."""
        config = dict(self.config, enabled=enabled, schedule=schedule, reserve_gb=reserve_gb)
        validate_settings(config)
        if not any(j["enabled"] and j["target"] for j in job_list(config)):
            config["enabled"] = False
        self._commit(config, self._fingerprint, self._bindings)

    def configure(self, config):
        self.setup(config)

    def _view(self, target, sources):
        """A per-operation view keeps other drives and concurrent UI reads isolated."""
        view = copy(self)
        view._sources = tuple(sources)
        view.config = dict(self.config, source=view._sources[0], target=target)
        view._fingerprint = self._bindings.get(target)
        return view

    def _groups(self, target=None, *, active=False):
        groups = {}
        for job in job_list(self.config):
            dst = job["target"]
            if dst and (target is None or dst == target) and (not active or job["enabled"]):
                groups.setdefault(dst, []).append(job["source"])
        if target is not None and not groups:
            raise ValueError("Unknown or inactive backup destination.")
        return groups

    def _setup_mounts(self, config, previous=None):
        mounts = list_mounts()
        for source in getattr(self, "_sources", [config["source"]]):
            validate_pair(mounts, source, config["target"])
            if previous is not None:
                for path in (source, config["target"]):
                    if mounts[path]["dev"] != previous[path]["dev"]:
                        raise RuntimeError("A disk changed during setup. Check both drives.")
            self._readable(source)
        return mounts

    @staticmethod
    def _readable(path):
        source = Path(path)
        if os.path.lexists(source / APP_FOLDER):
            raise RuntimeError("The source drive contains a ResticBackup folder.")
        with os.scandir(source) as entries:
            next(entries, None)  # Reading an empty drive is valid during setup.

    @staticmethod
    def _identity(base):
        repo = subdir(base, "repository", create=False)
        for name in ("keys", "data", "index", "snapshots", "locks"):
            subdir(repo, name, create=False)
        config = regular(repo / "config")
        if not 0 < config.stat().st_size <= 65536:
            raise RuntimeError("Invalid Restic repository configuration.")
        return digest(config)

    def setup_status(self, states=None):
        """Local checks only. An absent bound repository is never a new drive."""
        if states is None:
            states = self.target_status()
        if not states:
            return "waiting" if job_list(self.config) else "new"
        active = self._groups(active=True)
        considered = {states[t] for t in (active or states)}
        return "ready" if "ready" in considered else "pending" if "pending" in considered else "offline"

    def target_status(self):
        active = self._groups(active=True)
        return {t: self._view(t, active.get(t, sources))._status()
                for t, sources in self._groups().items()}

    def _status(self):
        try:
            self._setup_mounts(self.config)
            target = Path(self.config["target"])
            if not self._fingerprint and not os.path.lexists(target / APP_FOLDER):
                return "pending"
            base = self._base()
            if not self._fingerprint and not os.path.lexists(base / "repository" / "config"):
                return "pending"
            if not self._fingerprint:
                self._identity(base)
            for name in ("HA", "history"):
                subdir(base, name, create=False)
            regular(base / "RECOVERY.txt")
            return "ready" if self._fingerprint else "pending"
        except (ValueError, RuntimeError, OSError):
            return "offline"

    def _verify_setup(self, base, key):
        """Never adopt unrelated data or silently initialize a broken repository."""
        if any(f.name not in {"HA", "history", "repository", "RECOVERY.txt", "recovery.key"}
               for f in base.iterdir()):
            raise RuntimeError("Unknown files in ResticBackup. No files were replaced.")
        if not hmac.compare_digest(self._read_key(base / "recovery.key"), key):
            raise RuntimeError("The selected disk belongs to another installation.")
        fingerprint = self._identity(base)
        if (self._fingerprint and base == Path(self.config["target"]) / APP_FOLDER
                and fingerprint != self._fingerprint):
            raise RuntimeError("The repository on the configured drive has changed.")
        repo = Restic(base / "repository", base / "recovery.key", self.log)
        rows = self._records(base, key=key)
        expected = {row["id"] + ".json" for row in rows}
        if {f.name for f in (base / "history").iterdir()} != expected:
            raise RuntimeError("Unexpected history files. Resolve interrupted backups before setup.")
        if {f.name for f in (base / "HA").iterdir()} != {Path(row["archive"]).name for row in rows}:
            raise RuntimeError("Untracked Home Assistant archives found. Check the HA folder.")
        self.log("Checking Restic repository and backup history", 55)
        snapshots = repo.snapshots()
        self._match(rows, snapshots)
        if len(snapshots) != len(rows):
            raise RuntimeError("The repository contains untracked snapshots.")
        repo.run("check")
        # Prove data can be written even on mounts whose access flags are unreliable.
        for name in ("HA", "history"):
            with tempfile.TemporaryFile(dir=base / name) as probe:
                probe.write(b"1")
                probe.flush()
                os.fsync(probe.fileno())
        return fingerprint

    def setup(self, config, devices=None):
        """Prepare and verify a local disk without taking a backup or rotating data."""
        validate_settings(config)
        if "jobs" in config:
            raise ValueError("Use multi-drive setup for a list of jobs.")
        config = config.copy()
        key, fingerprint = self._prepare(config, devices)
        if not os.path.lexists(self.key):
            atomic(self.key, key)
        self._commit(config, fingerprint)
        self.log("Setup complete", 100)

    def _prepare(self, config, devices=None, key_hint=None):
        self.log("Checking source and backup drives", 5)
        mounts = self._setup_mounts(config)
        selected = [*getattr(self, "_sources", [config["source"]]), config["target"]]
        if devices is not None and devices != [mounts[path]["dev"] for path in selected]:
            raise RuntimeError("A disk changed during setup. Check both drives.")
        target = Path(config["target"])
        reserve = config["reserve_gb"] * GB
        if reserve >= mounts[str(target)]["total"]:
            raise ValueError("Reserve exceeds disk capacity.")
        if reserve >= mounts[str(target)]["free"]:
            raise RuntimeError("Insufficient free space for the configured reserve.")
        base = target / APP_FOLDER
        local_key = key_hint or (self._read_key(self.key) if os.path.lexists(self.key) else None)
        guide = Path(__file__).with_name("RECOVERY.txt").read_bytes()
        if os.path.lexists(base):
            self.log("Opening the existing backup disk", 20)
            subdir(target, APP_FOLDER, create=False)
            if not (base / "recovery.key").exists():
                raise RuntimeError("The existing ResticBackup folder has no recovery key. Nothing was replaced.")
            key = local_key or self._read_key(base / "recovery.key")
            fingerprint = self._verify_setup(base, key)
            self._setup_mounts(config, mounts)
            if os.path.lexists(base / "RECOVERY.txt"):
                regular(base / "RECOVERY.txt")
            else:
                atomic(base / "RECOVERY.txt", guide)
        else:
            if self._fingerprint and config["target"] == self.config["target"]:
                raise RuntimeError("Configured repository missing. Check the original backup drive.")
            if not local_key and self._bindings:
                raise RuntimeError("Missing recovery key. Connect the original backup drive.")
            key = local_key or secrets.token_hex(32).encode() + b"\n"
            self.log("Creating the backup folders and recovery key", 20)
            # Publish only a fully initialized tree. A failure during Restic init
            # cannot leave half-created data at the permanent path.
            with tempfile.TemporaryDirectory(dir=target, prefix=".ha-restic-") as directory:
                staging = Path(directory)
                self._setup_mounts(config, mounts)
                atomic(staging / "recovery.key", key)
                atomic(staging / "RECOVERY.txt", guide)
                subdir(staging, "HA")
                subdir(staging, "history")
                repo = Restic(subdir(staging, "repository"), staging / "recovery.key", self.log)
                self.log("Initializing the Restic repository", 35)
                repo.initialize()
                fingerprint = self._verify_setup(staging, key)
                self._setup_mounts(config, mounts)
                if os.path.lexists(base):
                    raise RuntimeError("Backup folder appeared during setup. Nothing was replaced.")
                staging.rename(base)
                sync_dir(target)

        self.log("Verifying the selected backup disk", 90)
        current = self._setup_mounts(config, mounts)
        subdir(target, APP_FOLDER, create=False)
        if (self._identity(base) != fingerprint or self._read_key(base / "recovery.key") != key
                or current[str(target)]["free"] < reserve):
            raise RuntimeError("Backup drive changed or has insufficient free space.")
        return key, fingerprint

    def plan_management(self, config, devices):
        """Check consent and selected mounts without modifying settings or disks."""
        config = _managed_config(config)
        if not isinstance(devices, dict) or any(
                not isinstance(path, str) or not DISK.fullmatch(path) or type(dev) is not int
                for path, dev in devices.items()):
            raise ValueError("Expected the selected drive identities.")
        old = {(j["source"], j["target"]): j["enabled"] for j in job_list(self.config)}
        known_sources = {source for source, _ in old}
        mounts = list_mounts() if config["jobs"] else {}
        targets = {j["target"] for j in config["jobs"] if j["target"]}
        bindings = {t: self._bindings[t] for t in targets if t in self._bindings}
        prepare = {}
        sources = {j["source"] for j in config["jobs"]}
        for target in targets.intersection(mounts):
            for other in (sources | targets).intersection(mounts) - {target}:
                if same_drive(mounts[other], mounts[target]):
                    raise ValueError("Select physically separate source and backup drives.")
        for job in config["jobs"]:
            src, dst = job["source"], job["target"]
            previous = old.get((src, dst))
            # Removing, retaining or pausing a known pair never requires its media.
            if not dst and src in known_sources:
                continue
            if previous is not None and (not job["enabled"] or previous):
                bound = dst in bindings and os.path.lexists(self.key)
                if bound or not all(p in mounts and p in devices for p in (src, dst)):
                    continue
            for path in (src, dst) if dst else (src,):
                if path not in mounts or devices.get(path) != mounts[path]["dev"]:
                    raise RuntimeError("Drive selection changed. Review the connected drives.")
            self._readable(src)
            if dst:
                validate_pair(mounts, src, dst)
                prepare.setdefault(dst, []).append(src)
        return config, mounts, bindings, prepare

    def manage(self, config, devices):
        """Recheck the selection in the worker and publish only verified destinations."""
        config, mounts, bindings, prepare = self.plan_management(config, devices)

        # When recovering the app, discover its existing key before creating
        # additional repositories. Never write a key for a waiting-only list.
        key = None
        for target in sorted(prepare, key=lambda t: not os.path.lexists(Path(t) / APP_FOLDER)):
            view = self._view(target, prepare[target])
            candidate = dict(config, source=view._sources[0], target=target)
            expected = [devices[path] for path in (*view._sources, target)]
            key, bindings[target] = view._prepare(candidate, expected, key)
        if key is not None:
            for target, paths in prepare.items():
                view = self._view(target, paths)
                view._setup_mounts(view.config, mounts)
                base = subdir(Path(target), APP_FOLDER, create=False)
                if view._identity(base) != bindings[target] or self._read_key(base / "recovery.key") != key:
                    raise RuntimeError("Backup disk changed before setup finished.")
            if not os.path.lexists(self.key):
                atomic(self.key, key)
        self._commit(config, bindings.get(config["target"]), bindings)
        self.log("Setup complete", 100)

    @staticmethod
    def _read_key(path):
        if regular(path).stat().st_size != 65:
            raise RuntimeError("Invalid recovery key file.")
        key = path.read_bytes()
        if not re.fullmatch(rb"[0-9a-f]{64}\n", key):
            raise RuntimeError("Invalid recovery key.")
        return key

    def _mounts(self, backup=False):
        if not self.config["accepted"]:
            raise RuntimeError("Finish setup first.")
        mounts = list_mounts()
        for path in getattr(self, "_sources", [self.config["source"]]):
            validate_pair(mounts, path, self.config["target"], allow_missing_source=not backup)
        return mounts

    def _base(self):
        target = Path(self.config["target"])
        base = subdir(target, APP_FOLDER, create=False)
        key = self._read_key(self.key)
        if not hmac.compare_digest(self._read_key(base / "recovery.key"), key):
            raise RuntimeError("Wrong backup disk or key. No operation was performed.")
        if self._fingerprint and self._identity(base) != self._fingerprint:
            raise RuntimeError("The configured Restic repository has changed.")
        return base

    def _repository(self, base):
        path = subdir(base, "repository", create=False)
        regular(path / "config")
        return Restic(path, self.key, self.log)

    def history(self, issues=None, target=None):
        rows = []
        for dst, sources in self._groups(target).items():
            view = self._view(dst, sources)
            try:
                for row in view._history(issues):
                    rows.append(dict(row, target=dst, sources=list(_row_sources(row))))
            except DISK_ERRORS as error:
                if issues is None:
                    raise
                issues.append(f"{dst}: {error}")
        return sorted(rows, key=lambda row: (generation(row).time.timestamp(), row["id"]), reverse=True)

    def _history(self, issues=None):
        self._mounts()
        if not self._fingerprint and not (Path(self.config["target"]) / APP_FOLDER).exists():
            return []
        return self._records(self._base(), issues)

    @staticmethod
    def _record(record, key):
        row = read_json(record, limit=1024 * 1024)
        if not isinstance(row, dict):
            raise RuntimeError("Invalid backup manifest.")
        signed = row.pop("signature", "")
        if (not hmac.compare_digest(signed, signature(key, row))
                or not re.fullmatch("[a-f0-9]{32}", record.stem)
                or row["id"] != record.stem
                or not re.fullmatch("[a-f0-9]{64}", row["snapshot"])
                or not re.fullmatch(r"HA/ha-[0-9TZ]+-[a-f0-9]{6,32}\.tar", row["archive"])):
            raise RuntimeError("Invalid backup manifest. Automatic removal blocked.")
        paths = _row_sources(row)
        if (not isinstance(paths, list) or not paths or paths[0] != row["source"]
                or not all(isinstance(s, str) and DISK.fullmatch(s) for s in paths)
                or len(paths) != len(set(paths))):
            raise RuntimeError("Invalid backup source list.")
        generation(row)
        return row

    def _records(self, base, issues=None, *, key=None):
        if key is None:
            key = self._read_key(self.key)
        history = subdir(base, "history", create=False)
        archives = subdir(base, "HA", create=False)
        rows = []
        for record in history.glob("*.json"):
            try:
                row = self._record(record, key)
                if regular(archives / Path(row["archive"]).name).stat().st_size != row["size"]:
                    raise RuntimeError("Missing or truncated Home Assistant archive.")
            except (ValueError, KeyError, TypeError, OSError, RuntimeError) as error:
                # Browsing and restoring healthy pairs must remain possible.
                # A backup or rotation always uses strict mode.
                if issues is None:
                    raise
                issues.append(f"{record.name}: {error}")
                continue
            rows.append(row)
        if (len({r["snapshot"] for r in rows}) != len(rows)
                or len({r["archive"] for r in rows}) != len(rows)):
            raise RuntimeError("Duplicate backup references. Automatic removal blocked.")
        return sorted(rows, key=lambda row: (generation(row).time.timestamp(), row["id"]), reverse=True)

    @staticmethod
    def _match(rows, snapshots):
        for row in rows:
            snap = snapshots.get(row["snapshot"])
            if (not snap or snap["hostname"] != "ha-restic"
                    or snap.get("tags") != ["ha-restic:" + row["id"]]
                    or sorted(snap["paths"]) != sorted(_row_sources(row))):
                raise RuntimeError("The snapshot does not match the recorded backup.")

    def _guard(self, mounts):
        now = self._mounts(backup=True)
        for path in (*self._sources, self.config["target"]):
            if now[path]["dev"] != mounts[path]["dev"]:
                raise RuntimeError("A disk changed during the operation.")
        self._base()
        for source in self._sources:
            self._nonempty(Path(source), require_files=len(self._sources) > 1)

    def _resume_rotation(self, base, repo, mounts):
        history = base / "history"
        for marker in history.glob("*.retiring"):
            self._guard(mounts)
            row = self._record(marker, self._read_key(self.key))
            snapshots = repo.snapshots()
            if row["snapshot"] in snapshots:
                self._match([row], snapshots)
                if marker.with_suffix(".json").exists():
                    raise RuntimeError("Conflicting retention journal.")
                marker.rename(marker.with_suffix(".json"))
            else:
                # Leave the standalone archive recoverable after a crash. Only a
                # subsequent successful backup may resume normal rotation.
                self.log(f"Interrupted rotation. Check the HA folder for {row['archive']}.")
                repo.run("prune", "--max-unused", "0", "--max-repack-size", "512M")
                marker.unlink()
            sync_dir(history)

    @staticmethod
    def _nonempty(source, *, require_files=False):
        if os.path.lexists(source / APP_FOLDER):
            raise RuntimeError("Cannot back up a disk containing a ResticBackup repository.")
        # A combined Restic summary counts files across all drives. Do not let
        # one populated drive conceal an empty tree on another.
        device = source.stat().st_dev
        pending = [source]
        while pending:
            directory = pending.pop()
            with os.scandir(directory) as entries:
                for item in entries:
                    if directory == source and (
                        item.name in {"lost+found", "$RECYCLE.BIN", "System Volume Information"}
                        or (item.name == "restored" and (source / "restored" / ".ha-restic-restore").exists())
                    ):
                        continue
                    if not require_files or not item.is_dir(follow_symlinks=False):
                        return
                    child = Path(item.path)
                    if child.stat(follow_symlinks=False).st_dev == device:
                        pending.append(child)
        raise RuntimeError(f"Source disk is empty: {source}. History will not be rotated.")

    def _run_targets(self, action, target):
        groups = self._groups(target, active=action == "backup")
        if not groups:
            raise RuntimeError("No active backup destination.")
        errors = []
        for dst, sources in groups.items():
            view = self._view(dst, sources)
            try:
                self.log(f"{action.capitalize()} · {dst}")
                if action == "backup":
                    view._backup()
                else:
                    view._check()
            except DISK_ERRORS as error:
                if len(groups) == 1:
                    raise
                errors.append(f"{dst}: {error}")
                self.log(errors[-1])
        if errors:
            raise RuntimeError(" | ".join(errors))

    def backup(self, target=None):
        self._run_targets("backup", target)

    def _backup(self):
        if not self._fingerprint:
            raise RuntimeError("Run setup to verify the backup drive first.")
        mounts = self._mounts(backup=True)
        sources = [Path(path) for path in self._sources]
        for source in sources:
            self._nonempty(source, require_files=len(sources) > 1)
        base = self._base()
        archives = subdir(base, "HA", create=False)
        history = subdir(base, "history", create=False)
        repo = self._repository(base)
        self._resume_rotation(base, repo, mounts)
        run_id = uuid.uuid4().hex
        reserve = self.config["reserve_gb"] * GB
        rows = self._records(base)
        self._match(rows, repo.snapshots())
        protected, _, pressure = _retention(rows, self._sources)
        checked = False

        def free():
            self._guard(mounts)
            return shutil.disk_usage(base).free

        def remove(old):
            nonlocal checked
            self._guard(mounts)
            if not rows or old.id in protected or old not in pressure:
                raise RuntimeError("The last successful backup is protected.")
            row = next(r for r in rows if r["id"] == old.id)
            survivors = [r for r in rows if r["id"] in protected]
            if not checked:
                self.log("Checking the repository before rotation")
                repo.run("check")
                if any(digest(base / r["archive"]) != r["sha256"] for r in survivors):
                    raise RuntimeError("Newest Home Assistant archive failed verification.")
                checked = True
            self._guard(mounts)
            self._match([row, *survivors], repo.snapshots())
            self.log(f"Retiring older backup {row['time']}")
            # Never run forget with an open-ended selector. Only our signed pair is eligible.
            record = history / (old.id + ".json")
            marker = record.with_suffix(".retiring")
            record.rename(marker)
            sync_dir(history)
            repo.run("forget", row["snapshot"])
            self._guard(mounts)
            regular(base / row["archive"]).unlink()
            sync_dir(archives)
            rows.remove(row)
            pressure.remove(old)
            repo.run("prune", "--max-unused", "0", "--max-repack-size", "512M")
            marker.unlink()
            sync_dir(history)

        # A first full read of several TB is expensive. Only do an extra dry run
        # when even a complete copy of the source would approach the limit.
        def ensure_space(archive_bytes):
            used = sum(shutil.disk_usage(path).used for path in sources)
            estimate = used + used // 50 + 16 * 1024**2
            while free() < reserve + archive_bytes + estimate:
                self.log("Estimating changed data before freeing space")
                planned = repo.backup(sources, run_id, estimate=True)
                packed = planned["data_added_packed"]
                estimate = packed + packed // 20 + 16 * 1024**2
                need = archive_bytes + reserve + estimate
                if need > shutil.disk_usage(base).total:
                    raise RuntimeError("This backup would exceed the capacity of the destination.")
                if not make_room(pressure, free, need, remove):
                    break
                # Pruning can discard deduplicated chunks needed for the next run.
                estimate = shutil.disk_usage(base).total

        self.log("Preparing the Home Assistant archive")
        archive = create_archive(archives, self.log, reserve, ensure_space=ensure_space)
        self.log(f"Verified standalone archive: HA/{archive.name}")
        self._guard(mounts)
        self.log("Backing up the data disk" if len(sources) == 1 else f"Backing up {len(sources)} data disks")
        result = repo.backup(sources, run_id)
        self._guard(mounts)
        row = dict(id=run_id, time=datetime.now(timezone.utc).isoformat(),
                   source=self._sources[0], sources=list(self._sources), snapshot=result["snapshot_id"],
                   archive=f"HA/{archive.name}", size=archive.stat().st_size,
                   sha256=digest(archive), added=result["data_added_packed"])
        self._match([row], repo.snapshots())
        if rows and generation(rows[0]).time >= generation(row).time:
            raise RuntimeError("System clock moved backwards. Automatic rotation cancelled.")
        save(history / f"{run_id}.json", dict(row, signature=signature(self._read_key(self.key), row)))
        rows = self._records(base)
        protected, obsolete, pressure = _retention(rows, self._sources)
        checked = False
        for old in obsolete:
            remove(old)
        make_room(pressure, free, reserve, remove)
        self.log("Backup complete", 100)

    def check(self, target=None):
        self._run_targets("check", target)

    def _check(self):
        rows = self._history()
        if not rows:
            raise RuntimeError("No complete backup to check.")
        base = self._base()
        repo = self._repository(base)
        self.log("Checking repository structure and all data blocks")
        repo.run("check", "--read-data")
        self._match(rows, repo.snapshots())
        for i, row in enumerate(rows):
            self.log("Checking Home Assistant archives", 100 * i / len(rows))
            if digest(base / row["archive"]) != row["sha256"]:
                raise RuntimeError(f"Archive verification failed: {row['archive']}")
        self.log("Verification complete", 100)

    def restore(self, id, destination, empty_root=False, expected_device=None, source=None, target=None):
        if type(empty_root) is not bool:
            raise ValueError("Invalid restore mode.")
        matches = [r for r in self.history(issues=[], target=target) if r["id"] == id]
        if len(matches) != 1:
            raise ValueError("Unknown or ambiguous backup. Select its backup disk.")
        row = matches[0]
        sources = row["sources"]
        if source is None and len(sources) == 1:
            source = sources[0]
        if source not in sources:
            raise ValueError("Choose one of the source disks in this backup.")
        view = self._view(row["target"], sources)
        return view._restore(row, source, destination, empty_root, expected_device)

    def _restore(self, row, source, destination, empty_root, expected_device):
        mounts = self._mounts()
        if (not isinstance(destination, str) or destination not in mounts
                or not mounts[destination]["writable"]
                or any(same_drive(mounts[destination], mounts[t]) for t in self._bindings if t in mounts)
                or same_drive(mounts[destination], mounts[self.config["target"]])):
            raise RuntimeError("Choose a mounted, writable disk other than the backup disk.")
        if expected_device is not None and mounts[destination]["dev"] != expected_device:
            raise RuntimeError("Restore destination changed.")
        base = self._base()
        repo = self._repository(base)
        snapshots = repo.snapshots()
        self._match([row], snapshots)
        disk = Path(destination)
        if os.path.lexists(disk / APP_FOLDER):
            raise RuntimeError("Do not restore onto a disk containing a backup repository.")
        if disk.stat().st_dev != mounts[destination]["dev"]:
            raise RuntimeError("Restore destination changed.")
        selected = row["snapshot"]
        if len(row["sources"]) > 1:
            selected += ":" + source
        expected = snapshots[row["snapshot"]].get("summary", {}).get("total_bytes_processed", 0)
        if len(row["sources"]) > 1 and shutil.disk_usage(disk).free < expected:
            # The snapshot summary covers every disk, yet only one is restored.
            with tempfile.TemporaryDirectory() as scratch:
                estimate = repo.run("restore", selected, "--dry-run", "--target", scratch)
            if not isinstance(estimate, dict) or estimate.get("message_type") != "summary":
                raise RuntimeError("Restic could not estimate the restore size.")
            expected = estimate.get("total_bytes", 0)
        if disk.stat().st_dev != mounts[destination]["dev"] or shutil.disk_usage(disk).free < expected:
            raise RuntimeError("Not enough space for restored files.")
        if empty_root:
            if any(p.name != "lost+found" or p.is_symlink() or not p.is_dir()
                   or any(p.iterdir()) for p in disk.iterdir()):
                raise RuntimeError("Direct restore requires an empty disk.")
            out = disk
        else:
            if (disk / "restored").exists() and not (disk / "restored" / ".ha-restic-restore").is_file():
                raise RuntimeError("The restored folder already exists and is not owned by this app.")
            root = subdir(disk, "restored")
            atomic(root / ".ha-restic-restore", b"Restic Backup\n")
            out = root / (row["id"] + "-" + secrets.token_hex(4))
            out.mkdir(mode=0o700)
        self.log(f"Restoring data to {out}")
        restored = repo.run("restore", selected, "--target", str(out), "--verify", "--overwrite", "never")
        if not restored or restored.get("files_skipped", 0) > 0 or disk.stat().st_dev != mounts[destination]["dev"]:
            raise RuntimeError("Restore incomplete. Check skipped files or disk connection.")
        self.log(f"Restored and verified: {out}", 100)
        return out
