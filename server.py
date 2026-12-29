import concurrent.futures as cf
import ipaddress
import json
import os
import re
import secrets
import threading
import time
import urllib.parse as U
from contextvars import ContextVar
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests

import media_info
import preferences
import thumbnails
import torbox
from artwork import Artwork
from pairing import Pairing
from settings import messages, private, read

PROVIDER_ERRORS = (
    OSError,
    ValueError,
    LookupError,
    TypeError,
    StopIteration,
    AttributeError,
)
CONFIG = read()
TV = CONFIG["tv"]
JF = CONFIG["jellyfin_url"]
DATA = private()
if not (DATA / "key").is_file():
    raise SystemExit("Run python build.py first")
KEY = (DATA / "key").read_text().strip()
if len(KEY) < 32:
    raise SystemExit("Invalid device key")
TEXT = messages(CONFIG["language"])
language = ContextVar("language", default=CONFIG["language"])
VERSION = "0.4.0"
pool = cf.ThreadPoolExecutor(8)
cache = {}
tickets = {}
lock = threading.Lock()


def apply_connection(changes):
    global JF
    with lock:
        updated = {**CONFIG, **changes}
        preferences.save_json(
            Path(os.environ.get("ARVIO_CONFIG", "config.json")), updated
        )
        CONFIG.update(changes)
        JF = CONFIG["jellyfin_url"]
        cache.clear()
        tickets.clear()
        image.cache_clear()


pairing = Pairing(CONFIG, apply_connection)


def state():
    d = (
        json.loads(Path(CONFIG["state_file"]).read_text())["data"]
        if CONFIG["state_file"]
        else {"profiles": [{"name": "TV", "id": "tv"}]}
    )
    d.setdefault("installed.addons", [])
    if CONFIG["meteor_manifest"]:
        d["installed.addons"] = [
            {"name": "Meteor", "id": "manual", "manifestUrl": CONFIG["meteor_manifest"]}
        ] + [a for a in d["installed.addons"] if a["name"] != "Meteor"]
    p = next(
        p
        for p in d["profiles"]
        if p["id"] == d.get("activeProfileId", d["profiles"][0]["id"])
    )
    if p.get("isLocked") or p.get("isKidsProfile"):
        raise ValueError("restricted profile")
    return d, p


def addons(d):
    return [
        a
        for a in d["installed.addons"]
        if a.get("enabled", True) and a["id"] not in d.get("s.disabledAddonIds", [])
    ]


def ticket(data):
    with lock:
        now = time.time()
        if len(tickets) > 2400:
            for k in list(tickets):
                if (
                    tickets[k][0] < now
                    or len(tickets) > 2100
                    and tickets[k][1]["kind"] == "choice"
                ):
                    tickets.pop(k)
        key = secrets.token_urlsafe(24)
        tickets[key] = (now + (36000 if data["kind"] == "media" else 3600), data)
        return key


def lookup(k, kind):
    expires, r = tickets[k]
    if time.time() > expires or r["kind"] != kind:
        raise ValueError()
    return r


def cached(url, ttl=1200, headers=None):
    now = time.time()
    if url in cache and cache[url][0] > now:
        return cache[url][1]
    r = requests.get(url, headers=headers, timeout=(4, 10), allow_redirects=False)
    r.raise_for_status()
    data = r.json()
    with lock:
        if len(cache) > 220:
            cache.pop(next(iter(cache)))
        cache[url] = (now + ttl, data)
    return data


def tm(path, **kw):
    lang = {"en": "en-US", "es": "es-ES", "ja": "ja-JP"}.get(
        language.get(), language.get()
    )
    query = U.urlencode(dict(language=lang, **kw))
    if CONFIG["arvio_url"]:
        return cached(CONFIG["arvio_url"] + "/api/tmdb/" + path + "?" + query)
    if re.fullmatch(r"(movie|tv)/[0-9]+", path):
        query += "&append_to_response=external_ids"
    token = CONFIG["tmdb_read_token"]
    if not token:
        raise ValueError("No catalog")
    return cached(
        "https://api.themoviedb.org/3/" + path + "?" + query,
        headers={"Authorization": "Bearer " + token},
    )


