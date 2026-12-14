import hashlib
import io
import platform
import urllib.request
import zipfile
from pathlib import Path

arch, digest = {
    "aarch64": ("arm64", "ebfff2d962586025bdb21e6c3758a068b31519d65d136d979767b1a3b7fa338d"),
    "x86_64": ("amd64", "ae2ac0e856659ced2f0808a442a46b321a8df536cdb71ea1dcdf253171fcea62"),
}[platform.machine()]
url = f"https://github.com/steelbrain/ffmpeg-over-ip/releases/download/v7.0.0/linux-{arch}-ffmpeg-over-ip-client.zip"
with urllib.request.urlopen(url, timeout=90) as response:
    archive = response.read()
if hashlib.sha256(archive).hexdigest() != digest:
    raise ValueError("Unexpected client checksum")
with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
    Path("client").write_bytes(bundle.read("ffmpeg-over-ip-client"))
