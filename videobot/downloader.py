"""yt-dlp bilan ishlash. Funksiyalar bloklovchi: asyncio.to_thread orqali chaqiriladi."""
import logging
import re
import threading
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import urlsplit

import yt_dlp

from . import config
from .security import is_youtube, known_platform

log = logging.getLogger(__name__)
MEDIA_EXT = {".mp4", ".mkv", ".webm", ".mov", ".mp3", ".m4a"}


_youtube_lock = threading.Lock()


def memory_guard(url: str):
    """YouTube har safar ~250 MB oladi: kichik serverda bittadan ishlaydi."""
    host = (urlsplit(url).hostname or "").lower()
    if config.MAX_CONCURRENT == 1 and host.endswith(("youtube.com", "youtu.be")):
        return _youtube_lock
    return nullcontext()


class TooBigError(Exception):
    pass


class CancelledByUser(Exception):
    pass


def base_opts(url: str) -> dict:
    opts = {
        "noplaylist": True,
        "playlist_items": "1",
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "socket_timeout": 30,
        "retries": 3,
        # "generic" ekstraktor istalgan manzilni ochadi, shuning uchun
        # uni faqat tanish platformalarga ruxsat beramiz.
        "allowed_extractors": ["default"] if known_platform(url) else ["default", "-generic"],
    }
    if config.FFMPEG:
        opts["ffmpeg_location"] = config.FFMPEG
    opts["js_runtimes"] = {"node": {}}  # YouTube uchun
    if config.YT_PROXY and is_youtube(url):
        # proxy orqali cookie'siz: akkaunt boshqa mamlakatdan kirgandek ko'rinmasin
        opts["proxy"] = config.YT_PROXY
    elif config.COOKIES_FILE and Path(config.COOKIES_FILE).is_file():
        opts["cookiefile"] = config.COOKIES_FILE
    return opts


def first_entry(info: dict | None) -> dict:
    if info and "entries" in info:
        info = next((e for e in info["entries"] if e), None)
    if not info:
        raise yt_dlp.utils.DownloadError("Video topilmadi")
    return info


# None = yt-dlp o'zi tanlaydi; qolganlari YouTube "page needs to be reloaded" deganda
YOUTUBE_CLIENTS = (None, ["tv_downgraded", "web_safari"], ["mweb", "web_embedded"], None)


def extract(url: str, opts: dict, download: bool) -> dict:
    """Facebook cookie bilan ochilmasa, cookie'siz ham sinaladi (ochiq videolar)."""
    host = (urlsplit(url).hostname or "").lower()
    if "proxy" in opts and is_youtube(url):
        return _extract_youtube(url, opts, download)
    try:
        return _extract(url, opts, download)
    except yt_dlp.utils.DownloadError:
        if "cookiefile" not in opts or not host.endswith(("facebook.com", "fb.watch")):
            raise
    return _extract(url, {k: v for k, v in opts.items() if k != "cookiefile"}, download)


def youtube_routes(opts: dict) -> list[tuple[str, dict]]:
    """YouTube goh proxy'ni, goh server IP'sini bloklaydi: navbat bilan sinaladi."""
    direct = {k: v for k, v in opts.items() if k != "proxy"}
    routes = [("proxy", opts), ("to'g'ridan-to'g'ri", direct)]
    if config.COOKIES_FILE and Path(config.COOKIES_FILE).is_file():
        cookies = {"cookiefile": config.COOKIES_FILE}
        routes += [("proxy+cookie", opts | cookies), ("cookie", direct | cookies)]
    return routes


def _extract_youtube(url: str, opts: dict, download: bool) -> dict:
    routes = youtube_routes(opts)
    for i, (name, attempt) in enumerate(routes):
        try:
            info = _extract(url, attempt, download)
            log.info("YouTube ochildi: %s", name)
            return info
        except yt_dlp.utils.DownloadError as e:
            log.info("YouTube %s orqali ochilmadi", name)
            if i == len(routes) - 1:
                raise


def _extract(url: str, opts: dict, download: bool) -> dict:
    for i, clients in enumerate(YOUTUBE_CLIENTS):
        attempt = dict(opts)
        if clients:
            attempt["extractor_args"] = {"youtube": {"player_client": clients}}
        try:
            with memory_guard(url), yt_dlp.YoutubeDL(attempt) as ydl:
                return first_entry(ydl.extract_info(url, download=download))
        except yt_dlp.utils.DownloadError as e:
            if "needs to be reloaded" not in str(e) or i == len(YOUTUBE_CLIENTS) - 1:
                raise


def fetch_info(url: str) -> dict:
    return extract(url, base_opts(url), download=False)


