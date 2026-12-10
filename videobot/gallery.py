"""Rasm postlari va karusellar (gallery-dl)."""
import asyncio
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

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
        return "/p/" in path
    if host.endswith("tiktok.com"):
        return "/photo/" in path
    return host.endswith(("pinterest.com", "pin.it")) or (host.endswith("reddit.com") and "/gallery/" in path)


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
        raise RuntimeError(err.decode(errors="ignore")[-500:] or "gallery-dl: fayl topilmadi")
    return files[:MAX_ITEMS]
