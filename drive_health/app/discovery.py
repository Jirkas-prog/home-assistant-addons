"""Optional, outbound-only Home Assistant MQTT discovery for Drive Health."""
from datetime import datetime, timezone
import http.client
import json
import math
import os
import re
import socket
import threading
import time

_ID = re.compile(r"[0-9a-f]{20}")
_CHECKED = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:[0-5]\d)", re.ASCII)
_BASE = "drive_health"
_AVAILABILITY = _BASE + "/availability"
_BIRTH = "homeassistant/status"
_HEARTBEAT = 30
_GRACE = 300
_SENSORS = {
    "smart": ("SMART", {"device_class": "problem"}),
    "temperature": ("Temperature", {"device_class": "temperature", "unit_of_measurement": "°C",
                                    "state_class": "measurement"}),
    "hours": ("Power-on hours", {"device_class": "duration", "unit_of_measurement": "h"}),
    "cycles": ("Power cycles", {"icon": "mdi:power-cycle", "state_class": "total_increasing"}),
    "capacity": ("Capacity", {"device_class": "data_size", "unit_of_measurement": "B"}),
}


def broker_config():
    """Fetch credentials only from the local Supervisor. Never follow redirects."""
    connection = http.client.HTTPConnection("supervisor", timeout=6)
    try:
        headers = {}
        if address := os.environ.get("SUPERVISOR_SOCKET"):
            connection.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            connection.sock.settimeout(connection.timeout)
            connection.sock.connect(address)
        elif token := os.environ.get("SUPERVISOR_TOKEN"):
            headers["Authorization"] = "Bearer " + token
        else:
            raise ConnectionError
        connection.request("GET", "/services/mqtt", headers=headers)
        with connection.getresponse() as response:
            if response.status != 200:
                raise ConnectionError
            result = json.loads(response.read(65536))
        if result.get("result") != "ok" or not isinstance(result.get("data"), dict):
            raise ConnectionError
        return result["data"]
    finally:
        connection.close()


def smart_entity_id(drive_id):
    """Home Assistant may preserve a user-renamed entity from its registry."""
    if not isinstance(drive_id, str) or not _ID.fullmatch(drive_id):
        raise ValueError("Invalid anonymous drive identifier.")
    return f"binary_sensor.drive_health_{drive_id}_smart"


def _label(drive):
    label = drive.get("label")
    if not isinstance(label, str) or not label.isprintable() or "/" in label or "\\" in label:
        return "Drive"
    label = label.strip()
    # User labels are the only descriptive string allowed across MQTT. Never
    # substitute device, reason, serial, raw SMART attributes or model data.
    for field in ("serial", "serial_number", "wwn", "uuid", "device"):
        raw = drive.get(field)
        if isinstance(raw, str) and raw and raw.casefold() in label.casefold():
            return "Drive"
    if re.fullmatch(r"(?:sd[a-z]+\d*|nvme\d+n\d+|mmcblk\d+)", label, re.I):
        return "Drive"
    return label[:48] or "Drive"


def _attributes_topic(drive_id):
    return f"{_BASE}/{drive_id}/smart/attributes"


def definitions(drive_id, label):
    identity = f"drive_health_{drive_id}"
    smart = smart_entity_id(drive_id)
    for key, (name, settings) in _SENSORS.items():
        domain = "binary_sensor" if key == "smart" else "sensor"
        unique = f"{identity}_{key}"
        if key == "smart":
            settings = {**settings, "json_attributes_topic": _attributes_topic(drive_id)}
        # A single availability snapshot covers all entities, including
        # disconnected drives remembered only by HA after an app restart.
        template = ("{{ 'online' if value_json is defined and value_json is mapping and '"
                    + key + "' in value_json.get('" + drive_id + "', []) else 'offline' }}")
        yield f"homeassistant/{domain}/{identity}/{key}/config", {
            "unique_id": unique,
            "default_entity_id": smart if key == "smart" else f"{domain}.{unique}",
            "device": {"identifiers": [identity], "name": label},
            "name": name,
            "state_topic": f"{_BASE}/{drive_id}/{key}/state",
            "availability_topic": _AVAILABILITY,
            "availability_template": template,
            "expire_after": 4 * _HEARTBEAT,
            **settings,
        }


def _values(drive):
    status = drive.get("status")
    if status not in ("ok", "problem"):
        return {}
    values = {"smart": "ON" if status == "problem" else "OFF"}
    temp = drive.get("temperature")
    if type(temp) in (float, int) and -273.15 <= temp <= 500 and math.isfinite(temp):
        values["temperature"] = str(temp)
    for key in ("hours", "cycles", "capacity"):
        value = drive.get(key)
        if type(value) is int and 0 <= value < 2**64 and (key != "capacity" or value):
            values[key] = str(value)
    return values