def card(x, t=None):
    return {
        "id": int(x["id"]),
        "type": t or x.get("media_type"),
        "title": x.get("title") or x.get("name"),
        "year": (x.get("release_date") or x.get("first_air_date") or "")[:4],
        "score": round(x.get("vote_average") or 0, 1),
        "poster": x.get("poster_path"),
        "hero": x.get("backdrop_path"),
        "desc": (x.get("overview") or "")[:520],
    }


def jf(d):
    if not JF or not CONFIG["jellyfin_token"]:
        raise ValueError("Configure Jellyfin")
    return {"X-Emby-Token": CONFIG["jellyfin_token"]}


def library(d):
    h = jf(d)
    r = requests.get(
        JF + "/Items",
        headers=h,
        allow_redirects=False,
        params={
            "Recursive": True,
            "IncludeItemTypes": "Movie,Series",
            "Fields": "ProviderIds,Overview,MediaSources",
            "SortBy": "DateCreated",
            "SortOrder": "Descending",
            "Limit": 500,
        },
        timeout=5,
    )
    r.raise_for_status()
    return [
        x
        for x in r.json()["Items"]
        if x.get("ProviderIds", {}).get("Tmdb", "").isdigit()
    ]


def personal(p):
    f = DATA / ("history-" + re.sub("[^a-zA-Z0-9-]", "", p["id"]) + ".json")
    return f, json.loads(f.read_text()) if f.exists() else {}


def rail(q, d, p):
    name = q.get("row", "")
    t = q.get("type", "movie")
    if t not in ["movie", "tv"]:
        raise ValueError()
    if name == "recent":
        return [
            x
            for x in reversed(list(personal(p)[1].values()))
            if x.get("position", 0) > 0
        ][:20]
    if name == "list":
        items = next(
            (
                e["items"]
                for e in d.get("watchlistOutbox.v1:local-device", [])
                if e.get("profileId") == p["id"]
            ),
            [],
        )

        def image(s):
            return (
                "/" + s.split("/")[-1] if s and re.search(r"/[\w-]+\.jpg$", s) else None
            )

        return [
            {
                "id": x.get("tmdbId") or x["id"],
                "type": x["mediaType"],
                "title": x["title"],
                "desc": x.get("overview", ""),
                "year": x.get("year"),
                "poster": image(x.get("image")),
                "hero": image(x.get("backdrop")),
            }
            for x in items[:60]
        ]
    if name == "library":
        return [
            {
                "id": int(x["ProviderIds"]["Tmdb"]),
                "type": "movie" if x["Type"] == "Movie" else "tv",
                "title": x["Name"],
                "year": x.get("ProductionYear"),
                "desc": (x.get("Overview") or "")[:520],
                "poster": "jf/" + x["Id"],
                "hero": "bg/" + x["Id"],
                "local": True,
            }
            for x in library(d)
        ][:60]
    if name == "search":
        a = tm("search/multi", query=q["text"][:90])
    elif name == "trending":
        a = tm("trending/" + t + "/day")
    elif name in ("nfx", "dnp", "amp", "atp", "hbm"):
        add = next(a for a in addons(d) if a["name"] == "Streaming Catalogs")
        kind = "movie" if t == "movie" else "series"
        if not any(c["type"] == kind and c["id"] == name for c in add["catalogs"]):
            return []
        root = add["manifestUrl"].rsplit("/", 1)[0]
        if (
            U.urlsplit(root).hostname
            != "7a82163c306e-stremio-netflix-catalog-addon.baby-beamup.club"
        ):
            return []
        metas = cached(root + "/catalog/" + kind + "/" + name + ".json")["metas"]
        return [
            {
                "id": int(x["moviedb_id"]),
                "type": t,
                "title": x["name"],
                "year": str(x.get("year") or "")[:4],
                "desc": (x.get("description") or "")[:480],
                "poster": "im/" + x["id"],
                "hero": "ib/" + x["id"],
                "score": x.get("imdbRating"),
            }
            for x in metas
            if str(x.get("moviedb_id")).isdigit()
            and re.fullmatch("tt[0-9]+", x.get("id", ""))
        ][:24]
    else:
        a = tm(
            "discover/" + t,
            sort_by="popularity.desc",
            with_genres=name if name.isdigit() else "",
        )
    return [
        card(x)
        for x in a["results"]
        if x.get("media_type") in ["movie", "tv"] and x.get("poster_path")
    ][:20]


