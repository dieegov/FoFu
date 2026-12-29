import base64
import io
import ipaddress
import json
import re
import secrets
import socket
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import qrcode

from settings import messages

TTL = 180
MAX_BODY = 8192
LANGUAGES = ("en", "pt-BR")
FIELDS = {"tmdb_read_token", "jellyfin_url", "jellyfin_token", "meteor_manifest"}
METEOR = "https://meteorfortheweebs.midnightignite.me/"
ICON = base64.b64encode(
    (Path(__file__).parent / "app" / "icon.png").read_bytes()
).decode()
PAGE = Path(__file__).with_name("pairing.html").read_text(encoding="utf-8")


class Invalid(ValueError):
    pass


def lan(address):
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        return False
    return ip.is_private and not (
        ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_reserved
    )


def token(value):
    return re.fullmatch(r"[A-Za-z0-9._~+/=-]{8,2048}", value)


def web_url(value):
    if len(value) > 2048 or not re.fullmatch(r"[!-~]+", value) or "\\" in value:
        return None
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError:
        return None
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or "@" in url.netloc
        or port == 0
        or "?" in value
        or "#" in value
    ):
        return None
    return url


def jellyfin(value):
    url = web_url(value)
    if not url:
        return False
    host = url.hostname.rstrip(".")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        try:
            socket.inet_aton(host)
        except OSError:
            return bool(re.fullmatch(r"[a-z0-9_-]+(\.[a-z0-9_-]+)*", host))
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_loopback or not (
        ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved
    )


def meteor(value):
    return (
        web_url(value) and value.startswith(METEOR) and value.endswith("/manifest.json")
    )


VALIDATORS = {
    "tmdb_read_token": token,
    "jellyfin_url": jellyfin,
    "jellyfin_token": token,
    "meteor_manifest": meteor,
}


def validate(data):
    if not isinstance(data, dict) or not data or not data.keys() <= FIELDS:
        raise Invalid("form")
    changes = {}
    for field, value in data.items():
        value = value.strip() if isinstance(value, str) else ""
        if not VALIDATORS[field](value):
            raise Invalid(field)
        changes[field] = value.rstrip("/") if field == "jellyfin_url" else value
    for field, other in (
        ("jellyfin_url", "jellyfin_token"),
        ("jellyfin_token", "jellyfin_url"),
    ):
        if field in changes and other not in changes:
            raise Invalid(other)
    return changes


class Pairing:
    def __init__(self, config, save):
        self.config = config
        self.save = save
        self.lock = threading.Lock()
        self.session = None

    def authority(self):
        return f"{self.config['host']}:{int(self.config['port'])}"

    def start(self, language):
        if language not in LANGUAGES:
            raise ValueError("Unknown interface language")
        if not lan(self.config["host"]):
            raise ValueError("Pairing needs a LAN host address")
        secret = secrets.token_urlsafe(32)
        output = io.BytesIO()
        qrcode.make(f"http://{self.authority()}/pair#{secret}").save(
            output, format="PNG"
        )
        with self.lock:
            self.session = (secret, time.monotonic() + TTL, language)
        encoded = base64.b64encode(output.getvalue()).decode()
        return {"qr": "data:image/png;base64," + encoded}

    def cancel(self):
        with self.lock:
            self.session = None

    def current(self):
        with self.lock:
            if self.session and time.monotonic() >= self.session[1]:
                self.session = None
            return self.session

    def active(self):
        return self.current() is not None

    def consume(self, session):
        with self.lock:
            if self.session is not session or time.monotonic() >= session[1]:
                return False
            self.session = None
            return True

    def handle(self, handler):
        if handler.path != "/pair":
            return False
        handler.close_connection = True
        session = self.current()
        if not lan(handler.client_address[0]) or handler.headers.get_all("Host") != [
            self.authority()
        ]:
            handler.reply(403)
        elif handler.command in ("GET", "HEAD"):
            if session:
                self.page(handler, session[2])
            else:
                handler.reply(410)
        elif handler.command == "POST":
            code, error = self.submit(handler, session)
            result = {"error": error} if error else {"ok": True}
            handler.reply(code, json.dumps(result).encode())
        else:
            handler.reply(405)
        return True

    def page(self, handler, language):
        body = (
            PAGE.replace("{{icon}}", ICON)
            .replace("{{language}}", language)
            .replace("{{nonce}}", secrets.token_urlsafe(16))
        )
        text = {
            k.removeprefix("phone."): v
            for k, v in messages(language).items()
            if k.startswith("phone.")
        }
        body = body.replace("{{messages}}", json.dumps(text).replace("<", "\\u003c"))
        handler.reply(200, body.encode(), "text/html; charset=utf-8")

    def submit(self, handler, session):
        headers = handler.headers
        lengths = headers.get_all("Content-Length") or []
        if (
            headers.get("Transfer-Encoding")
            or len(lengths) != 1
            or not re.fullmatch(r"[0-9]{1,9}", lengths[0])
        ):
            return 400, "form"
        size = int(lengths[0])
        if not 0 < size <= MAX_BODY:
            return 413, "form"
        try:
            handler.connection.settimeout(5)
            body = handler.rfile.read(size)
        except OSError:
            return 408, "form"
        if len(body) != size:
            return 400, "form"
        if headers.get_all("Origin") != ["http://" + self.authority()]:
            return 403, "form"
        supplied = headers.get("X-Pair", "").encode("utf-8", "surrogateescape")
        if not session or not secrets.compare_digest(supplied, session[0].encode()):
            return 403, "expired"
        if headers.get_content_type() != "application/json":
            return 415, "form"
        try:
            changes = validate(json.loads(body))
        except Invalid as error:
            return 400, str(error)
        except (ValueError, RecursionError):
            return 400, "form"
        if not self.consume(session):
            return 403, "expired"
        try:
            self.save(changes)
        except (ValueError, OSError):
            return 500, "save"
        return 200, None
