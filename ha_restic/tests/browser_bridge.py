"""Relay browser requests over stdin to the real, isolated Ingress handler."""
import base64
import http.client
import json
import os
from pathlib import Path
import sys
import threading
from urllib.parse import urlsplit

import engine
import server
from test_engine import DATA, RESTORE, SOURCE, TARGET, EngineIntegrationTests


def main():
    if not Path("/.dockerenv").is_file() or os.environ.get("HA_RESTIC_INTEGRATION") != "1":
        raise RuntimeError("Only run in a disposable browser test container.")
    mounts = {line.split()[4]: line.split(" - ")[1].split()[0]
              for line in Path("/proc/self/mountinfo").read_text().splitlines()}
    for disk in (SOURCE, TARGET, RESTORE, DATA):
        if mounts.get(str(disk)) != "tmpfs" or any(disk.iterdir()):
            raise RuntimeError(f"Expected empty test volume: {disk}")
    output, sys.stdout = sys.stdout, sys.stderr
    (SOURCE / "original.txt").write_text("browser verification")
    fixture = EngineIntegrationTests()
    fixture.archives = []
    engine.create_archive = fixture.fake_supervisor
    server.INGRESS = "127.0.0.1"
    with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as service:
        service.control = server.Controller(DATA)
        threading.Thread(target=service.serve_forever, daemon=True).start()
        for line in sys.stdin:
            request = json.loads(line)
            if request.get("verify"):
                if (RESTORE / "original.txt").read_text() != "browser verification":
                    raise RuntimeError("Recovery mismatch")
                print('{"verified":true}', file=output, flush=True)
                break
            conn = http.client.HTTPConnection(*service.server_address, timeout=15)
            path = urlsplit(request["url"]).path.removeprefix("/ingress/test")
            headers = {k:v for k,v in request["headers"].items() if k in {"x-restic-ui", "content-type"}}
            conn.request(request["method"], path, (request["body"] or "").encode(), headers)
            reply = conn.getresponse()
            body = base64.b64encode(reply.read()).decode("ascii")
            print(json.dumps({"status": reply.status, "headers": dict(reply.getheaders()), "body": body}),
                  file=output, flush=True)
            conn.close()
        service.shutdown()


if __name__ == "__main__":
    main()