def matches_audio(code, preferred):
    if preferred in ("pt-PT", "pt-BR"):
        variants = (
            ("pt-pt", "por-pt", "ptp")
            if preferred == "pt-PT"
            else ("pob", "pt-br", "por-br", "ptb")
        )
        return code in ("pt", "por", *variants)
    return code.split("-")[0] in {
        "en": ("en", "eng"),
        "es": ("es", "spa"),
        "ja": ("ja", "jpn"),
        "zh-CN": ("zh", "zho", "chi", "cmn"),
    }.get(preferred, ())


AUDIO_HINTS = {
    "es": r"🇪🇸|🇲🇽|\b(?:SPA|SPANISH|ESPAÑOL|CASTELLANO|LATINO)\b",
    "ja": r"🇯🇵|\b(?:JPN|JAPANESE)\b|日本語",
    "zh-CN": r"🇨🇳|\b(?:ZHO|CHI|CHINESE|MANDARIN)\b|中文|国语",
    "pt-PT": r"🇵🇹|\bPT[- .]?PT\b|PORTUGUÊS DE PORTUGAL",
}


def local_choices(d, m, s, e, prefs=None):
    item = next(
        item
        for item in library(d)
        if item["ProviderIds"]["Tmdb"] == str(m["id"])
        and item["Type"] == ("Movie" if m["type"] == "movie" else "Series")
    )
    if e:
        item = next(
            item
            for item in requests.get(
                JF + "/Shows/" + item["Id"] + "/Episodes",
                headers=jf(d),
                allow_redirects=False,
                params={"Season": s, "Fields": "MediaSources"},
                timeout=4,
            ).json()["Items"]
            if item.get("IndexNumber") == e
        )
    key = ticket({"kind": "choice", "movie": m, "local": item["Id"], "s": s, "e": e})
    media = (item.get("MediaSources") or [{}])[0]
    streams = media.get("MediaStreams") or []
    width = max(
        [track.get("Width") or 0 for track in streams if track["Type"] == "Video"]
        or [0]
    )
    resolution_rank = 0 if width >= 3800 else 1 if width >= 1900 else 2
    risky = media.get("Container") in ("ogg", "ogv", "avi") or any(
        track.get("Codec") in ("dts", "truehd")
        for track in streams
        if track.get("IsDefault")
    )
    languages = [
        str(track.get("Language") or "").lower().replace("_", "-")
        for track in streams
        if track["Type"] == "Audio"
    ]
    preferred = m["audioPref"]
    match = any(matches_audio(code, preferred) for code in languages)
    audio_rank = (
        0
        if match
        else 1
        if not languages or any(language in ("", "und") for language in languages)
        else 2
    )
    return [
        {
            "key": key,
            "name": "NAS · "
            + ["4K", "1080p", "Jellyfin"][resolution_rank]
            + ((" · " + preferred.upper()) if match else ""),
            "label": messages(prefs["language"])["localFile"]
            if prefs
            else TEXT["localFile"],
            "size": media.get("Size") or item.get("Size"),
            "hdr": any(str(t.get("VideoRange", "")).upper() == "HDR" for t in streams),
            "local": True,
            "rank": (risky, audio_rank, resolution_rank, 0),
        }
    ]


