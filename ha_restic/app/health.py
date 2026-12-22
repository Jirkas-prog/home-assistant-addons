"""Read explicitly selected SMART results from HA Core. Never open a block device."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import threading

import supervisor
from storage import read_json, save


_PATH = re.compile(r"/(?:media|share)/[A-Za-z0-9_-]{1,255}")
_ENTITY = re.compile(r"(?:binary_sensor|sensor)\.[a-z0-9]+(?:_[a-z0-9]+)*")
_DRIVE_SMART = re.compile(r"binary_sensor\.(drive_health_[a-f0-9]{20})_smart")
_MAX_AGE = timedelta(hours=36)
_LIMIT = 64 * 1024
_GOOD = {"passed", "pass", "ok", "good", "healthy", "normal"}
_BAD = {"failed", "fail", "failing", "bad", "critical", "warning", "abnormal", "problem", "unhealthy"}
_ERRORS = (OSError, ValueError, TypeError, RuntimeError, http.client.HTTPException)

# The proxy has administrator privileges. Render a fixed query inside Core so
# the app never downloads every state or receives unrelated entity attributes.
# No part of a request from Ingress is interpolated into this template.
_SUGGEST = """\
{% set pattern = '(?i)(^|[^a-z0-9])s[._ -]?m[._ -]?a[._ -]?r[._ -]?t($|[^a-z0-9])' %}
{% set ns = namespace(ids=[], temperatures=[]) %}
{% for s in (states.sensor | list) + (states.binary_sensor | list) %}
  {% if ns.ids | count < 64 and
        (s.entity_id is search(pattern) or s.name is search(pattern)) and
        ((s.domain == 'binary_sensor' and s.attributes.get('device_class') == 'problem') or
         (s.domain == 'sensor' and not s.attributes.get('unit_of_measurement') and
          s.attributes.get('device_class') in [none, 'enum'])) %}
    {% set ns.ids = ns.ids + [s.entity_id] %}
  {% endif %}
{% endfor %}
{% for entity, sibling in drive_temperatures | default([]) %}
  {% set device = device_id(entity) %}
  {% if device and device_id(sibling) == device %}
    {% set temp = states[sibling] %}
    {% if temp and temp.attributes.get('device_class') == 'temperature' and
          not temp.attributes.get('restored') and temp.state not in ['unknown', 'unavailable'] %}
      {% set reported = temp.last_reported | default(temp.last_updated, true) %}
      {% set ns.temperatures = ns.temperatures + [[entity, sibling, temp.state,
          temp.attributes.get('unit_of_measurement'), reported.isoformat()]] %}
    {% endif %}
  {% endif %}
{% endfor %}
{{ {'ids': ns.ids, 'temperatures': ns.temperatures} | to_json }}"""


def _entity(value):
    return isinstance(value, str) and len(value) <= 255 and bool(_ENTITY.fullmatch(value))


def _path(value):
    return isinstance(value, str) and (value == "system" or bool(_PATH.fullmatch(value)))


def _core(method, endpoint, payload=None):
    # Core proxy responses are raw JSON or rendered text, without Supervisor's
    # result/data envelope. The shared transport rejects redirects.
    with supervisor._request(method, "/core/api/" + endpoint, payload, timeout=5) as response:
        body = response.read(_LIMIT + 1)
    if len(body) > _LIMIT:
        raise ValueError("Oversized SMART response.")
    return json.loads(body)


def _temperatures(rows, pairs):
    readings = {}
    if not isinstance(rows, list):
        return readings
    for row in rows[:64]:
        if not isinstance(row, list) or len(row) != 5 or not all(isinstance(s, str) for s in row):
            continue
        entity, sibling, raw, unit, reported = row
        if pairs.get(entity) != sibling or unit not in ("°C", "°F"):
            continue
        try:
            stamp = datetime.fromisoformat(reported)
            value = float(raw)
            if unit == "°F":
                value = (value - 32) * 5 / 9
            if stamp.tzinfo and -273.15 <= value <= 500:
                readings[entity] = value, stamp
        except (ValueError, OverflowError):
            continue
    return readings


def _candidates(readings):
    # Fetch optional sibling readings in the existing suggestions query. Only
    # explicitly assigned, current Drive Health sensors have a known pairing.
    pairs = {}
    for entity, (_, reported) in readings.items():
        match = _DRIVE_SMART.fullmatch(entity)
        if reported and match and len(pairs) < 64:
            pairs[entity] = f"sensor.{match[1]}_temperature"
    payload = {"template": _SUGGEST}
    if pairs:
        payload["variables"] = {"drive_temperatures": list(pairs.items())}
    try:
        response = _core("POST", "template", payload)
        ids = response.get("ids") if isinstance(response, dict) else response
        rows = response.get("temperatures") if isinstance(response, dict) else None
        if isinstance(ids, list):
            return sorted({entity for entity in ids if _entity(entity)})[:64], _temperatures(rows, pairs)
    except _ERRORS:
        pass  # Discovery is optional. Direct entity reads work independently.
    return [], {}


def _result(entity, reason, checked=None, status="unknown"):
    return dict(entity=entity, status=status, reason=reason, checked=checked)


def _read(entity, now):
    checked = now.isoformat()
    try:
        row = _core("GET", "states/" + entity)
    except supervisor._NotFound:
        return _result(entity, "missing", checked), None
    except _ERRORS:
        return _result(entity, "api_error", checked), None
    if not isinstance(row, dict) or row.get("entity_id") != entity:
        return _result(entity, "api_error", checked), None
    attr, state = row.get("attributes"), row.get("state")
    if not isinstance(attr, dict) or not isinstance(state, str):
        return _result(entity, "unsupported", checked), None
    value = state.strip().lower()
    if value in ("", "unknown", "unavailable") or attr.get("restored"):
        return _result(entity, "unavailable", checked), None
    if entity.startswith("binary_sensor."):
        # A plain on/off sensor has no unambiguous polarity.
        status = {"on": "problem", "off": "ok"}.get(value) if attr.get("device_class") == "problem" else None
    elif attr.get("device_class") in (None, "enum") and not attr.get("unit_of_measurement"):
        status = "ok" if value in _GOOD else "problem" if value in _BAD else None
    else:
        status = None
    if not status:
        return _result(entity, "unsupported", checked), None
    try:
        reported = datetime.fromisoformat(row.get("last_reported") or row.get("last_updated"))
        if not -timedelta(minutes=5) <= now - reported <= _MAX_AGE:
            raise ValueError
    except (ValueError, TypeError, OverflowError):
        return _result(entity, "stale", checked), None
    return _result(entity, "", checked, status), reported


class Health:
    """Only check() contacts HA. Reading cached state cannot stall Ingress."""

    def __init__(self, data: Path):
        self.path = data / "smart.json"
        self._lock = threading.Lock()
        self._bindings = {}
        self._results = {}
        self._suggestions = []
        self._invalid = False
        self._session = secrets.token_hex(16)
        try:
            fsid = os.statvfs(data).f_fsid
        except (AttributeError, OSError):
            fsid = None
        self._system = f"system:{fsid or self._session}"
        try:
            config = read_json(self.path, limit=_LIMIT)
            if not isinstance(config, dict) or not all(
                _path(path) and isinstance(binding, dict) and set(binding) == {"entity", "drive"}
                and _entity(binding["entity"]) and isinstance(binding["drive"], str)
                and re.fullmatch(r"[a-f0-9]{64}", binding["drive"])
                for path, binding in config.items()
            ):
                raise ValueError
            self._bindings = config
        except FileNotFoundError:
            pass
        except _ERRORS:
            self._invalid = True

    def _identity(self, path, mounts):
        if path == "system":
            value = self._system
        else:
            mount = mounts[path]
            # Device numbers alone can be reused. Without a persistent volume ID
            # require a new selection after a remount or an app restart.
            value = mount.get("volume") or f"{self._session}:{mount.get('dev')}:{mount.get('mount_id')}"
        return hashlib.sha256(value.encode()).hexdigest()

    def configure(self, payload, mounts):
        if not isinstance(payload, dict) or set(payload) != {"path", "entity"} or not _path(payload["path"]):
            raise ValueError("Invalid SMART sensor mapping.")
        path, entity = payload["path"], payload["entity"]
        if entity != "" and not _entity(entity):
            raise ValueError("Choose a SMART sensor or binary sensor.")
        with self._lock:
            if self._invalid:
                raise RuntimeError("Invalid SMART settings file.")
            updated = self._bindings.copy()
            if entity:
                if path != "system" and path not in mounts:
                    raise ValueError("Select a connected drive for SMART monitoring.")
                updated[path] = dict(entity=entity, drive=self._identity(path, mounts))
            else:
                updated.pop(path, None)
            try:
                if len(json.dumps(updated)) + 1 > _LIMIT:
                    raise ValueError
                save(self.path, updated)
            except _ERRORS:
                raise RuntimeError("Could not save SMART settings.") from None
            self._bindings = updated
            self._results.pop(path, None)

    def check(self, mounts):
        with self._lock:
            bindings = self._bindings
        readings = {}
        results = {}
        for path, binding in bindings.items():
            if path != "system" and path not in mounts:
                continue
            if binding["drive"] != self._identity(path, mounts):
                continue
            entity = binding["entity"]
            if entity not in readings:
                readings[entity] = _read(entity, datetime.now(timezone.utc))
            results[path] = entity
        suggestions, temperatures = _candidates(readings)
        with self._lock:
            self._suggestions = suggestions
            # A mapping may have changed while Home Assistant was answering.
            if bindings is self._bindings:
                self._results = {path: (*readings[entity], temperatures.get(entity))
                                 for path, entity in results.items()}
        return self.snapshot(mounts)

    def suggestions(self):
        with self._lock:
            return self._suggestions.copy()

    def snapshot(self, mounts):
        now = datetime.now(timezone.utc)
        output = {}
        with self._lock:
            for path in sorted({"system", *mounts, *self._bindings}):
                binding = self._bindings.get(path)
                if not binding:
                    output[path] = _result("", "config_error" if self._invalid else "not_configured")
                    continue
                entity = binding["entity"]
                if path != "system" and path not in mounts:
                    output[path] = _result(entity, "offline")
                elif binding["drive"] != self._identity(path, mounts):
                    output[path] = _result(entity, "drive_changed")
                elif path not in self._results:
                    output[path] = _result(entity, "pending")
                else:
                    row, reported, temperature = self._results[path]
                    if reported is not None and not -timedelta(minutes=5) <= now - reported <= _MAX_AGE:
                        output[path] = _result(entity, "stale", row["checked"])
                    else:
                        output[path] = row.copy()
                        if temperature and -timedelta(minutes=5) <= now - temperature[1] <= _MAX_AGE:
                            output[path]["temperature"] = temperature[0]
        return output
