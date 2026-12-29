import json
import subprocess
import threading
from fractions import Fraction

LIMIT = 2 * 1024 * 1024
slots = threading.BoundedSemaphore(2)


def fps(stream):
    for name in ("avg_frame_rate", "r_frame_rate"):
        try:
            rate = float(Fraction(stream.get(name, "0")))
            if 0 < rate < 500:
                return round(rate, 3)
        except (ValueError, ZeroDivisionError, TypeError):
            continue
    return None


def describe(data):
    streams = data.get("streams", [])
    video = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video"
            and not s.get("disposition", {}).get("attached_pic")
        ),
        {},
    )
    transfer = video.get("color_transfer")
    side = [
        item.get("side_data_type", "").lower()
        for item in video.get("side_data_list", [])
    ]
    dynamic = {"smpte2084": "PQ / HDR", "arib-std-b67": "HLG", "bt709": "SDR"}.get(
        transfer
    )
    if any("dovi" in item or "dolby vision" in item for item in side):
        dynamic = "Dolby Vision"
    elif any("smpte2094-40" in item or "hdr10+" in item for item in side):
        dynamic = "HDR10+"
    elif transfer == "smpte2084" and any("mastering display" in item for item in side):
        dynamic = "HDR10"
    result = {
        "width": video.get("width"),
        "height": video.get("height"),
        "codec": video.get("codec_name"),
        "fps": fps(video),
        "range": dynamic,
        "pixel": video.get("pix_fmt"),
        "color": video.get("color_primaries"),
        "audio": [],
        "text": [],
    }
    for stream in streams:
        kind = stream.get("codec_type")
        if kind not in ("audio", "subtitle"):
            continue
        tags = stream.get("tags", {})
        code = str(tags.get("language", ""))[:14]
        title = str(tags.get("title", "")).lower()
        if code in ("por", "pt") and any(
            t in title for t in ("brazil", "brasil", "pt-br")
        ):
            code = "pt-BR"
        elif code in ("por", "pt") and any(
            t in title for t in ("portugal", "pt-pt", "european portuguese")
        ):
            code = "pt-PT"
        result["audio" if kind == "audio" else "text"].append(
            {
                "lang": code,
                "codec": stream.get("codec_name"),
                "channels": stream.get("channels"),
                "profile": str(stream.get("profile", ""))[:50],
            }
        )
    return result


def inspect_header(chunk):
    command = [
        "ffprobe",
        "-v",
        "quiet",
        "-protocol_whitelist",
        "pipe",
        "-format_whitelist",
        "matroska,webm,mov,mp4,m4a,3gp,3g2,mj2,mpegts,avi",
        "-probesize",
        str(LIMIT),
        "-analyzeduration",
        "1200000",
        "-show_streams",
        "-of",
        "json",
        "pipe:0",
    ]
    try:
        proc = subprocess.run(
            command,
            input=chunk,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=6,
            check=True,
        )
        return describe(json.loads(proc.stdout))
    except (subprocess.SubprocessError, OSError, ValueError, TypeError, AttributeError):
        return {}


def analyze(media, chunk):
    try:
        media["metadata"] = inspect_header(chunk)
    finally:
        media["probing"] = False
        slots.release()


def relay(response, media):
    content_range = response.headers.get("Content-Range", "")
    size = (
        content_range.split("/")[-1]
        if content_range
        else response.headers.get("Content-Length", "")
    )
    if size.isdigit():
        media["size"] = int(size)
    capture = (
        (response.status_code == 200 or content_range.startswith("bytes 0-"))
        and "metadata" not in media
        and not media.get("probing")
    )
    header = bytearray()

    def submit():
        if (
            len(header) >= 4096
            and not media.get("probing")
            and "metadata" not in media
            and slots.acquire(False)
        ):
            media["probing"] = True
            threading.Thread(
                target=analyze, args=(media, bytes(header)), daemon=True
            ).start()
        header.clear()

    try:
        for chunk in response.iter_content(128 * 1024):
            if capture:
                header.extend(chunk)
                if len(header) >= LIMIT:
                    submit()
                    capture = False
            yield chunk
    finally:
        if capture and len(header) >= 65536:
            submit()


def stats(media):
    return {
        "info": media.get("metadata"),
        "size": media.get("size"),
        "provider": "Jellyfin" if media.get("local") else "TorBox",
    }
