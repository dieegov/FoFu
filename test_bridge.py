import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import requests

import build


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/api/tmdb/"):
            data = {
                "id": 7,
                "title": "Test",
                "genres": [{"id": 16}] if "/movie/7?" in self.path else [],
                "original_language": "en",
            }
        elif self.headers.get("X-Emby-Token") != "fixture-secret":
            return self.send_error(403)
        elif self.path.startswith("/MediaSegments/"):
            data = {
                "Items": [
                    {"Type": "Intro", "StartTicks": 10000000, "EndTicks": 600000000}
                ]
            }
        elif self.path.startswith("/Items"):
            data = {
                "Items": [
                    {
                        "Id": "a" * 32,
                        "Name": "Test",
                        "Type": "Movie",
                        "ProviderIds": {"Tmdb": "7"},
                        "MediaSources": [
                            {
                                "MediaStreams": [
                                    {"Type": "Video", "Width": 3840},
                                    {"Type": "Audio", "Language": "pob"},
                                ]
                            }
                        ],
                    }
                ]
            }
        elif (
            self.path.startswith("/Videos/")
            and self.headers.get("Range") == "bytes=1-3"
        ):
            self.send_response(206)
            self.send_header("Content-Range", "bytes 1-3/5")
            self.send_header("Content-Length", "3")
            self.end_headers()
            self.wfile.write(b"123")
            return
        else:
            return self.send_error(404)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())


class TestBridge(unittest.TestCase):
    def serve(self, cls, handler):
        server = cls(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return "http://127.0.0.1:" + str(server.server_port)

    def test_play(self):
        host = self.serve(ThreadingHTTPServer, Fixture)
        config = json.loads(Path("config.example.json").read_text())
        config.update(
            arvio_url=host, jellyfin_url=host, jellyfin_token="fixture-secret"
        )
        root = Path.cwd()
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.dict(os.environ, ARVIO_CONFIG="config.json", ARVIO_PRIVATE="private"),
        ):
            import shutil

            shutil.copytree("app", Path(temp) / "app")
            os.chdir(temp)
            try:
                Path("config.json").write_text(json.dumps(config))
                build.build()
                self.assertNotIn(
                    "fixture-secret", Path("dist/tv/device.js").read_text()
                )
                import server

                self.check_ranking(server)
                base = self.serve(server.Server, server.Handler)
                self.assertEqual(
                    requests.post(base + "/api", timeout=3).status_code, 403
                )

                def call(op, **kw):
                    r = requests.post(
                        base + "/api",
                        headers={"X-Device": server.KEY},
                        json=dict(op=op, **kw),
                        timeout=5,
                    )
                    r.raise_for_status()
                    self.assertNotIn("fixture-secret", r.text)
                    return r.json()

                home = call("home")
                profile = home["profileId"]
                defaults = home["defaults"]
                self.assertEqual(home["prefs"], defaults)
                call(
                    "save",
                    profileId=profile,
                    values={
                        **defaults,
                        "language": "pt-BR",
                        "audio": "pt-BR",
                        "maxSize": 5,
                    },
                )
                self.assertEqual(call("home")["prefs"]["language"], "pt-BR")
                self.assertEqual(
                    call("detail", type="movie", id=8)["audioPref"], "pt-BR"
                )
                self.assertEqual(call("sources", type="movie", id=7), [])
                with patch.object(
                    server,
                    "state",
                    return_value=(
                        {"installed.addons": []},
                        {"id": "second", "name": "Test"},
                    ),
                ):
                    self.assertEqual(call("home")["prefs"], defaults)
                call("save", profileId=profile, values=defaults)
                movie = {"type": "movie", "id": 7}
                self.assertEqual(call("detail", **movie)["audioPref"], "pt-BR")
                self.assertEqual(call("detail", type="movie", id=8)["audioPref"], "en")
                pick = call("sources", **movie)[0]
                self.assertEqual(pick["label"], server.TEXT["localFile"])
                self.assertIn("PT-BR", pick["name"])
                self.assertIn("4K", pick["name"])
                key = call("play", key=pick["key"])["ticket"]
                self.assertEqual(
                    call("segments", key=key),
                    [{"type": "Intro", "start": 1000, "end": 60000}],
                )
                res = requests.get(
                    base + "/video/" + key, headers={"Range": "bytes=1-3"}, timeout=3
                )
                self.assertEqual((res.status_code, res.content), (206, b"123"))
                call("progress", key=key, pos=30000, duration=60000)
                self.assertEqual(call("home")["recent"][0]["position"], 30000)
                with (
                    patch.dict(server.CONFIG, arvio_url="", tmdb_read_token="mock"),
                    patch.object(server, "cached", return_value={}) as fetch,
                ):
                    server.tm("movie/7")
                    self.assertIn(
                        "append_to_response=external_ids", fetch.call_args.args[0]
                    )
            finally:
                os.chdir(root)

    def check_ranking(self, server):
        root = "https://meteorfortheweebs.midnightignite.me/test"
        addon = {
            "id": "fixture",
            "name": "Meteor",
            "manifestUrl": root + "/manifest.json",
        }
        state = {"installed.addons": [addon]}
        names = ["Example.Dublado.1080p.UHD.mkv", "Example.ENG.2160p.mkv"]
        streams = [
            {
                "name": "TB🌩 4K",
                "url": f"{root}/play/{index}/file",
                "behaviorHints": {"filename": name},
            }
            for index, name in enumerate(names)
        ]
        metadata = {"external_ids": {"imdb_id": "tt123"}}
        with (
            patch.object(server, "tm", return_value=metadata),
            patch.object(server, "cached", return_value={"streams": streams}),
        ):
            for language, quality in [("en", "4K"), ("pt-BR", "1080p")]:
                movie = {
                    "type": "movie",
                    "id": 7,
                    "audioPref": language,
                    "original": "en",
                }
                first = server.meteor(state, movie, 0, 0)[0]
                self.assertTrue(first["name"].startswith(quality))
                self.assertIn(language.upper(), first["name"])