def meteor(d, m, s, e, prefs=None):
    prefs = prefs or preferences.defaults(CONFIG)
    language.set(prefs["language"])
    video = messages(prefs["language"])["video"]
    add = next(a for a in addons(d) if a["name"] == "Meteor")
    root = add["manifestUrl"].rsplit("/", 1)[0]
    if not root.startswith("https://meteorfortheweebs.midnightignite.me/"):
        return []
    imdb = tm(m["type"] + "/" + str(m["id"]))["external_ids"]["imdb_id"]
    if not re.fullmatch("tt[0-9]+", imdb):
        return []
    route = "series/" + imdb + ":" + str(s) + ":" + str(e) if e else "movie/" + imdb
    streams = cached(root + "/stream/" + route + ".json", 300)["streams"]
    rows = []
    for x in streams:
        link = x.get("url", "")
        source_name = x.get("name", "")
        if (
            not link.startswith(root + "/play/")
            or "TB🌩" not in source_name
            or "⏳" in source_name
            or "download" in source_name.lower()
        ):
            continue
        hints = x.get("behaviorHints") or {}
        filename = hints.get("filename") or video
        description = x.get("description", "")
        has_brazilian_audio = bool(
            re.search(
                r"🇧🇷|\b(?:PT[- .]?BR|DUBLADO|BRAZILIAN)\b", description, re.IGNORECASE
            )
        )
        size = round((hints.get("videoSize") or 0) / 1073741824, 1)
        info = f"{source_name} {description} {filename}".upper()
        resolution = next(
            (
                v
                for field in (
                    filename.upper(),
                    source_name.upper(),
                    description.upper(),
                )
                if (
                    v := re.search(
                        r"(?<!\d)(2160|1080|720|576|480)(?:[PI]|(?!\d))", field
                    )
                )
            ),
            None,
        )
        height = (
            resolution[1]
            if resolution
            else (
                "2160"
                if re.search(r"(?<![A-Z0-9])4K(?![A-Z0-9])|\bUHD\b", info)
                else ""
            )
        )
        resolution_rank = {"2160": 0, "1080": 1}.get(height, 2)
        quality = "4K" if resolution_rank == 0 else height + "p" if height else video
        has_brazilian_audio = has_brazilian_audio or bool(
            re.search(
                r"(?:^|[ ._-])(?:PT[- .]?BR|DUBLADO|BRAZILIAN)(?:[ ._-]|$)",
                filename,
                re.IGNORECASE,
            )
        )
        other_language = not has_brazilian_audio and bool(
            re.search(
                r"\b(?:PL|ITA|RUS|HINDI|FRENCH|GERMAN|LEKTOR|LATINO|TAMIL|TELUGU|VOSTFR)\b",
                filename.upper(),
            )
        )
        hdr = "HDR" in info
        dolby_vision = bool(re.search(r"\bDV\b|DOVI|DOLBY[ .-]?VISION", info))
        compatible_audio = bool(
            re.search(r"AAC|E[ .-]?AC[ .-]?3|AC[ .-]?3|DDP|DD\+", info)
        )
        risky = (
            (dolby_vision and not hdr)
            or (not compatible_audio and bool(re.search("DTS|TRUE[ .-]?HD", info)))
            or "8K" in source_name.upper()
        )
        has_english_audio = bool(
            re.search(
                r"🇬🇧|🇺🇸|(?:^|[ ._\[\]()-])(?:ENG|ENGLISH|INGLES|INGLÊS)(?:[ ._\[\]()-]|$)",
                info,
            )
        )
        dual = "DUAL" in info or "MULTI" in info
        preferred = m["audioPref"]
        explicit = {"pt-BR": has_brazilian_audio, "en": has_english_audio}.get(
            preferred, False
        )
        if preferred in AUDIO_HINTS:
            explicit = bool(re.search(AUDIO_HINTS[preferred], info))
            audio_rank = (
                0
                if explicit
                else 1
                if dual or m["original"] == preferred.split("-")[0]
                else 2
            )
        elif preferred == "pt-BR":
            audio_rank = 0 if has_brazilian_audio else 1 if dual else 2
        else:
            likely = m["original"] == "en" and (
                dual or not (other_language or has_brazilian_audio)
            )
            audio_rank = (
                0
                if has_english_audio or likely
                else 2
                if other_language or has_brazilian_audio
                else 1
            )
        label = " · ".join(
            a
            for a in [
                quality,
                "HDR" if hdr else "",
                "PT-BR" if has_brazilian_audio else "",
                "EN" if has_english_audio else "",
                preferred.upper() if preferred in AUDIO_HINTS and explicit else "",
                str(size) + " GB" if size else "",
                "TorBox",
            ]
            if a
        )
        rank = (
            risky,
            audio_rank,
            resolution_rank,
            1,
            not explicit,
            other_language,
            height not in filename,
            not compatible_audio,
            "REMUX" in info or size > 45,
            prefs["hdr"] and not hdr,
            abs((size or 60) - (18 if resolution_rank == 0 else 7)),
        )
        rows.append(
            {
                "name": label,
                "label": filename[:140],
                "size": hints.get("videoSize"),
                "hdr": hdr,
                "choice": {
                    "kind": "choice",
                    "movie": m,
                    "url": link,
                    "s": s,
                    "e": e,
                    "info": U.urlsplit(link).path.split("/")[-2],
                    "filename": filename,
                    "size": hints.get("videoSize"),
                },
                "rank": rank,
            }
        )
    out = []
    seen = set()
    limits = [18, 10, 4]
    for row in preferences.prioritize(rows, prefs):
        resolution_rank = row["rank"][2]
        c = row.pop("choice")
        uid = (c["info"], c["filename"])
        if not limits[resolution_rank] or uid in seen:
            continue
        seen.add(uid)
        limits[resolution_rank] -= 1
        row["key"] = ticket(c)
        out.append(row)
    return out


