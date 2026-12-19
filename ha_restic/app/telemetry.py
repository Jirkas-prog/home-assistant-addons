"""Optional, outbound-only MQTT discovery for Home Assistant."""
import json
import re
import secrets
import threading
import time
from pathlib import Path

import supervisor
from storage import read_json, save

# Keys double as stable object IDs. Never publish job logs, names or paths.
SENSORS = {
    "status": ("Job status", {}),
    "action": ("Job type", {}),
    "progress": ("Progress", {"unit_of_measurement": "%"}),
    "last_success": ("Last successful backup", {"device_class": "timestamp"}),
    "source_count": ("Source drives", {}),
    "target_count": ("Destination drives", {}),
}
BINARY = {
    "running": ("Job running", "running"),
    "problem": ("Problem", "problem"),
    "schedule": ("Schedule enabled", None),
    "sources_connected": ("Sources connected", "connectivity"),
    "targets_connected": ("Destinations connected", "connectivity"),
    "replacement": ("Drive replacement", None),
}


def broker_config():
    return supervisor._api("/services/mqtt")


def discovery(identity, version):
    base = f"restic_backup/{identity}"
    for key in (*SENSORS, *BINARY):
        component = "binary_sensor" if key in BINARY else "sensor"
        if key in BINARY:
            name, kind = BINARY[key]
            extra = {"device_class": kind} if kind else {}
            template = "{{ 'ON' if value_json." + key + " else 'OFF' }}"
        else:
            name, extra = SENSORS[key]
            template = "{{ value_json." + key + " }}"
        yield f"homeassistant/{component}/{identity}/{key}/config", {
            "unique_id": f"{identity}_{key}",
            "default_entity_id": f"{component}.restic_backup_{key}",
            "device": {"identifiers": [identity], "name": "Restic Backup", "sw_version": version},
            "name": name, "state_topic": base + "/state", "value_template": template,
            "availability_topic": base + "/availability", "expire_after": 150, **extra,
        }


class Telemetry:
    def __init__(self, data: Path, snapshot, version):
        self.data, self.snapshot, self.version = data, snapshot, version
        self._stop = threading.Event()
        self._refresh = threading.Event()
        self._thread = None
        try:
            path = data / "options.json"
            self.enabled = path.exists() and read_json(path).get("mqtt_enabled", False) is True
        except (OSError, ValueError, RuntimeError, AttributeError):
            self.enabled = False
        self._info = {"status": "connecting" if self.enabled else "disabled"}

    def info(self):
        return dict(self._info)

    def notify(self):
        self._refresh.set()

    def start(self):
        if self._thread:
            return
        if not self.enabled and not (self.data / "mqtt-identity.json").is_file():
            return
        self._thread = threading.Thread(target=self._run if self.enabled else self._retire,
                                        name="mqtt", daemon=True)
        self._thread.start()

    def _retire(self):
        """One cleanup for an installation that used MQTT before the switch."""
        try:
            path = self.data / "mqtt-identity.json"
            if read_json(path).get("retired") is True:
                return
            identity = self._identity()
            self._session(identity, broker_config(), retire=True)
            save(path, {"id": identity, "retired": True})
        except Exception:
            self._info = {"status": "disabled", "cleanup_pending": True}
            print("MQTT is disabled. Prior discovery cleanup will retry on next app startup.", flush=True)

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=4)

    def _identity(self):
        path = self.data / "mqtt-identity.json"
        if path.exists():
            identity = read_json(path)["id"]
            if not re.fullmatch(r"restic_backup_[a-f0-9]{16}", identity):
                raise ValueError("Invalid MQTT identity")
            return identity
        identity = "restic_backup_" + secrets.token_hex(8)
        save(path, {"id": identity})
        return identity

    def _run(self):
        delay = 5
        while not self._stop.is_set():
            try:
                self._session(self._identity(), broker_config())
            except Exception:
                # A missing service, stale credentials or broker failure must
                # never block the scheduler or leak connection details.
                if self._info["status"] == "connected":
                    delay = 5
                self._info = {"status": "unavailable"}
                self._stop.wait(delay)
                delay = min(delay * 2, 60)

    def _session(self, identity, config, *, retire=False):
        import paho.mqtt.client as mqtt

        base = f"restic_backup/{identity}"
        availability = base + "/availability"
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=identity)
        client.connect_timeout = 6
        if config.get("username"):
            client.username_pw_set(config["username"], config.get("password"))
        if config.get("ssl"):
            client.tls_set()
        if not retire:
            client.will_set(availability, "offline", qos=1, retain=True)
        client.max_queued_messages_set(64)
        announce = True

        def birth(_, __, message):
            nonlocal announce
            if message.topic == "homeassistant/status" and message.payload == b"online":
                announce = True

        def publish(topic, value):
            record = client.publish(topic, value, qos=1, retain=True)
            if record.rc != mqtt.MQTT_ERR_SUCCESS:
                raise ConnectionError
            return record

        client.on_message = birth
        try:
            client.connect(config["host"], int(config["port"]), keepalive=30)
            deadline = time.monotonic() + 10
            while not client.is_connected():
                if self._stop.is_set():
                    raise ConnectionError
                if time.monotonic() > deadline or client.loop(timeout=0.4):
                    raise ConnectionError
            if retire:
                records = [publish(topic, b"") for topic, _ in discovery(identity, self.version)]
                records.extend([publish(base + "/state", b""), publish(availability, b"")])
                deadline = time.monotonic() + 10
                while not all(record.is_published() for record in records):
                    if time.monotonic() > deadline or client.loop(timeout=0.4):
                        raise ConnectionError
                return
            # Re-enable cleanup on the next transition from MQTT to native.
            path = self.data / "mqtt-identity.json"
            if read_json(path).get("retired"):
                save(path, {"id": identity})
            if client.subscribe("homeassistant/status")[0] != mqtt.MQTT_ERR_SUCCESS:
                raise ConnectionError
            next_update = 0
            while not self._stop.is_set():
                if announce:
                    for topic, definition in discovery(identity, self.version):
                        publish(topic, json.dumps(definition))
                if announce or self._refresh.is_set() or time.monotonic() >= next_update:
                    self._refresh.clear()
                    values = self.snapshot()
                    state = {key: values[key] for key in (*SENSORS, *BINARY)}
                    publish(base + "/state", json.dumps(state, allow_nan=False))
                    next_update = time.monotonic() + (5 if state["running"] else 45)
                if announce:
                    announce = False
                    published = publish(availability, "online")
                    deadline = time.monotonic() + 10
                    while not published.is_published():
                        if time.monotonic() > deadline or client.loop(timeout=0.4):
                            raise ConnectionError
                    self._info = {"status": "connected", "topic": base}
                if client.loop(timeout=0.4):
                    raise ConnectionError
        finally:
            if retire:
                client.disconnect()
            elif client.is_connected():
                try:
                    record = publish(availability, "offline")
                    deadline = time.monotonic() + 2
                    while not record.is_published() and time.monotonic() < deadline:
                        if client.loop(timeout=0.2):
                            break
                finally:
                    client.disconnect()
