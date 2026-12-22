"""No block devices, real broker, or Supervisor credentials are used by these tests."""
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import monitor
import server


def disk():
    return dict(model="Test disk", transport="USB", capacity=8_000_000_000,
                identifier="fixture-bridge", instance=(1, "7", "mock"))


def probe(serial="test-internal"):
    return dict(status="ok", reason="", model="Test disk", temperature=32, hours=57, cycles=10,
                _serial=serial, _wwn="", attributes=[{"name": "wear", "value": 2}],
                unexpected="must stay private", checked="2026-01-03T11:00:00+00:00")


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.options = self.data / "options.json"
        self.options.write_text(json.dumps({"drives": [{"device": "/dev/sda", "label": "Photos"}]}))
        self.hw = self.enterContext(patch("monitor.hardware", return_value=disk()))
        self.read = self.enterContext(patch("monitor.read_drive", return_value=probe()))
        self.mqtt = Mock()
        self.mqtt.connected.return_value = False
        self.m = monitor.Monitor(self.data, self.mqtt)

    def test_empty_configuration_and_no_unrequested_probe(self):
        self.options.write_text("{}")
        empty = monitor.Monitor(self.data, self.mqtt)
        empty.scan()
        self.assertEqual(empty.state(), dict(interval=60, drives=[], running=False, mqtt=False))
        self.read.assert_not_called()

    def test_persistence_and_no_private_identifiers(self):
        self.m.scan()
        first = self.m.state()["drives"][0]
        self.assertEqual(first["label"], "Photos")
        self.assertEqual(first["status"], "ok")
        self.assertEqual(first["entity"], f"binary_sensor.drive_health_{first['id']}_smart")
        self.mqtt.update.assert_called_once_with([first], interval=60)
        self.m.request("settings", {"interval": 270})
        self.assertTrue(self.m.state()["running"])
        with self.assertRaises(RuntimeError):
            self.m.request("refresh", {})
        other = monitor.Monitor(self.data, self.mqtt)
        other.scan()
        self.assertEqual(other.interval, 270)
        self.assertEqual(other.drives[0]["id"], first["id"])
        for text in (json.dumps(first), (self.data / "monitor.json").read_text(),
                     str(self.mqtt.update.call_args)):
            self.assertNotIn("test-internal", text)
            self.assertNotIn("fixture-bridge", text)
            self.assertNotIn("must stay private", text)

    def test_swap_same_capacity_same_bridge_needs_confirmation(self):
        self.m.scan()
        first = self.m.drives[0]["id"]
        self.read.return_value = probe("test-replacement")
        self.m.scan()
        self.assertEqual(self.m.drives[0]["reason"], "identity_changed")
        self.assertEqual(self.m.drives[0]["status"], "unknown")
        with self.assertRaises(RuntimeError):
            self.m.request("rebind", dict(id="other", confirm=True))
        with self.assertRaises(ValueError):
            self.m.request("rebind", dict(id=first, confirm=1))
        self.m.request("rebind", dict(id=first, confirm=True))
        replacement = monitor.Monitor(self.data, self.mqtt)
        replacement.scan()
        self.assertNotEqual(first, replacement.drives[0]["id"])
        self.assertEqual(replacement.drives[0]["status"], "ok")

    def test_unsupported_paths_never_passed_to_command(self):
        for bad in ("/dev/sda1", "/dev/nvme0n1p2", "/dev/../bad", "/dev/null", "/dev/sda --test"):
            self.options.write_text(json.dumps(dict(drives=[dict(device=bad)])))
            invalid = monitor.Monitor(self.data, self.mqtt)
            invalid.scan()
            self.assertEqual(invalid.drives[0]["reason"], "unmapped")
        self.read.assert_not_called()

    def test_disconnected_standby_failure_and_replacement_during_probe(self):
        self.hw.return_value = None
        self.m.scan()
        self.assertEqual(self.m.drives[0]["reason"], "not_available")
        self.read.assert_not_called()
        self.hw.side_effect = [disk(), dict(disk(), instance="different")]
        self.m.scan()
        self.assertEqual(self.m.drives[0]["reason"], "identity_changed")
        self.hw.side_effect = None
        self.hw.return_value = disk()
        self.read.side_effect = OSError("private")
        self.m.scan()
        self.assertEqual(self.m.drives[0]["reason"], "probe_failed")
        self.read.side_effect = None
        self.read.return_value = dict(status="standby", reason="standby")
        self.m.scan()
        self.assertEqual(self.m.drives[0]["status"], "standby")

    def test_duplicate_identity_is_not_reported_healthy(self):
        self.options.write_text(json.dumps(dict(drives=[dict(device="/dev/sda"), dict(device="/dev/sdb")])))
        c = monitor.Monitor(self.data, self.mqtt)
        c.scan()
        self.assertEqual([d["status"] for d in c.drives], ["unknown", "unknown"])

    def test_malformed_settings_and_failed_disks(self):
        for item in (True, 1, 0, 1441, 30.0, "15"):
            with self.assertRaises(ValueError):
                self.m.request("settings", dict(interval=item))
        with patch("monitor._atomic", side_effect=OSError):
            with self.assertRaises(OSError):
                self.m.request("settings", dict(interval=30))
        self.assertEqual(self.m.interval, 60)
        with self.assertRaises(ValueError):
            self.m.request("refresh", {"device": "/dev/sda"})

    def test_ingress_routes_and_guards(self):
        app = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        app.monitor = self.m
        threading.Thread(target=app.serve_forever, daemon=True).start()
        self.addCleanup(app.server_close)
        self.addCleanup(app.shutdown)

        def fetch(path, body=None, token=True):
            conn = http.client.HTTPConnection(*app.server_address, timeout=5)
            headers = {"Content-Type": "application/json"}
            if token:
                headers["X-Drive-Health"] = "1"
            conn.request("GET" if body is None else "POST", path,
                         None if body is None else json.dumps(body), headers)
            reply = conn.getresponse()
            result = reply.status, reply.read()
            conn.close()
            return result
        self.assertEqual(fetch("/api/state")[0], 403)
        with patch("server.INGRESS", "127.0.0.1"):
            self.assertEqual(fetch("/api/settings", {"interval": 60}, False)[0], 403)
            self.assertEqual(fetch("/../options.json")[0], 404)
            self.assertEqual(fetch("/api/refresh", {"device": "/dev/sda"})[0], 400)
            self.assertEqual(fetch("/api/settings", {"interval": 15})[0], 200)
            self.assertEqual(fetch("/api/refresh", {})[0], 409)
            self.assertEqual(json.loads(fetch("/api/state")[1])["interval"], 15)
            self.assertEqual(fetch("/api/system", {})[0], 400)
