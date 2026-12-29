import json
import os
import secrets
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from settings import LANGUAGES, messages, private, read


def build():
    os.umask(0o077)
    config = read()
    key_path = private() / "key"
    if not key_path.exists():
        with key_path.open("x") as f:
            f.write(secrets.token_urlsafe(32))
    key = key_path.read_text().strip()
    if len(key) < 32:
        raise SystemExit("Invalid device key")
    url = f"http://{config['host']}:{int(config['port'])}"
    out = Path(os.environ.get("FOFU_DIST", "dist")) / "tv"
    out.mkdir(parents=True, exist_ok=True)
    for name in (
        "app.js",
        "index.html",
        "config.xml",
        "style.css",
        "icon.png",
        "locale.js",
        "preferences.js",
        "playback.js",
        "setup.js",
    ):
        src = Path("app") / name
        if name == "config.xml":
            (out / name).write_text(src.read_text().replace("HOST_ORIGIN", url))
            ET.parse(out / name)
        else:
            shutil.copyfile(src, out / name)
    device = {
        "version": ET.parse(out / "config.xml").getroot().attrib["version"],
        "base": url,
        "key": key,
        "language": config["language"],
        "messages": messages(config["language"]),
        "guideLanguages": {lang: messages(lang) for lang in LANGUAGES},
        "subtitles": config["subtitles"],
    }
    (out / "device.js").write_text("const DEVICE=" + json.dumps(device) + ";\n")
    print(f"Private Tizen project ready in {out}. Do not distribute it.")


if __name__ == "__main__":
    build()
