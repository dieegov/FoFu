import base64
import http.client
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import pairing

HOST = "192.168.1.2:4332"
METEOR = pairing.METEOR + "abc/manifest.json"
TMDB = "header.payload.signature"


class PairingTests(unittest.TestCase):
    def setUp(self):
        self.saved = []
        self.config = {
            "host": "192.168.1.2",
            "port": 4332,
            "tmdb_read_token": "existing-secret",
        }
        self.pair = pair = pairing.Pairing(self.config, self.saved.append)
        self.peer = "192.168.1.9"
        test = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, code, data=b"", mime="application/json", ttl=0):
                self.send_response(code)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)

            def do_GET(self):
                self.client_address = (test.peer, 1)
                if not pair.handle(self):
                    self.reply(404)

            do_POST = do_HEAD = do_OPTIONS = do_GET

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def start(self, language="en"):
        make = pairing.qrcode.make
        with patch.object(pairing.qrcode, "make", wraps=make) as spy:
            self.result = self.pair.start(language)
        self.url = spy.call_args.args[0]
        return self.url.split("#")[1]

    def request(self, method="GET", body=None, path="/pair", **headers):
        client = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        self.addCleanup(client.close)
        headers = {k.replace("_", "-"): v for k, v in headers.items()}
        client.request(method, path, body, {"Host": HOST, **headers})
        response = client.getresponse()
        return response.status, response.read().decode()

    def post(self, secret, data, **headers):
        body = data if isinstance(data, (bytes, str)) else json.dumps(data)
        defaults = {
            "Origin": "http://" + HOST,
            "Content_Type": "application/json",
            "X_Pair": secret,
        }
        status, body = self.request("POST", body, **{**defaults, **headers})
        return status, json.loads(body)

    def test_phone_locales(self):
        for language in pairing.LANGUAGES:
            with self.subTest(language=language):
                self.start(language)
                status, page = self.request("GET")
                self.assertEqual(status, 200)
                self.assertIn(f'lang="{language}"', page)
                self.assertIn(
                    json.dumps(pairing.messages(language)["phone.title"]), page
                )
                self.pair.cancel()

    def test_qr_and_lifetime(self):
        self.assertFalse(self.pair.active())
        with patch.object(pairing.time, "monotonic", return_value=100) as clock:
            first = self.start()
            self.assertEqual(self.url, f"http://{HOST}/pair#{first}")
            prefix, data = self.result["qr"].split(",")
            self.assertEqual(prefix, "data:image/png;base64")
            self.assertTrue(base64.b64decode(data).startswith(b"\x89PNG"))
            clock.return_value = 279
            self.assertTrue(self.pair.active())
            clock.return_value = 280
            self.assertFalse(self.pair.active())
            self.assertNotEqual(first, self.start())
            self.pair.cancel()
            self.assertFalse(self.pair.active())

    def test_start_rejects_bad_context(self):
        with self.assertRaises(ValueError):
            self.pair.start("fr")
        self.config["host"] = "127.0.0.1"
        with self.assertRaises(ValueError):
            self.pair.start("en")
        self.assertFalse(self.pair.active())

    def test_page(self):
        self.assertEqual(self.request()[0], 410)
        for language in pairing.LANGUAGES:
            secret = self.start(language)
            status, body = self.request()
            self.assertEqual(status, 200)
            self.assertIn(f'<html lang="{language}">', body)
            self.assertNotIn("{{", body)
            self.assertNotIn(secret, body)
            self.assertNotIn("existing-secret", body)
        self.assertEqual(self.request("HEAD"), (200, ""))
        self.assertEqual(self.request("OPTIONS")[0], 405)
        for path in ("/", "/pair/", "/pair?x=1", "/api"):
            self.assertEqual(self.request(path=path)[0], 404)

    def test_request_boundary(self):
        secret = self.start()
        data = {"tmdb_read_token": TMDB}
        for status, headers in (
            (403, {"Host": "evil.example"}),
            (403, {"Origin": "http://evil.example"}),
            (403, {"Origin": "null"}),
            (403, {"X_Pair": "wrong"}),
            (403, {"X_Pair": "\xff"}),
            (415, {"Content_Type": "text/plain"}),
        ):
            with self.subTest(headers=headers):
                if "Host" in headers:
                    self.assertEqual(self.request(**headers)[0], status)
                else:
                    self.assertEqual(self.post(secret, data, **headers)[0], status)
        self.assertEqual(self.request("POST", "{}", X_Pair=secret)[0], 403)
        length = str(pairing.MAX_BODY + 1)
        self.assertEqual(self.post(secret, "", Content_Length=length)[0], 413)
        for peer in ("127.0.0.1", "8.8.8.8"):
            self.peer = peer
            self.assertEqual(self.request()[0], 403)
        self.assertEqual(self.saved, [])
        self.assertTrue(self.pair.active())

    def test_single_use(self):
        secret = self.start()
        data = {
            "tmdb_read_token": f" {TMDB} ",
            "jellyfin_url": "http://localhost:8096/",
            "jellyfin_token": "0123456789abcdef",
            "meteor_manifest": METEOR,
        }
        self.assertEqual(self.post(secret, data), (200, {"ok": True}))
        expected = {
            **data,
            "tmdb_read_token": TMDB,
            "jellyfin_url": "http://localhost:8096",
        }
        self.assertEqual(self.saved, [expected])
        self.assertFalse(self.pair.active())
        self.assertEqual(self.post(secret, data), (403, {"error": "expired"}))
        self.start()
        self.assertEqual(self.post(secret, data)[0], 403)

    def test_concurrent_consume(self):
        self.start()
        session = self.pair.current()
        results = []
        threads = [
            threading.Thread(target=lambda: results.append(self.pair.consume(session)))
            for _ in range(8)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(results.count(True), 1)

    def test_invalid_fields_keep_session(self):
        secret = self.start()
        key = "0123456789abcdef"
        for error, data in (
            ("form", "{"),
            ("form", "[" * 8000),
            ("form", []),
            ("form", {}),
            ("form", {"host": "10.0.0.1"}),
            ("tmdb_read_token", {"tmdb_read_token": ""}),
            ("tmdb_read_token", {"tmdb_read_token": 123456789}),
            ("tmdb_read_token", {"tmdb_read_token": "bad\r\ntoken"}),
            ("jellyfin_token", {"jellyfin_url": "http://localhost"}),
            ("jellyfin_url", {"jellyfin_token": key}),
            ("meteor_manifest", {"meteor_manifest": "http://localhost/manifest.json"}),
            ("meteor_manifest", {"meteor_manifest": METEOR + "?x=1"}),
        ):
            with self.subTest(data=data):
                self.assertEqual(self.post(secret, data), (400, {"error": error}))
        self.assertEqual(self.saved, [])
        self.assertTrue(self.pair.active())

    def test_jellyfin_urls(self):
        for url in (
            "http://127.0.0.1:8096",
            "http://[::1]:8096",
            "http://192.168.1.10:8096/jellyfin",
            "https://media.example",
        ):
            self.assertTrue(pairing.jellyfin(url), url)
        for url in (
            "ftp://host",
            "http://",
            "http://user:pass@host",
            "http://@host",
            "http://host?x",
            "http://host#",
            "http://host:99999",
            "http://host:0",
            "http://ho st",
            "http://host\\evil",
            "http://0.0.0.0",
            "http://169.254.169.254",
            "http://2852039166",
            "http://0x7f.1",
            "http://[::ffff:169.254.169.254]",
        ):
            self.assertFalse(pairing.jellyfin(url), url)

    def test_save_failure_is_opaque(self):
        def broken(changes):
            raise OSError("private detail")

        self.pair.save = broken
        secret = self.start()
        response = self.post(secret, {"tmdb_read_token": TMDB})
        self.assertEqual(response, (500, {"error": "save"}))
        self.assertFalse(self.pair.active())


if __name__ == "__main__":
    unittest.main()
