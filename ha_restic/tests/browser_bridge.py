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


def sample_files(command, created):
    """Operate only on the exact fixtures we created in the private source tmpfs."""
    volumes = {line.split()[4]: line.split(" - ")[1].split()[0]
               for line in Path("/proc/self/mountinfo").read_text().splitlines()}
    if (SOURCE != Path("/media/source") or SOURCE.resolve(strict=True) != SOURCE
            or volumes.get(str(SOURCE)) != "tmpfs" or not Path("/.dockerenv").is_file()
            or os.environ.get("HA_RESTIC_INTEGRATION") != "1"):
        raise RuntimeError("Missing disposable browser test source.")
    if command == "create" and not created:
        for index in range(24):
            file = SOURCE / f"review-{index:02d}.txt"
            with file.open("xb") as stream:
                stream.write(b"synthetic browser review")
            created[file] = file.stat()
        return {"created": len(created)}
    if command == "remove" and len(created) == 24:
        for file, prior in created.items():
            if (file.resolve(strict=True) != file or not os.path.samestat(file.lstat(), prior)
                    or prior.st_dev != SOURCE.stat().st_dev or file.stat().st_nlink != 1
                    or file.read_bytes() != b"synthetic browser review"):
                raise RuntimeError("Review fixture changed.")
        for file in created:
            file.unlink()
        created.clear()
        return {"removed": 24}
    raise RuntimeError("Unexpected review fixture command.")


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
    created = {}
    with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as service:
        service.control = server.Controller(DATA)
        threading.Thread(target=service.serve_forever, daemon=True).start()
        for line in sys.stdin:
            request = json.loads(line)
            if "samples" in request:
                result = sample_files(request["samples"], created)
                print(json.dumps(result), file=output, flush=True)
                continue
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
