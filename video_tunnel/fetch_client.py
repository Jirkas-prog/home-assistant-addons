"""Fetch only the pinned Go client sources and verify their unmodified upstream bytes."""
import concurrent.futures
import hashlib
import json
import shutil
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REV = "42048569117cc26089195a359d8ce8ca4a9bf77e"
SOURCE = Path("upstream")

def fetch(entry):
    name, expected = entry
    with urllib.request.urlopen(f"https://raw.githubusercontent.com/steelbrain/ffmpeg-over-ip/{REV}/{name}",timeout=45) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected source digest for {name}")
    path = SOURCE/name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)

if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch,json.loads((HERE/"upstream-sources.json").read_text()).items()))
    main = SOURCE/"cmd/client/main.go"
    code = main.read_text()
    if code.count("handler.HandleMessage(") != 1:
        raise ValueError("Unexpected client dispatch")
    main.write_text(code.replace("handler.HandleMessage(","handler.ScopedMessage("))
    for name in ("scope.go","scope_test.go"):
        shutil.copyfile(HERE/name,SOURCE/"internal/filehandler"/name)
