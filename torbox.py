import base64
import json
import urllib.parse as U

import requests


def credentials(manifest):
    config = json.loads(base64.urlsafe_b64decode(manifest.split("/")[-2] + "==="))
    return next(
        service["apiKey"]
        for service in config["services"]
        if service["name"].lower() == "torbox"
    )


def cloud(key):
    r = requests.get(
        "https://api.torbox.app/v1/api/torrents/mylist",
        headers={"Authorization": "Bearer " + key},
        params={"limit": 100},
        timeout=6,
    )
    r.raise_for_status()
    return [
        x
        for x in r.json()["data"]
        if x.get("download_present") and x.get("download_finished")
    ]


def match(items, info, fname, size):
    for item in items:
        if item.get("hash", "").lower() != info.lower():
            continue
        matches = [
            x
            for x in item.get("files", [])
            if not x.get("infected")
            and not x.get("zipped")
            and (not size or int(x.get("size", -1)) == int(size))
            and fname.split("/")[-1] in (x.get("short_name"), x["name"].split("/")[-1])
        ]
        if len(matches) == 1:
            return item["id"], matches[0]["id"]


def direct(key, ids):
    r = requests.get(
        "https://api.torbox.app/v1/api/torrents/requestdl",
        params={
            "token": key,
            "torrent_id": ids[0],
            "file_id": ids[1],
            "redirect": "false",
        },
        timeout=9,
        allow_redirects=False,
    )
    r.raise_for_status()
    link = r.json()["data"]
    p = U.urlsplit(link)
    if (
        p.scheme != "https"
        or not p.hostname
        or not p.hostname.endswith((".torbox.app", ".tb-cdn.cx"))
        or p.port not in (None, 443)
        or p.username
    ):
        raise ValueError(
            "unexpected CDN: " + ".".join((p.hostname or "").split(".")[-2:])
        )
    return link