def resolve(link):
    for _ in range(5):
        host = U.urlsplit(link).hostname or ""
        if not link.startswith("https://") or not (
            host == "meteorfortheweebs.midnightignite.me"
            or host.endswith((".torbox.app", ".tb-cdn.cx"))
        ):
            raise ValueError("host")
        if host.endswith((".torbox.app", ".tb-cdn.cx")) and host != "api.torbox.app":
            return link
        with requests.get(
            link,
            headers={"Range": "bytes=0-0"},
            stream=True,
            allow_redirects=False,
            timeout=12,
        ) as r:
            if not r.is_redirect:
                raise ValueError("redirect")
            link = U.urljoin(link, r.headers["Location"])
    raise ValueError("redirect")


def cloud_link(c, d):
    try:
        manifest = next(a["manifestUrl"] for a in addons(d) if a["name"] == "Meteor")
        key = torbox.credentials(manifest)
        ids = torbox.match(torbox.cloud(key), c["info"], c["filename"], c["size"])
        if ids:
            return torbox.direct(key, ids)
    except PROVIDER_ERRORS as error:
        print("Cloud lookup failed", type(error).__name__, flush=True)
    return None


def diagnostics(d):
    def check(provider):
        try:
            if provider == "jellyfin":
                if not JF:
                    return "notSet"
                library(d)
            elif provider == "torbox":
                addon = next((a for a in addons(d) if a["name"] == "Meteor"), None)
                if not addon:
                    return "notSet"
                torbox.cloud(torbox.credentials(addon["manifestUrl"]))
            else:
                tm("trending/movie/day")["results"]
            return "connected"
        except PROVIDER_ERRORS:
            return "failed"

    names = ["jellyfin", "torbox", "catalog"]
    return dict(zip(names, pool.map(check, names)))


def segments(choice, d):
    if not choice.get("local"):
        return []
    response = requests.get(
        JF + "/MediaSegments/" + choice["local"],
        headers=jf(d),
        timeout=5,
        allow_redirects=False,
    )
    if response.status_code != 200:
        return []
    return [
        {
            "type": item["Type"],
            "start": item["StartTicks"] // 10000,
            "end": item["EndTicks"] // 10000,
        }
        for item in response.json()["Items"]
        if item.get("Type") in ("Intro", "Outro")
    ]


