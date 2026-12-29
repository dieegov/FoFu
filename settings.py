import ipaddress
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

LOCALES = Path(__file__).resolve().parent / "locales"


LANGUAGES = tuple(sorted(p.stem for p in LOCALES.glob("*.json")))
TRACK_LANGUAGES = ("en", "pt-BR", "pt-PT", "es", "ja", "zh-CN")


def messages(language):
    path = LOCALES / f"{language}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def read():
    path = Path(os.environ.get("ARVIO_CONFIG", "config.json"))
    if not path.exists():
        raise SystemExit("Copy config.example.json to config.json first.")
    config = json.loads(path.read_text(encoding="utf-8"))
    for field in ("host", "tv"):
        ip = ipaddress.IPv4Address(config[field])
        if not (ip.is_private and not ip.is_unspecified and not ip.is_reserved):
            raise SystemExit(f"Use a private IPv4 address for {field}")
    if not 1024 <= int(config["port"]) <= 65535:
        raise SystemExit("Invalid port")
    if config["language"] not in LANGUAGES:
        raise SystemExit("Unknown interface language")
    for field in ("audio", "animation_audio", "subtitles"):
        if config[field] not in (
            (*TRACK_LANGUAGES, "off") if field == "subtitles" else TRACK_LANGUAGES
        ):
            raise SystemExit(f"Unsupported value for {field}")
    for field in ("arvio_url", "jellyfin_url"):
        config[field] = config[field].rstrip("/")
        u = urlsplit(config[field])
        if config[field] and (
            u.scheme not in ("http", "https")
            or not u.hostname
            or u.username
            or u.query
            or u.fragment
        ):
            raise SystemExit(f"Invalid {field}")
    if config["meteor_manifest"] and not config["meteor_manifest"].startswith(
        "https://meteorfortheweebs.midnightignite.me/"
    ):
        raise SystemExit("Unsupported Meteor endpoint")
    return config


def private():
    folder = Path(os.environ.get("ARVIO_PRIVATE", "private"))
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder
