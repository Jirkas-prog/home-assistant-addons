"""Register the bundled Czech VSIX if code-server's CLI omitted its locale cache entry."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile


def register(data):
    installed = data / "extensions" / "extensions.json"
    if not installed.is_file():
        return
    extensions = json.loads(installed.read_bytes())
    extension = next((item for item in extensions
                      if item["identifier"]["id"].lower() == "ms-ceintl.vscode-language-pack-cs"), None)
    if not extension:
        return

    directory = data / "extensions" / extension["relativeLocation"]
    manifest = json.loads((directory / "package.json").read_bytes())
    locale = next(item for item in manifest["contributes"]["localizations"] if item["languageId"] == "cs")
    cache = data / "languagepacks.json"
    packs = json.loads(cache.read_bytes()) if cache.exists() else {}
    if packs.get("cs", {}).get("translations", {}).get("vscode"):
        return
    identifier = extension["identifier"]
    version = manifest["version"]
    identity = identifier.get("uuid") or identifier["id"]
    packs["cs"] = {
        "hash": hashlib.md5((identity + version).encode(), usedforsecurity=False).hexdigest(),
        "extensions": [{"extensionIdentifier": identifier, "version": version}],
        "label": locale.get("localizedLanguageName") or locale["languageName"],
        "translations": {item["id"]: str(directory / item["path"]) for item in locale["translations"]},
    }
    # The editor starts after this step and reads a complete JSON document.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=data, delete=False) as out:
        json.dump(packs, out, ensure_ascii=False)
    Path(out.name).replace(cache)


if __name__ == "__main__":
    try:
        register(Path(sys.argv[1]))
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
        print(f"Could not register the bundled language pack: {error}", file=sys.stderr)
