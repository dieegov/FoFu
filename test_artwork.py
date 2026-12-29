import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from artwork import Artwork


class ArtworkTest(unittest.TestCase):
    def test_persistence_eviction_and_clear(self):
        with tempfile.TemporaryDirectory() as directory:
            fetch = Mock(side_effect=lambda key: (key.encode(), "image/jpeg"))

            def open_cache():
                return Artwork(Path(directory), fetch, limit=5)

            cache = open_cache()
            with ThreadPoolExecutor(6) as pool:
                list(pool.map(cache, ["one"] * 10))
            self.assertEqual(open_cache()("one")[0], b"one")
            fetch.assert_called_once_with("one")
            cache("two")
            cache("one")
            self.assertEqual(fetch.call_count, 3)
            cache.cache_clear()
            cache("one")
            self.assertEqual(fetch.call_count, 4)

    def test_refresh_and_offline_fallback(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch("artwork.time.time") as clock,
        ):
            fetch = Mock(
                side_effect=[
                    (b"first", "image/jpeg"),
                    OSError(),
                    (b"second", "image/jpeg"),
                ]
            )
            cache = Artwork(Path(directory), fetch, lifetime=100)
            clock.return_value = 100
            cache("test")
            clock.return_value = 201
            self.assertEqual(cache("test")[0], b"first")
            self.assertEqual(cache("test")[0], b"second")