def api(q):
    d, p = state()
    op = q["op"]
    prefs = preferences.load(DATA, p, CONFIG)
    language.set(prefs["language"])
    watched_file = preferences.profile_file(DATA, p, "watched")
    profile_id = str(p["id"])
    if op == "save":
        if q["profileId"] != profile_id:
            raise ValueError("Profile changed")
        prefs = preferences.validated(q["values"], CONFIG)
        with lock:
            preferences.save_json(
                preferences.profile_file(DATA, p, "preferences"), prefs
            )
        return {"prefs": prefs, "messages": messages(prefs["language"])}
    if op == "pair":
        return pairing.start(q.get("language", prefs["language"]))
    if op == "cancelPair":
        pairing.cancel()
        return {}
    if op == "pairStatus":
        return {"active": pairing.active()}
    if op == "diagnostics":
        return diagnostics(d)
    if op == "clear":
        with lock:
            cache.clear()
        image.cache_clear()
        return {}
    if op == "segments":
        return segments(lookup(q["key"], "media"), d)
    if op == "home":
        return {
            "profile": p["name"],
            "profileId": profile_id,
            "prefs": prefs,
            "options": preferences.OPTIONS,
            "defaults": preferences.defaults(CONFIG),
            "messages": messages(prefs["language"]),
            "version": VERSION,
            "configured": bool(CONFIG["tmdb_read_token"] or CONFIG["arvio_url"]),
            "meteor": any(x["name"] == "Meteor" for x in addons(d)),
            "jf": bool(JF),
            "catalogs": any(a["name"] == "Streaming Catalogs" for a in addons(d)),
            "watchlist": bool(CONFIG["state_file"]),
            "recent": rail({"row": "recent"}, d, p),
        }
    if op == "rail":
        rows = rail(q, d, p)
        if (
            prefs["hideWatched"]
            and q["row"] not in ("search", "recent")
            and watched_file.exists()
        ):
            watched = set(json.loads(watched_file.read_text()))
            rows = [
                row
                for row in rows
                if str(row["id"]) not in watched or row["type"] != "movie"
            ]
        return rows
    if op == "event":
        if q["event"] in [
            "boot",
            "ready",
            "prepare",
            "playing",
            "failed",
            "image",
            "exception",
        ]:
            print(q["event"], int(q.get("ms", 0)), flush=True)
        return {}
    if op in ["detail", "episodes", "sources"]:
        t = q["type"]
        i = int(q["id"])
        s = int(q.get("season") or 0)
        e = int(q.get("episode") or 0)
        if t not in ("movie", "tv") or i < 1:
            raise ValueError()
        path = t + "/" + str(i)
        if op == "episodes":
            return [
                {"num": x["episode_number"], "name": x.get("name") or ""}
                for x in tm(path + "/season/" + str(s))["episodes"]
                if x.get("episode_number")
            ]
        x = tm(path)
        m = card(x, t)
        m["audioPref"] = (
            prefs["animation_audio"]
            if any(g.get("id") == 16 for g in x.get("genres", []))
            else prefs["audio"]
        )
        m["original"] = x.get("original_language")
        if op == "detail":
            m["seasons"] = [
                a["season_number"]
                for a in x.get("seasons", [])
                if a.get("season_number") and a.get("episode_count", 1) > 0
            ]
            m["resume"] = personal(p)[1].get(path, {})
            return m
        if (t == "tv") != (e > 0 and s > 0):
            raise ValueError()
        futures = [
            pool.submit(f, d, m, s, e, prefs)
            for f in ([local_choices] if JF else [])
            + ([meteor] if any(a["name"] == "Meteor" for a in addons(d)) else [])
        ]
        rows = []
        for f in futures:
            try:
                rows.extend(f.result(timeout=12))
            except PROVIDER_ERRORS as err:
                print("source", type(err).__name__, flush=True)
        rows = preferences.prioritize(rows, prefs)
        for row in rows:
            del row["rank"]
        print(
            "choices", len(rows), "4K", sum("4K" in x["name"] for x in rows), flush=True
        )
        return rows
    if op == "mediaInfo":
        return media_info.stats(lookup(q["key"], "media"))
    if op == "play":
        c = lookup(q["key"], "choice")
        url = (
            JF + "/Videos/" + c["local"] + "/stream?static=true"
            if c.get("local")
            else (cloud_link(c, d) or resolve(c["url"]))
        )
        return {"ticket": ticket(dict(c, kind="media", url=url))}
    if op == "progress":
        c = lookup(q["key"], "media")
        m = c["movie"]
        pos = int(q["pos"])
        duration = int(q["duration"])
        with lock:
            f, items = personal(p)
            index = m["type"] + "/" + str(m["id"])
            items.pop(index, None)
            if m["type"] == "movie" and duration and pos >= duration * 0.96:
                watched = (
                    json.loads(watched_file.read_text())
                    if watched_file.exists()
                    else []
                )
                if str(m["id"]) not in watched:
                    preferences.save_json(watched_file, watched + [str(m["id"])])
            if pos > 5000 and (not duration or pos < duration * 0.96):
                items[index] = dict(
                    m, position=pos, duration=duration, season=c["s"], episode=c["e"]
                )
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(list(items.items())[-80:])))
            tmp.replace(f)
        return {}
    raise ValueError()


images = threading.BoundedSemaphore(6)


def fetch_artwork(key):
    with images:
        headers = {}
        if re.fullmatch(r"(jf|bg)/[a-fA-F0-9-]{32,36}", key):
            kind, i = key.split("/")
            headers = jf(state()[0])
            url = (
                JF
                + "/Items/"
                + i
                + "/Images/"
                + ("Primary?maxWidth=300" if kind == "jf" else "Backdrop?maxWidth=1280")
            )
        elif re.fullmatch(r"(im|ib)/tt[0-9]+", key):
            kind, i = key.split("/")
            url = (
                "https://images.metahub.space/"
                + ("poster/small/" if kind == "im" else "background/medium/")
                + i
                + "/img"
            )
        elif re.fullmatch(r"(p|b)/[A-Za-z0-9_-]+\.jpg", key):
            kind, i = key.split("/")
            url = (
                "https://image.tmdb.org/t/p/"
                + ("w342/" if kind == "p" else "w1280/")
                + i
            )
        else:
            raise ValueError()
        r = requests.get(url, headers=headers, timeout=8, allow_redirects=False)
        r.raise_for_status()
        if not r.headers.get("Content-Type", "").startswith("image/"):
            raise ValueError()
        return r.content, r.headers["Content-Type"]


