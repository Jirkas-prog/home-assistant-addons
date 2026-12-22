"""MQTT tests never contact Home Assistant, a network broker, or real disks."""
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import discovery


DRIVE = "ad10ef92" * 2 + "a8cd"
SECOND = "c" * 20


def sample(**changes):
    values = dict(id=DRIVE, label="Systém SSD", model="PrivateModel", device="/dev/secret",
                  transport="private-protocol", serial="PrivateSerial", reason="PrivateReason",
                  status="ok", temperature=32.5, capacity=4_000_000_000_000, hours=365, cycles=42,
                  checked=datetime.now(timezone.utc).isoformat(),
                  attributes=[dict(name="PrivateAttribute", value="PrivateValue")])
    values.update(changes)
    return values


def announce(service, previous=None):
    records = []
    labels = service._announce(lambda *args: records.append(args), previous or {})
    return records, labels


def states(records):
    return {topic: payload for topic, payload, _ in records if topic.endswith("/state")}


def attributes(records):
    return [(topic, json.loads(payload), retain) for topic, payload, retain in records
            if topic.endswith("/attributes")]


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.publisher = discovery.Discovery()
        self.addCleanup(self.publisher.stop)

    def test_definitions_and_payloads_contain_only_allowed_data(self):
        drive = sample()
        self.publisher.update([drive])
        drive["label"] = "PrivateSerial"
        drive["status"] = "problem"
        records, _ = announce(self.publisher)
        configs = {topic: json.loads(value) for topic, value, retain in records if retain}
        self.assertEqual(len(configs), 5)
        self.assertEqual(len({c["unique_id"] for c in configs.values()}), len(configs))
        for topic, config in configs.items():
            self.assertTrue(topic.startswith("homeassistant/") and topic.endswith("/config"))
            self.assertNotIn("command_topic", config)
            self.assertIn(DRIVE, config["unique_id"])
            self.assertIn(DRIVE, config["availability_template"])
            self.assertEqual(config["availability_topic"], "drive_health/availability")
            self.assertGreater(config["expire_after"], discovery._HEARTBEAT)
            self.assertEqual(config["device"]["name"], "Systém SSD")
            self.assertIn(config["state_topic"], states(records))
            if "/binary_sensor/" not in topic:
                self.assertNotIn("json_attributes_topic", config)
        smart, = [v for k, v in configs.items() if "/binary_sensor/" in k]
        self.assertEqual(smart["name"], "SMART")
        self.assertEqual(smart["device_class"], "problem")
        self.assertEqual(smart["default_entity_id"], f"binary_sensor.drive_health_{DRIVE}_smart")
        self.assertEqual(discovery.smart_entity_id(DRIVE), smart["default_entity_id"])
        self.assertEqual(smart["json_attributes_topic"], f"drive_health/{DRIVE}/smart/attributes")
        self.assertFalse(smart.get("force_update"))
        self.assertEqual(attributes(records), [
            (smart["json_attributes_topic"], {"checked": drive["checked"]}, False)])
        self.assertEqual(states(records)[smart["state_topic"]], "OFF")
        self.assertEqual(states(records)[f"drive_health/{DRIVE}/hours/state"], "365")
        self.assertEqual(states(records)[f"drive_health/{DRIVE}/cycles/state"], "42")
        self.assertEqual(states(records)[f"drive_health/{DRIVE}/temperature/state"], "32.5")
        self.assertEqual(states(records)[f"drive_health/{DRIVE}/capacity/state"], "4000000000000")
        self.assertFalse(any(retain for topic, _, retain in records if topic.endswith("/state")))
        for forbidden in ("private", "/dev/", "secret", "serial", "model", "reason", "transport"):
            self.assertNotIn(forbidden, json.dumps(records).lower())

    def test_new_measurement_refreshes_unchanged_status_but_heartbeat_does_not(self):
        now = datetime.now(timezone.utc)
        first = now - timedelta(minutes=5)
        for status, expected in (("ok", "OFF"), ("problem", "ON")):
            with self.subTest(status=status):
                local_time = first.astimezone(timezone(timedelta(hours=2))).isoformat()
                self.publisher.update([sample(status=status, checked=local_time)])
                events, previous = announce(self.publisher)
                self.assertEqual(attributes(events), [
                    (f"drive_health/{DRIVE}/smart/attributes", {"checked": first.isoformat()}, False)])
                for labels in (previous, {}):  # heartbeat, then discovery after a reconnect
                    repeat, _ = announce(self.publisher, labels)
                    self.assertEqual(attributes(repeat), attributes(events))
                    self.assertEqual(states(repeat), states(events))
                self.publisher.update([sample(status=status, checked=now.isoformat().replace("+00:00", "Z"))])
                fresh, _ = announce(self.publisher, previous)
                self.assertEqual(states(fresh), states(events))
                self.assertEqual(states(fresh)[f"drive_health/{DRIVE}/smart/state"], expected)
                self.assertEqual(attributes(fresh), [
                    (f"drive_health/{DRIVE}/smart/attributes", {"checked": now.isoformat()}, False)])

    def test_drive_removed_or_unreadable_does_not_keep_stale_ok(self):
        self.publisher.update([sample(), sample(id=SECOND, status="problem")])
        events, previous = announce(self.publisher)
        self.assertEqual(states(events)[f"drive_health/{SECOND}/smart/state"], "ON")
        for state in ("unknown", "standby", None, "OK"):
            self.publisher.update([sample(status=state)])
            events, _ = announce(self.publisher, previous)
            self.assertFalse(states(events))
            self.assertFalse(attributes(events))
            self.assertEqual(events[-1], ("drive_health/availability", "offline", False))
        self.publisher.update([sample(id=SECOND, status="problem", temperature=float("nan"),
                                      cycles=True, hours=-1, capacity=0)])
        events, _ = announce(self.publisher, previous)
        self.assertEqual(states(events), {f"drive_health/{SECOND}/smart/state": "ON"})
        self.assertEqual([topic for topic, _, _ in attributes(events)],
                         [f"drive_health/{SECOND}/smart/attributes"])
        self.assertEqual(json.loads(events[-1][1]), {SECOND: ["smart"]})
        self.publisher.update([])
        self.assertEqual(announce(self.publisher)[0], [("drive_health/availability", "offline", False)])

    def test_no_current_value_from_invalid_or_expired_measurement(self):
        now = datetime.now(timezone.utc)
        for checked in [None, "invalid", "2026-01-01", now.replace(tzinfo=None).isoformat(),
                        now.isoformat() + "PrivateSerial", now.isoformat().replace("T", "\n"),
                        (now + timedelta(hours=1)).isoformat().replace("+00:00", "+00:60"),
                        (now + timedelta(days=1)).isoformat(),
                        (now - timedelta(minutes=25)).isoformat()]:
            self.publisher.update([sample(checked=checked)], interval=15)
            events, _ = announce(self.publisher)
            self.assertFalse(states(events))
            self.assertFalse(attributes(events))
        self.publisher.update([sample(checked=(now - timedelta(hours=12)).isoformat())], interval=1440)
        self.assertTrue(states(announce(self.publisher)[0]))
        with patch("discovery.time.monotonic", return_value=time.monotonic() + 13 * 3600):
            events, _ = announce(self.publisher)
            self.assertFalse(states(events))
            self.assertFalse(attributes(events))
        self.publisher.update([sample(checked=now.isoformat().replace("+00:00", "Z"))])
        self.assertTrue(states(announce(self.publisher)[0]))

    def test_invalid_identity_duplicates_and_private_labels_fail_closed(self):
        for identity in ("", "a" * 19, "a" * 21, "bad/topic", "/dev/sda", None):
            with self.assertRaises(ValueError):
                discovery.smart_entity_id(identity)
            self.publisher.update([sample(id=identity)])
            records, _ = announce(self.publisher)
            self.assertEqual(len(records), 1)
        self.publisher.update([sample(), sample(status="problem")])
        events, _ = announce(self.publisher)
        self.assertFalse(states(events))
        self.assertFalse(attributes(events))
        for label in ("/dev/sda", "My PrivateSerial disk", "sda", "bad\nname", None):
            self.publisher.update([sample(label=label)])
            self.assertEqual(announce(self.publisher)[1][DRIVE], "Drive")
        self.publisher.update([sample(label="X" * 100)])
        self.assertEqual(len(announce(self.publisher)[1][DRIVE]), 48)

    def test_only_new_or_renamed_drives_need_new_configs(self):
        self.publisher.update([sample()])
        _, previous = announce(self.publisher)
        self.publisher.update([sample(status="problem")])
        events, previous = announce(self.publisher, previous)
        self.assertFalse(any(retain for _, _, retain in events))
        self.publisher.update([sample(label="Data HDD")])
        events, previous = announce(self.publisher, previous)
        self.assertEqual(sum(retain for _, _, retain in events), 5)
        self.assertEqual(previous, {DRIVE: "Data HDD"})

    def test_supervisor_credentials_only_requested_from_known_local_endpoint(self):
        with patch.dict(os.environ, {"SUPERVISOR_TOKEN": "fixture"}, clear=True), \
                patch("discovery.http.client.HTTPConnection") as factory:
            connection = factory.return_value
            response = connection.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = b'{"result":"ok","data":{"host":"local","port":1883}}'
            self.assertEqual(discovery.broker_config(), {"host": "local", "port": 1883})
            factory.assert_called_once_with("supervisor", timeout=6)
            connection.request.assert_called_once_with("GET", "/services/mqtt",
                                                       headers={"Authorization": "Bearer fixture"})
            response.status = 302
            with self.assertRaises(ConnectionError):
                discovery.broker_config()
            self.assertEqual(connection.close.call_count, 2)

    def test_update_does_not_block_on_supervisor_or_expose_broker_failure(self):
        waiting, release = threading.Event(), threading.Event()

        def unavailable():
            waiting.set()
            release.wait(5)
            raise OSError("PrivateBrokerSecret")

        logs = io.StringIO()
        with patch("discovery.broker_config", unavailable), redirect_stdout(logs), redirect_stderr(logs):
            self.publisher.start()
            self.assertTrue(waiting.wait(2))
            worker = threading.Thread(target=self.publisher.update, args=([sample()],))
            worker.start()
            worker.join(timeout=1)
            release.set()
            self.assertFalse(worker.is_alive())
            self.publisher.stop()
        self.assertFalse(self.publisher.connected())
        self.assertNotIn("PrivateBrokerSecret", logs.getvalue())

    def test_paho_session_birth_and_offline_will_over_private_socket_pair(self):
        try:
            import paho.mqtt.client
        except ImportError:
            self.skipTest("Run inside the app image for the Paho wire test")

        config = dict(host="unused", port=1883)
        client = discovery._client(config)
        local, peer = socket.socketpair()
        self.addCleanup(peer.close)
        self.addCleanup(local.close)
        peer.settimeout(5)
        drive = sample()
        self.publisher.update([drive])

        def read_exact(n):
            data = bytearray()
            while len(data) < n:
                part = peer.recv(n - len(data))
                self.assertTrue(part)
                data.extend(part)
            return bytes(data)

        def packet():
            kind = read_exact(1)[0]
            length = 0
            for shift in range(0, 28, 7):
                octet = read_exact(1)[0]
                length += (octet & 127) << shift
                if octet < 128:
                    break
            return kind, read_exact(length)

        def receive():
            kind, body = packet()
            self.assertEqual(kind & 0xFE, 0x32)  # QoS 1, with or without retain
            offset = int.from_bytes(body[:2], "big") + 2
            topic = body[2:offset].decode()
            peer.sendall(b"\x40\x02" + body[offset:offset+2])
            return topic, body[offset+2:], bool(kind & 1)

        with patch("discovery.broker_config", return_value=config), \
                patch("discovery._client", return_value=client), \
                patch.object(client, "_create_socket", return_value=local):
            self.publisher.start()
            try:
                kind, connect = packet()
                self.assertEqual(kind, 0x10)
                self.assertIn(b"drive_health/availability", connect)
                self.assertIn(b"offline", connect)
                self.assertEqual(connect[7] & 0x2C, 0x2C)  # retained, QoS 1 will
                peer.sendall(b"\x20\x02\x00\x00")
                kind, subscribe = packet()
                self.assertEqual(kind, 0x82)
                self.assertIn(b"homeassistant/status", subscribe)
                peer.sendall(b"\x90\x03" + subscribe[:2] + b"\x00")
                self.assertEqual(receive(), ("drive_health/availability", b"offline", True))
                for repeat in range(2):
                    if repeat:
                        topic = b"homeassistant/status"
                        body = len(topic).to_bytes(2, "big") + topic + b"online"
                        peer.sendall(bytes([0x30, len(body)]) + body)
                    messages = [receive() for _ in range(12)]
                    self.assertTrue(self.publisher.connected())
                    self.assertEqual(sum(t.endswith("/config") and kept for t, _, kept in messages), 5)
                    self.assertIn((f"drive_health/{DRIVE}/smart/state", b"OFF", False), messages)
                    self.assertEqual(attributes(messages), [
                        (f"drive_health/{DRIVE}/smart/attributes", {"checked": drive["checked"]}, False)])
                    self.assertIn(DRIVE, json.loads(messages[-1][1]))
                self.publisher.update([])
                self.assertEqual(receive(), ("drive_health/availability", b"offline", False))
                self.publisher._stop.set()
                self.assertEqual(receive(), ("drive_health/availability", b"offline", True))
                self.assertEqual(packet(), (0xE0, b""))
            finally:
                self.publisher.stop()
            self.assertFalse(self.publisher.connected())
