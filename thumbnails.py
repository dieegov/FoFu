import re
import secrets
import subprocess
from functools import lru_cache
from threading import Lock

_worker = Lock()
_inputs = {}
_latest = None


def source(handler):
    if handler.client_address[0] != handler.server.server_address[0]:
        raise ValueError("preview input")
    return _inputs[handler.path]


def serve(handler, lookup):
    global _latest
    match = re.fullmatch(r"/thumb/([\w-]{32})/([0-9]{1,5})\.jpg", handler.path)
    if not match:
        return handler.reply(404)
    key, second = match.groups()
    lookup(key, "media")
    request = object()
    _latest = request
    if not _worker.acquire(timeout=7):
        return handler.reply(503)
    try:
        data = None
        if request is _latest:
            try:
                data = frame(handler.server.server_address, key, int(second))
            except (OSError, subprocess.SubprocessError):
                pass
    finally:
        _worker.release()
    if not data:
        return handler.reply(503)
    return handler.reply(200, data, "image/jpeg", 300)


@lru_cache(maxsize=96)
def frame(address, key, second):
    host, port = address
    path = "/frame-input/" + secrets.token_urlsafe(18)
    _inputs[path] = key
    try:
        result = subprocess.run(
            [
                "nice",
                "-n",
                "10",
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-protocol_whitelist",
                "http,tcp",
                "-format_whitelist",
                "matroska,webm,mov,mp4,m4a,3gp,3g2,mj2,mpegts,avi",
                "-rw_timeout",
                "4000000",
                "-threads",
                "1",
                "-analyzeduration",
                "300000",
                "-probesize",
                "524288",
                "-ss",
                str(second),
                "-noaccurate_seek",
                "-skip_frame",
                "nokey",
                "-i",
                f"http://{host}:{port}{path}",
                "-map",
                "0:v:0",
                "-frames:v",
                "1",
                "-vf",
                "scale=400:224:force_original_aspect_ratio=decrease,pad=400:224:(ow-iw)/2:(oh-ih)/2",
                "-c:v",
                "mjpeg",
                "-q:v",
                "5",
                "-threads",
                "1",
                "-f",
                "image2pipe",
                "pipe:1",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=7,
            check=True,
        )
        if not result.stdout.startswith(b"\xff\xd8"):
            raise OSError("Missing preview")
        return result.stdout
    finally:
        _inputs.pop(path, None)


def chunks(response):
    for index, chunk in enumerate(response.iter_content(128 * 1024)):
        if index >= 96:
            break
        yield chunk