def search_music(query: str, limit: int = 6) -> list[dict]:
    """YouTube'dan nom bo'yicha: [{'id', 'title', 'duration'}]. Uzun va jonli videolar tashlanadi."""
    opts = base_opts("https://www.youtube.com/")
    del opts["noplaylist"], opts["playlist_items"]
    opts["extract_flat"] = True
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{limit * 2}:{query}", download=False)
    found = [
        {"id": e["id"], "title": e.get("title") or "?", "duration": e["duration"]}
        for e in info.get("entries") or []
        if e and e.get("id") and e.get("duration") and e["duration"] <= config.MAX_DURATION_MIN * 60
    ]
    return found[:limit]


def resolution(f: dict) -> int:
    """Sifat = qisqa tomon. Vertikal 1080x1920 video ham 1080p."""
    sides = [s for s in (f.get("width"), f.get("height")) if s]
    return min(sides) if sides else 0


def available_qualities(info: dict) -> list[int]:
    found = [resolution(f) for f in info.get("formats") or [] if f.get("vcodec") != "none"]
    top = max(found, default=0)
    if not top:
        return [720]
    return [q for q in config.QUALITIES if q <= top * 1.05] or [config.QUALITIES[-1]]


def _fsize(f: dict, duration) -> int | None:
    size = f.get("filesize") or f.get("filesize_approx")
    if size:
        return int(size)
    rate = f.get("tbr") or f.get("abr")
    if rate and duration:
        return int(rate * 1000 / 8 * duration)
    return None


def estimate_size(info: dict, quality: int) -> int | None:
    formats = info.get("formats") or []
    duration = info.get("duration")
    videos = [f for f in formats if f.get("vcodec") != "none" and 0 < resolution(f) <= quality * 1.05]
    if not videos:
        return None
    top = max(map(resolution, videos))
    best = [f for f in videos if resolution(f) == top]
    h264 = [f for f in best if str(f.get("vcodec", "")).startswith("avc")] or best
    video = max(h264, key=lambda f: f.get("tbr") or 0)
    size = _fsize(video, duration)
    if size is None or video.get("acodec") not in (None, "none"):
        return size
    audios = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") != "none"]
    if audios:
        size += _fsize(max(audios, key=lambda f: f.get("abr") or 0), duration) or 0
    return size


def download_media(
    url: str, quality: int | None, workdir: Path, on_progress, cancel: threading.Event
) -> dict:
    """quality=None bo'lsa MP3 yuklanadi."""
    too_big = False
    done = 0
    streams = 1 if quality is None else 2

    def hook(d):
        nonlocal done, too_big
        if cancel.is_set():
            raise CancelledByUser
        if d["status"] == "finished":
            done += 1
        elif d["status"] == "downloading":
            current = d.get("downloaded_bytes") or 0
            # HLS oqimlarida max_filesize ishlamaydi, o'zimiz to'xtatamiz.
            # MP3 uchun manba audio chegaradan biroz katta bo'lishi mumkin.
            if current > config.MAX_BYTES * (3 if quality is None else 1):
                too_big = True
                raise TooBigError
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                on_progress(min(99, (done + current / total) / streams * 100))

    opts = base_opts(url)
    opts["outtmpl"] = str(workdir / "%(id).80s.%(ext)s")
    opts["progress_hooks"] = [hook]
    if quality is None:
        opts["format"] = "ba/b"
        opts["max_filesize"] = config.MAX_BYTES * 3
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}
        ]
    else:
        opts["format"] = "bv*+ba/b"
        # res: so'ralgan sifatgacha eng yaxshisi (qisqa tomon bo'yicha)
        opts["format_sort"] = [f"res:{quality}", "vcodec:h264", "acodec:m4a"]
        opts["max_filesize"] = config.MAX_BYTES
        opts["merge_output_format"] = "mp4"
        opts["postprocessor_args"] = {"merger": ["-movflags", "+faststart"]}

    try:
        info = extract(url, opts, download=True)
    except Exception:
        if cancel.is_set():
            raise CancelledByUser from None
        if too_big:
            raise TooBigError from None
        raise

    files = [
        p for p in workdir.iterdir()
        if p.suffix.lower() in MEDIA_EXT and not re.search(r"\.f[\w-]+\.\w+$", p.name)
    ]
    # fayl yo'q: max_filesize yuklashni o'tkazib yuborgan
    if not files:
        raise TooBigError
    path = max(files, key=lambda p: p.stat().st_size)
    if path.stat().st_size > config.MAX_BYTES:
        raise TooBigError

    return {
        "path": path,
        "title": info.get("title") or "Video",
        "duration": info.get("duration"),
        "uploader": info.get("uploader"),
        "width": info.get("width"),
        "height": info.get("height"),
    }
