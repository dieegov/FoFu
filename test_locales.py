import json
import os
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from string import Formatter
from unittest.mock import patch

from build import build
from settings import LANGUAGES, LOCALES, messages


class LocaleTests(unittest.TestCase):
    def test_keys_and_parameters(self):
        english = messages("en")
        for path in LOCALES.glob("*.json"):
            translated = messages(path.stem)
            self.assertEqual(translated.keys(), english.keys(), path.name)
            for key, text in translated.items():
                with self.subTest(locale=path.stem, key=key):
                    self.assertTrue(text.strip())
                    self.assertEqual(self.fields(text), self.fields(english[key]))

    @staticmethod
    def fields(text):
        return sorted(name for _, name, _, _ in Formatter().parse(text) if name)

    def test_packaged_language(self):
        root = Path.cwd()
        config = json.loads(Path("config.example.json").read_text())
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, ARVIO_CONFIG="config.json", ARVIO_PRIVATE="private"),
        ):
            Path(folder, "app").symlink_to(root / "app", target_is_directory=True)
            with chdir(folder):
                for language in LANGUAGES:
                    config["language"] = language
                    Path("config.json").write_text(json.dumps(config))
                    build()
                    script = Path("dist/tv/device.js").read_text()
                    device = json.loads(
                        script.removeprefix("const DEVICE=").strip().removesuffix(";")
                    )
                    self.assertEqual(device["messages"], messages(language))
                    self.assertEqual(device["language"], language)
                    self.assertEqual(
                        device["guideLanguages"][language], messages(language)
                    )
                    self.assertEqual(device["subtitles"], config["subtitles"])
