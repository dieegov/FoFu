import unittest
from unittest.mock import Mock

import media_info


class MediaInfoTests(unittest.TestCase):
    def test_file_signals(self):
        video = {
            "codec_type": "video",
            "width": 3840,
            "height": 2160,
            "avg_frame_rate": "24000/1001",
            "color_transfer": "smpte2084",
            "side_data_list": [{"side_data_type": "Mastering display metadata"}],
        }
        track = {
            "codec_type": "subtitle",
            "tags": {"language": "por", "title": "Português Brasil"},
        }
        data = media_info.describe({"streams": [video, track]})
        self.assertEqual(data["fps"], 23.976)
        self.assertEqual(data["range"], "HDR10")
        self.assertEqual(data["text"][0]["lang"], "pt-BR")
        video["side_data_list"] = [{"side_data_type": "DOVI configuration record"}]
        self.assertEqual(
            media_info.describe({"streams": [video]})["range"], "Dolby Vision"
        )
        self.assertIsNone(media_info.describe({})["range"])

    def test_seek_keeps_bytes_private(self):
        response = Mock(
            status_code=206, headers={"Content-Range": "bytes 90000-90003/100000"}
        )
        response.iter_content.return_value = [b"1234"]
        media = {"url": "private", "local": "none"}
        self.assertEqual(list(media_info.relay(response, media)), [b"1234"])
        self.assertEqual(
            media_info.stats(media),
            {"size": 100000, "provider": "Jellyfin", "info": None},
        )
