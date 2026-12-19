"""Native integration boundary, local discovery and transition tests."""
import http.client
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import native
import server
import storage
import telemetry


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("storage.sync_dir"))
        self.enterContext(patch("server.subprocess.check_output", return_value="restic test"))
        self.enterContext(patch("server.list_mounts", return_value={}))
        self.enterContext(patch("server.mounted_paths", return_value=set()))
        self.control = server.Controller(self.data)
        self.native = self.control.native
        self.api = self.enterContext(patch("native.supervisor._api", return_value={"slug": "local_ha_restic"}))

    def test_discovery_identity_also_works_without_broker(self):
        self.native._offer()
        pair = self.native.pairing()
        self.assertEqual(pair["host"], "local-ha-restic")
        self.assertEqual(pair["port"], 8099)
        self.api.assert_called_with("/discovery", "POST", {"service": "restic_backup", "config": pair})
        self.assertEqual(self.native.info()["status"], "offered")
        self.assertNotIn(pair["token"], json.dumps(self.control.state()))
        other = server.Controller(self.data).native
        other._offer()
        self.assertEqual(pair, other.pairing())
        self.assertFalse(self.control.telemetry.enabled)
        with patch("telemetry.broker_config") as service:
            self.control.telemetry.start()
            self.control.telemetry.stop()
            service.assert_not_called()

    def test_pairing_fallback_and_invalid_host(self):
        self.api.side_effect = [{"slug": "invalid/host"}, {"slug": "0123abcd_ha_restic"}, OSError()]
        with self.assertRaises(ValueError):
            self.native._offer()
        self.assertIsNone(self.native.pairing())
        with self.assertRaises(OSError):
            self.native._offer()
        self.assertEqual(self.native.pairing()["host"], "0123abcd-ha-restic")
        self.assertFalse(self.native.authorized("Bearer invalid"))
        self.assertFalse(self.native.authorized("Bearer é"))

    def test_authenticated_read_does_not_grant_management(self):
        self.native._offer()
        token = self.native.pairing()["token"]
        self.control.job.update(message="private", logs=["private"], plan={"token": "private"})
        httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        httpd.control = self.control
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()

        def request(path, key=token, method="GET"):
            con = http.client.HTTPConnection(*httpd.server_address, timeout=5)
            try:
                con.request(method, path, headers={"Authorization": "Bearer " + key} if key else {})
                r = con.getresponse()
                return r.status, r.read()
            finally:
                con.close()

        for key in ("", "wrong"):
            self.assertEqual(request("/api/telemetry", key)[0], 401)
        self.assertEqual(request("/api/pairing")[0], 403)
        self.assertEqual(request("/api/integration.zip")[0], 403)
        self.assertEqual(request("/api/state")[0], 403)
        self.assertEqual(request("/api/backup", method="POST")[0], 403)
        code, result = request("/api/telemetry")
        self.assertEqual(code, 200)
        values = json.loads(result)
        self.assertEqual(set(values), {"instance", "version", "state"})
        self.assertEqual(set(values["state"]), set(telemetry.SENSORS) | set(telemetry.BINARY))
        self.assertNotIn(b"private", result)
        self.assertNotIn(token.encode(), result)
        self.assertEqual(self.native.info()["status"], "connected")
        with patch("native.time.monotonic", return_value=self.native._last_request + 46):
            self.assertEqual(self.native.info()["status"], "unavailable")
        with patch("server.INGRESS", "127.0.0.1"):
            self.assertEqual(json.loads(request("/api/pairing", "")[1]), self.native.pairing())
            code, data = request("/api/integration.zip", "")
        self.assertEqual(code, 200)
        self.assertNotIn(token.encode(), data)
        with ZipFile(BytesIO(data)) as z:
            prefix = "custom_components/restic_backup/"
            self.assertEqual(set(z.namelist()), {prefix + f for f in native.COMPONENT_FILES})
            self.assertEqual(json.loads(z.read(prefix + "manifest.json"))["version"], server.VERSION)
            for name in native.COMPONENT_FILES:
                src = z.read(prefix + name)
                if name.endswith(".py"):
                    compile(src, name, "exec")
                else:
                    json.loads(src)

    def test_disabling_mqtt_retires_only_the_previous_installation_once(self):
        p = self.control.telemetry
        identity = p._identity()
        with patch("telemetry.broker_config", return_value={}), patch.object(p, "_session") as session:
            p._retire()
            p._retire()
            session.assert_called_once_with(identity, {}, retire=True)
        self.assertEqual(p.info(), {"status": "disabled"})
        self.assertEqual(p._identity(), identity)

    def test_retirement_can_retry_without_blocking_native_readings(self):
        p = self.control.telemetry
        p._identity()
        with patch("telemetry.broker_config", side_effect=OSError("private")):
            p._retire()
        self.assertEqual(p.info(), {"status": "disabled", "cleanup_pending": True})
        self.native._offer()
        self.assertEqual(self.native.read()["state"]["status"], "waiting_for_source")
