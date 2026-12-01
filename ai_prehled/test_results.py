import io
import json
import os
import tempfile
import unittest
from functools import partial
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlencode, quote

from server import Dashboard
import workspace


@unittest.skipUnless(os.open in os.supports_dir_fd, "The add-on runs on Linux")
class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "AI_workspace"
        self.replies = self.root / "Odpovedi"
        self.replies.mkdir(parents=True)
        self.name = "Výsledek & kontrola.md"
        self.body = "Ověřeno.\n".encode()
        (self.replies / self.name).write_bytes(self.body)
        for method in ("list_results", "open_result"):
            replacement = partial(getattr(workspace, method), root=self.root)
            patcher = patch.object(workspace, method, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def request(self, path, peer="172.30.32.2", **query):
        target = path + ("?" + urlencode(query) if query else "")
        sock = Mock()
        sock.makefile.return_value = io.BytesIO(f"GET {target} HTTP/1.0\r\n\r\n".encode())
        response = bytearray()
        sock.sendall.side_effect = response.extend
        Dashboard(sock, (peer, 1), Mock())
        headers, body = bytes(response).split(b"\r\n\r\n", 1)
        return headers.decode("ascii"), body

    def test_mobile_entry_and_nested_result(self):
        self.assertIn(b'href="./results"', self.request("/")[1])
        self.assertIn(b'src="./results.js"', self.request("/results")[1])
        self.assertIn(b"refreshFiles", self.request("/results.js")[1])
        self.assertEqual(json.loads(self.request("/api/results")[1])["folders"], ["Odpovedi"])
        listing = json.loads(self.request("/api/results", folder="Odpovedi")[1])
        self.assertEqual([item["name"] for item in listing["files"]], [self.name])
        query = {"folder": "Odpovedi", "name": self.name}
        self.assertEqual(json.loads(self.request("/api/preview", **query)[1]),
                         {"text": self.body.decode(), "truncated": False})
        headers, original = self.request("/api/download", **query)
        self.assertIn("attachment; filename*=UTF-8''" + quote(self.name, safe=""), headers)
        self.assertEqual(original, self.body)

    def test_preview_boundary_and_original_bytes(self):
        content = b"x" * (workspace.PREVIEW_BYTES - 1) + "říjen".encode()
        (self.root / "large.TXT").write_bytes(content)
        data = json.loads(self.request("/api/preview", name="large.TXT")[1])
        self.assertTrue(data["truncated"])
        self.assertEqual(data["text"], "x" * (workspace.PREVIEW_BYTES - 1))
        self.assertEqual(self.request("/api/download", name="large.TXT")[1], content)

    def test_only_workspace_documents_are_visible(self):
        for name in ("AGENTS.md", ".private.md", "binary.bin"):
            (self.root / name).write_text("fixture")
        (self.root / "alias.txt").symlink_to(self.replies / self.name)
        (self.root / "alias-folder").symlink_to(self.replies, target_is_directory=True)
        data = json.loads(self.request("/api/results")[1])
        self.assertEqual(data, {"folders": ["Odpovedi"], "files": []})
        for path in ("/api/results", "/api/preview", "/api/download", "/results"):
            self.assertIn("403", self.request(path, peer="127.0.0.1")[0].splitlines()[0])
        self.assertIn("404", self.request("/api/preview", folder="Odpovedi", name="removed.md")[0].splitlines()[0])
        self.assertIn("400", self.request("/api/preview", name="AGENTS.md")[0].splitlines()[0])


if __name__ == "__main__":
    unittest.main()
