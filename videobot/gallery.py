"""Rasm postlari va karusellar (gallery-dl)."""
import asyncio
import html
import os
import re
import ssl
import sys
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp
import certifi

from . import config
from .security import known_platform

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXT = {".mp4", ".mov"}
MAX_ITEMS = 10  # Telegram albomi chegarasi


def is_gallery_url(url: str) -> bool:
    """Ichida rasm yoki bir nechta fayl bo'lishi mumkin bo'lgan postlar."""
    if not known_platform(url):
        return False
    parts = urlsplit(url)
    host, path = (parts.hostname or "").lower(), parts.path
    if host.endswith("instagram.com"):
        return "/p/" in path or is_story_url(url)
    if host.endswith("tiktok.com"):
        return "/photo/" in path
    return host.endswith(("pinterest.com", "pin.it")) or (host.endswith("reddit.com") and "/gallery/" in path)


def is_story_url(url: str) -> bool:
    """Instagram story va highlight: faqat login (cookies.txt) bilan ochiladi."""
    parts = urlsplit(url)
    if not known_platform(url) or not (parts.hostname or "").lower().endswith("instagram.com"):
        return False
    return parts.path.startswith(("/stories/", "/s/"))


def embed_url(url: str) -> str | None:
    parts = urlsplit(url)
    if not known_platform(url) or not (parts.hostname or "").lower().endswith("instagram.com"):
        return None
    found = re.search(r"/p/([\w-]+)", parts.path)
    return f"https://www.instagram.com/p/{found[1]}/embed/captioned/" if found else None


def parse_embed(page: str) -> str | None:
    """Yakka rasmli postning eng katta rasmi. Karusel va video uchun None."""
    if 'data-media-type="GraphImage"' not in page:
        return None
    tag = re.search(r'<img class="EmbeddedMediaImage"[^>]*>', page)
    if not tag:
        return None
    srcset = re.search(r'srcset="([^"]+)"', tag[0])
    sizes = re.findall(r"(https://[^\s,]+) (\d+)w", html.unescape(srcset[1])) if srcset else []
    if sizes:
        image = max(sizes, key=lambda s: int(s[1]))[0]
    else:
        src = re.search(r' src="([^"]+)"', tag[0])
        if not src:
            return None
        image = html.unescape(src[1])
    host = urlsplit(image).hostname or ""
    return image if host.endswith((".cdninstagram.com", ".fbcdn.net")) else None


async def embed_photo(url: str, workdir: Path) -> Path | None:
    """Login'siz zaxira yo'l: ochiq postning "embed" sahifasidan rasm."""
    page_url = embed_url(url)
    if not page_url:
        return None
    try:
        connector = aiohttp.TCPConnector(ssl=ssl.create_default_context(cafile=certifi.where()))
        async with aiohttp.ClientSession(
            connector=connector, headers={"User-Agent": "Mozilla/5.0"}, timeout=aiohttp.ClientTimeout(total=30)
        ) as session:
            async with session.get(page_url) as r:
                r.raise_for_status()
                image = parse_embed(await r.text())
            if not image:
                return None
            async with session.get(image) as r:
                r.raise_for_status()
                data = await r.read()
    except (aiohttp.ClientError, TimeoutError):
        return None
    if not data or len(data) > config.MAX_BYTES:
        return None
    path = workdir / "photo.jpg"
    path.write_bytes(data)
    return path


def command(url: str, workdir: Path) -> list[str]:
    cmd = [
        sys.executable, "-m", "gallery_dl", "--config-ignore",
        "-D", str(workdir), "--range", f"1-{MAX_ITEMS}",
        "--filesize-max", str(config.MAX_BYTES),
    ]
    if config.COOKIES_FILE and Path(config.COOKIES_FILE).is_file():
        cmd += ["--cookies", config.COOKIES_FILE]
    return [*cmd, "--", url]


async def download_gallery(url: str, workdir: Path) -> list[Path]:
    """Yuklangan fayllar; hech narsa chiqmasa RuntimeError."""
    proc = await asyncio.create_subprocess_exec(
        *command(url, workdir), stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        # Vercel paketlarni sys.path orqali ulaydi: bola jarayon ham ko'rsin
        env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, sys.path))},
    )
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout=180)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    files = sorted(
        p for p in workdir.rglob("*")
        if p.is_file() and p.suffix.lower() in PHOTO_EXT | VIDEO_EXT and p.stat().st_size <= config.MAX_BYTES
    )
    if not files:
        photo = await embed_photo(url, workdir)
        if photo:
            return [photo]
        raise RuntimeError(err.decode(errors="ignore")[-500:] or "gallery-dl: fayl topilmadi")
    return files[:MAX_ITEMS]
