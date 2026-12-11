from videobot import notify
from videobot.storage import Storage
from unittest import mock

import yt_dlp
import tempfile
import re
import unittest
from pathlib import Path

from videobot import access, admin, config, downloader, gallery, media, music, security, texts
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
    def test_users_limits_and_cache(self):
        s = Storage(":memory:")
        s.add_user(1)
        s.add_user(1)
        s.set_lang(1, "ru")
        s.set_blocked(2, True)
        s.save_file("k", "video", "id", "c")
        s.log_download(1, "youtube.com")
        self.assertEqual(s.get_file("k"), ("video", "id", "c"))
        self.assertEqual((s.get_lang(1), s.is_blocked(2), s.user_ids()), ("ru", True, [1]))
        self.assertEqual(s.downloads_today(1), 1)
        self.assertEqual(s.stats()["sites"], [("youtube.com", 1)])


class TextTest(unittest.TestCase):
    def test_every_text_has_all_languages_with_same_placeholders(self):
        for key, variants in texts._T.items():
            self.assertEqual(len(variants), len(texts.LANGS), key)
            fields = [sorted(re.findall(r"{(\w+)}", v)) for v in variants]
            self.assertTrue(all(f == fields[0] for f in fields), key)


class GalleryTest(unittest.TestCase):
    def test_only_known_platform_posts(self):
        self.assertTrue(gallery.is_gallery_url("https://www.instagram.com/p/abc/"))
        self.assertFalse(gallery.is_gallery_url("https://www.instagram.com/reel/abc/"))
        self.assertFalse(gallery.is_gallery_url("https://evil.test/p/abc"))

    def test_instagram_stories(self):
        self.assertTrue(gallery.is_story_url("https://www.instagram.com/stories/user/123/"))
        self.assertTrue(gallery.is_gallery_url("https://www.instagram.com/stories/user/123/"))
        self.assertFalse(gallery.is_story_url("https://evil.test/stories/user/123/"))

    def test_embed_picks_largest_photo(self):
        page = (
            '<div data-media-type="GraphImage"><img class="EmbeddedMediaImage" src="https://a.fbcdn.net/s.jpg" '
            'srcset="https://a.fbcdn.net/s.jpg?x=1&amp;y=2 640w,https://a.fbcdn.net/l.jpg?x=1&amp;y=2 1080w">'
        )
        self.assertEqual(gallery.parse_embed(page), "https://a.fbcdn.net/l.jpg?x=1&y=2")
        self.assertIsNone(gallery.parse_embed(page.replace("GraphImage", "GraphSidecar")))
        self.assertIsNone(gallery.parse_embed(page.replace("a.fbcdn.net", "evil.test")))

    def test_youtube_bot_check_is_not_called_private(self):
        error = Exception("Sign in to confirm you’re not a bot. Use --cookies")
        self.assertEqual(texts.error_key(error), "blocked")

    def test_cookie_summary_never_prints_values(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "cookies.txt"
            f.write_text("#HttpOnly_.instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tSECRET123\n")
            text = config.cookie_summary(str(f))
        self.assertIn("instagram.com: 1 ta, login bor", text)
        self.assertIn("youtube.com: 0 ta, login YO'Q", text)
        self.assertNotIn("SECRET123", text)

    def test_youtube_reload_error_is_retried(self):
        reload = yt_dlp.utils.DownloadError("The page needs to be reloaded.")
        with mock.patch.object(yt_dlp.YoutubeDL, "extract_info", side_effect=[reload, {"id": "x"}]) as call:
            self.assertEqual(downloader.fetch_info("https://youtu.be/x"), {"id": "x"})
        self.assertEqual(call.call_count, 2)
        other = yt_dlp.utils.DownloadError("Video unavailable")
        with mock.patch.object(yt_dlp.YoutubeDL, "extract_info", side_effect=other) as call:
            with self.assertRaises(yt_dlp.utils.DownloadError):
                downloader.fetch_info("https://youtu.be/x")
        self.assertEqual(call.call_count, 1)

    def test_youtube_links_are_recognised(self):
        self.assertTrue(security.is_youtube("https://youtu.be/x"))
        self.assertTrue(security.is_youtube("https://m.youtube.com/watch?v=x"))
        self.assertFalse(security.is_youtube("https://www.tiktok.com/@a/video/1"))

    def test_user_tracking(self):
        with tempfile.TemporaryDirectory() as d:
            s = Storage(Path(d) / "t.db")
            self.assertTrue(s.touch(5, "Ali <b>", "ali"))
            self.assertFalse(s.touch(5, "Ali <b>", "ali"))
            s.log_download(5, "tiktok.com")
            self.assertEqual(s.recent_users()[0][-1], 1)
            s.db.close()
        self.assertNotIn("<b>", notify.who(5, "Ali <b>", None))

    def test_admins(self):
        s = Storage(":memory:")
        s.touch(7, "Vali", "Vali_1")
        s.set_blocked(7, True)
        self.assertEqual(s.find_user("vali_1"), 7)
        s.set_admin(7, True)
        self.assertEqual((s.is_admin(7), s.is_blocked(7), s.admins()), (True, False, [(7, "Vali", "Vali_1")]))
        with mock.patch.object(config, "ADMIN_ID", 1):
            self.assertEqual([access.is_staff(s, u) for u in (1, 7, 8)], [True, True, False])
        s.set_admin(7, False)
        self.assertFalse(s.is_admin(7))

    def test_shazam_answer(self):
        self.assertIsNone(music.parse({"matches": []}))
        data = {"track": {"title": "T", "subtitle": "A", "url": "https://x"}}
        self.assertEqual(music.parse(data), {"artist": "A", "title": "T", "song_link": "https://x"})

    def test_channels(self):
        s = Storage(":memory:")
        s.add_channel("@MyChan")
        s.add_channel("@mychan")
        self.assertEqual(s.channels(), ["@mychan"])
        self.assertTrue(s.remove_channel("@MYCHAN"))
        self.assertFalse(s.remove_channel("@mychan"))
        for text in ("@MyChan", "mychan", "https://t.me/mychan"):
            self.assertEqual(admin.channel_name(text), "@mychan")
        for text in ("", None, "https://t.me/+abcdef", "@a b"):
            self.assertIsNone(admin.channel_name(text))

    def test_proxy_is_only_for_youtube(self):
        with mock.patch.object(config, "YT_PROXY", "socks5h://127.0.0.1:1"):
            self.assertEqual(downloader.base_opts("https://youtu.be/x")["proxy"], "socks5h://127.0.0.1:1")
            self.assertNotIn("cookiefile", downloader.base_opts("https://youtu.be/x"))
            self.assertNotIn("proxy", downloader.base_opts("https://www.tiktok.com/@a/video/1"))

    def test_youtube_falls_back_to_direct(self):
        blocked = yt_dlp.utils.DownloadError("Sign in to confirm you're not a bot")
        with mock.patch.object(config, "YT_PROXY", "socks5h://127.0.0.1:1"), \
                mock.patch.object(config, "COOKIES_FILE", ""), \
                mock.patch.object(yt_dlp.YoutubeDL, "extract_info", side_effect=[blocked, {"id": "x"}]) as call:
            self.assertEqual(downloader.fetch_info("https://youtu.be/x"), {"id": "x"})
        self.assertEqual(call.call_count, 2)

    def test_url_cannot_be_read_as_option(self):
        self.assertEqual(gallery.command("--exec=x", Path("."))[-2:], ["--", "--exec=x"])


if __name__ == "__main__":
    unittest.main()
