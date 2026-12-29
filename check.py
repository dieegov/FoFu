import requests

from settings import private, read

config = read()
if not (private() / "key").exists():
    raise SystemExit("Run build.py first")


def call(op, **data):
    try:
        response = requests.post(
            f"http://{config['host']}:{config['port']}/api",
            headers={"X-Device": (private() / "key").read_text().strip()},
            json=dict(op=op, **data),
            timeout=25,
        )
        if response.status_code == 403:
            raise SystemExit("Device key mismatch")
        response.raise_for_status()
        return response.json()
    except (ValueError, requests.RequestException):
        raise SystemExit(
            "Check server and settings for " + data.get("row", op)
        ) from None


home = call("home")
print("Bridge OK")
print("Trending:", len(call("rail", row="trending", type="movie")))
if home["jf"]:
    print("Jellyfin:", len(call("rail", row="library")))
if not home["jf"] and not home["meteor"]:
    print("No media provider configured")