def _observation(checked, interval):
    """Keep the original sampling time stable across heartbeats and reconnects."""
    if not isinstance(checked, str) or not _CHECKED.fullmatch(checked):
        return 0, None
    try:
        observed = datetime.fromisoformat(checked.replace("Z", "+00:00"))
        observed = observed.astimezone(timezone.utc)
        age = time.time() - observed.timestamp()
        lifetime = interval * 60 + _GRACE
        if age < -60 or age >= lifetime:
            return 0, None
        deadline = time.monotonic() + lifetime - max(0, age)
        # A new sample must refresh HA even when the binary result is unchanged.
        # Never serialize the raw drive record or the original timestamp string.
        return deadline, json.dumps({"checked": observed.isoformat()})
    except (OSError, ValueError, OverflowError):
        return 0, None


def _client(config):
    import paho.mqtt.client as mqtt

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=_BASE)
    client.connect_timeout = 6
    if config.get("username"):
        client.username_pw_set(config["username"], config.get("password"))
    if config.get("ssl"):
        client.tls_set()
    client.will_set(_AVAILABILITY, "offline", qos=1, retain=True)
    client.max_queued_messages_set(512)
    return client


class Discovery:
    """The monitor submits snapshots without waiting for Supervisor or MQTT."""

    def __init__(self):
        self._stop = threading.Event()
        self._online = threading.Event()
        self._refresh = threading.Event()
        self._lock = threading.Lock()
        self._drives = {}
        self._thread = None

    def connected(self):
        return self._online.is_set()

    def update(self, drives, interval=60):
        if type(interval) is not int or not 15 <= interval <= 1440:
            interval = 60
        snapshot = {}
        for drive in drives:
            if not isinstance(drive, dict):
                continue
            key = drive.get("id")
            if not isinstance(key, str) or not _ID.fullmatch(key):
                continue
            if key in snapshot:
                # Duplicate identifiers cannot support a reliable health state.
                snapshot[key] = (snapshot[key][0], 0, None, {})
                continue
            deadline, attributes = _observation(drive.get("checked"), interval)
            snapshot[key] = (_label(drive), deadline, attributes, _values(drive))
        with self._lock:
            self._drives = snapshot
            self._refresh.set()

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="drive-health-mqtt", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        self._online.clear()
        if self._thread:
            self._thread.join(timeout=4)

    def _run(self):
        delay = 5
        while not self._stop.is_set():
            try:
                self._session(broker_config())
            except Exception:
                # Never surface credentials, raw drive data or transport errors
                # in the app log. Monitoring remains useful without a broker.
                self._online.clear()
                self._stop.wait(delay)
                delay = min(60, delay * 2)

    def _announce(self, publish, previous):
        with self._lock:
            self._refresh.clear()
            snapshot = self._drives
        labels = {}
        available = {}
        now = time.monotonic()
        for key, (label, deadline, attributes, values) in snapshot.items():
            labels[key] = label
            if previous.get(key) != label:
                for topic, config in definitions(key, label):
                    publish(topic, json.dumps(config, allow_nan=False), True)
            if attributes is None or deadline <= now or not values:
                continue
            for field, value in values.items():
                publish(f"{_BASE}/{key}/{field}/state", value, False)
            publish(_attributes_topic(key), attributes, False)
            available[key] = list(values)
        # Leave a retained offline sentinel in the broker. Live readings and
        # availability are never retained, so HA cannot replay yesterday's OK.
        publish(_AVAILABILITY, json.dumps(available) if available else "offline", False)
        return labels

    def _session(self, config):
        if self._stop.is_set():
            return
        client = _client(config)
        labels = {}
        announce = True

        def birth(_, __, message):
            nonlocal announce
            if message.topic == _BIRTH and message.payload == b"online":
                announce = True

        def publish(topic, value, retain):
            record = client.publish(topic, value, qos=1, retain=retain)
            if record.rc != 0:
                raise ConnectionError
            return record

        def wait_for(record, timeout):
            deadline = time.monotonic() + timeout
            while not record.is_published():
                if time.monotonic() > deadline or client.loop(timeout=0.2):
                    raise ConnectionError

        client.on_message = birth
        try:
            client.connect(config["host"], int(config["port"]), keepalive=30)
            deadline = time.monotonic() + 10
            while not client.is_connected():
                if self._stop.is_set() or time.monotonic() > deadline or client.loop(timeout=0.3):
                    raise ConnectionError
            if client.subscribe(_BIRTH)[0] != 0:
                raise ConnectionError
            wait_for(publish(_AVAILABILITY, "offline", True), 5)
            if self._stop.is_set():
                return
            self._online.set()
            next_update = 0
            while not self._stop.is_set():
                if announce or self._refresh.is_set() or time.monotonic() >= next_update:
                    first = announce
                    announce = False
                    labels = self._announce(publish, {} if first else labels)
                    # Discovery subscriptions may take a few seconds to appear.
                    next_update = time.monotonic() + (5 if first else _HEARTBEAT)
                if client.loop(timeout=0.3):
                    raise ConnectionError
        finally:
            self._online.clear()
            if client.is_connected():
                try:
                    wait_for(publish(_AVAILABILITY, "offline", True), 2)
                finally:
                    client.disconnect()