image = Artwork(DATA, fetch_artwork)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        if self.path == "/pair":
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            return super().end_headers()
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type,X-Device")
        self.send_header("Access-Control-Allow-Methods", "POST,GET,HEAD,OPTIONS")
        super().end_headers()

    def reply(self, code, data=b"", mime="application/json", ttl=0):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header(
            "Cache-Control", "private, max-age=" + str(ttl) if ttl else "no-store"
        )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_OPTIONS(self):
        self.reply(204)

    def allow(self):
        if self.path.split("?")[0] == "/pair":
            if not pairing.handle(self):
                self.reply(404)
            return False
        if self.client_address[0] not in (TV, CONFIG["host"]):
            self.reply(403)
            return False
        return True

    def do_POST(self):
        if not self.allow():
            return
        if self.path != "/api" or not secrets.compare_digest(
            self.headers.get("X-Device", ""), KEY
        ):
            return self.reply(403)
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n < 8192:
                return self.reply(400)
            q = json.loads(self.rfile.read(n))
            result = api(q)
        except PROVIDER_ERRORS as e:
            print("api error", type(e).__name__, flush=True)
            return self.reply(502, b"{}")
        self.reply(200, json.dumps(result, ensure_ascii=False).encode())

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.allow():
            return
        sent = False
        try:
            if self.path.startswith("/img/"):
                data, mime = image(self.path[5:])
                return self.reply(200, data, mime, 86400)
            if self.path.startswith("/thumb/"):
                return thumbnails.serve(self, lookup)
            if self.path.startswith("/frame-input/"):
                key = thumbnails.source(self)
            elif self.path.startswith("/video/"):
                key = self.path.split("/")[2].split(".")[0]
            else:
                return self.reply(404)
            c = lookup(key, "media")
            h = jf(state()[0]) if c.get("local") else {}
            h["Accept-Encoding"] = "identity"
            rg = self.headers.get("Range", "")
            if rg and re.fullmatch(r"bytes=\d+-\d*", rg):
                h["Range"] = rg
            with requests.get(
                c["url"], stream=True, headers=h, timeout=(7, 45), allow_redirects=False
            ) as r:
                if r.status_code not in (200, 206):
                    return self.reply(502)
                preview = self.path.startswith("/frame-input/")
                if preview and r.status_code != 206:
                    return self.reply(416)
                self.send_response(r.status_code)
                for k in [
                    "Content-Length",
                    "Content-Range",
                    "Content-Type",
                    "Accept-Ranges",
                    "Last-Modified",
                    "ETag",
                ]:
                    if (
                        k == "Content-Type"
                        and c.get("filename")
                        and not r.headers.get(k, "").startswith("video/")
                    ):
                        suffix = c["filename"].lower().rsplit(".", 1)[-1]
                        self.send_header(
                            k,
                            {
                                "mkv": "video/x-matroska",
                                "mp4": "video/mp4",
                                "ts": "video/mp2t",
                                "avi": "video/x-msvideo",
                            }.get(suffix, r.headers.get(k, "application/octet-stream")),
                        )
                    elif k in r.headers:
                        self.send_header(k, r.headers[k])
                self.end_headers()
                sent = True
                if self.command != "HEAD":
                    for b in (
                        thumbnails.chunks(r) if preview else media_info.relay(r, c)
                    ):
                        self.wfile.write(b)
        except (ConnectionResetError, BrokenPipeError):
            pass
        except PROVIDER_ERRORS:
            if not sent:
                self.reply(502)


class Server(ThreadingHTTPServer):
    request_queue_size = 50

    def verify_request(self, r, addr):
        return addr[0] in (TV, CONFIG["host"]) or (
            ipaddress.ip_address(addr[0]).is_private and pairing.active()
        )

    def handle_error(self, *args):
        pass


if __name__ == "__main__":
    if bool(JF) != bool(CONFIG["jellyfin_token"]):
        raise SystemExit("Set both Jellyfin fields")
    Server((CONFIG["host"], int(CONFIG["port"])), Handler).serve_forever()
