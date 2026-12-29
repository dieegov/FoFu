import json
import os
import secrets
from pathlib import Path

from settings import LANGUAGES, TRACK_LANGUAGES

OPTIONS = {
    "quality": ["auto", "4K", "1080p"],
    "hdr": [True, False],
    "maxSize": [0, 5, 10, 20, 30, 50, 80],
    "autoplay": [True, False],
    "skipIntro": [False, True],
    "skipCredits": [False, True],
    "audio": list(TRACK_LANGUAGES),
    "animation_audio": ["pt-BR", "en", *TRACK_LANGUAGES[2:]],
    "subtitles": ["pt-BR", "en", "off", *TRACK_LANGUAGES[2:]],
    "fontSize": [36, 44, 52, 62],
    "color": ["white", "yellow", "mint"],
    "background": ["shadow", "dim", "black"],
    "offset": list(range(-3000, 3001, 250)),
    "language": list(LANGUAGES),
    "hideWatched": [False, True],
    "motion": [True, False],
    "local": [True, False],
}


def defaults(config):
    values = {name: config.get(name, options[0]) for name, options in OPTIONS.items()}
    return dict(values, fontSize=44, offset=0, order=[], hidden=[])


def validated(values, config):
    result = defaults(config)
    for key, value in values.items():
        if key in ("order", "hidden"):
            if (
                not isinstance(value, list)
                or len(value) > 24
                or not all(isinstance(item, str) and len(item) < 36 for item in value)
                or len(set(value)) != len(value)
            ):
                raise ValueError(key)
        elif (
            key not in OPTIONS
            or type(value) is not type(OPTIONS[key][0])
            or value not in OPTIONS[key]
        ):
            raise ValueError(key)
        result[key] = value
    return result


def save_json(path, values):
    temp = path.with_name(path.name + "." + secrets.token_hex(6))
    try:
        with os.fdopen(
            os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
        ) as handle:
            json.dump(values, handle, indent=2)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def profile_file(folder, profile, kind):
    return Path(folder) / (kind + "-" + str(profile["id"]).encode().hex() + ".json")


def load(folder, profile, config):
    path = profile_file(folder, profile, "preferences")
    return validated(json.loads(path.read_text()) if path.exists() else {}, config)


def prioritize(rows, prefs):
    limit = prefs["maxSize"] * 1024**3
    if limit:
        rows = [row for row in rows if row.get("size") and row["size"] <= limit]

    def score(row):
        risky, audio, resolution, *rest = row["rank"]
        target = {"4K": 0, "1080p": 1}.get(prefs["quality"])
        return (
            risky,
            audio,
            target is not None and resolution != target,
            resolution,
            prefs["local"] and not row.get("local", False),
            prefs["hdr"] and not row.get("hdr", False),
            *rest[1:],
        )

    return sorted(rows, key=score)
