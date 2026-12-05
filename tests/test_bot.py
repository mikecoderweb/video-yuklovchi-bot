import unittest

from videobot import config, downloader, media, security, texts
from videobot.handlers import Request, format_keyboard, quality_ladder
from videobot.storage import Storage


class SecurityTest(unittest.TestCase):
    def test_blocks_internal_addresses(self):
        for url in (
            "http://127.0.0.1/a", "http://localhost/a", "http://192.168.1.1/",
            "http://169.254.169.254/latest/meta-data", "http://[::1]/",
            "http://2130706433/", "http://1.1.1.1:22/", "http://u:p@1.1.1.1/",
            "file:///etc/passwd", "http://[bad",
        ):
            self.assertFalse(security.is_safe_url(url), url)

    def test_allows_public_ip(self):
        self.assertTrue(security.is_safe_url("https://1.1.1.1/video"))

    def test_platform_match_is_exact_domain(self):
        self.assertTrue(security.known_platform("https://m.youtube.com/x"))
        self.assertIsNone(security.known_platform("https://evilyoutube.com/x"))
        self.assertIsNone(security.known_platform("https://youtube.com.evil.test/x"))

    def test_generic_extractor_only_for_known_platforms(self):
        self.assertIn("-generic", downloader.base_opts("https://example.com")["allowed_extractors"])
        self.assertNotIn("-generic", downloader.base_opts("https://pin.it/a")["allowed_extractors"])


class FormatTest(unittest.TestCase):
    def test_vertical_video_uses_short_side(self):
        info = {"formats": [{"width": 1080, "height": 1920, "vcodec": "avc1"}]}
        self.assertEqual(downloader.available_qualities(info), [1080, 720, 480, 360])

    def test_ladder_skips_too_big(self):
        req = Request(1, "u", "k", "c", [1080, 720], {1080: config.MAX_BYTES * 2, 720: 10})
        self.assertEqual(quality_ladder(req, 1080)[0], 720)

    def test_callback_data_fits_telegram_limit(self):
        req = Request(1, "u", "k", "c", config.QUALITIES, {})
        for row in format_keyboard("a" * 12, req).inline_keyboard:
            for button in row:
                self.assertLessEqual(len(button.callback_data.encode()), 64)

    def test_clip_keeps_html_valid(self):
        self.assertEqual(texts.clip("ab&cd", 3), "ab&amp;")

    def test_probe_rotation(self):
        out = "Duration: 00:01:05.20\n Video: h264, yuv420p, 1920x1080, 30 fps\n rotation of -90 degrees"
        self.assertEqual(media.parse_probe(out), (1080, 1920, 65))


class StorageTest(unittest.TestCase):
    def test_cache_and_stats(self):
        s = Storage(":memory:")
        s.add_user(1)
        s.add_user(1)
        s.save_file("k", "video", "id", "c")
        s.count_download()
        s.count_download()
        self.assertEqual(s.get_file("k"), ("video", "id", "c"))
        self.assertEqual(s.stats(), {"users": 1, "downloads": 2, "cached": 1})


if __name__ == "__main__":
    unittest.main()
