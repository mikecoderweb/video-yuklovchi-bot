"""Cloudflare WARP (tekin proxy): YouTube server IP manzilini bloklaydi.

wgcf tekin akkaunt ochadi, wireproxy uni mahalliy SOCKS5 proxy qiladi. Ikkalasi
Docker obrazida bor; bo'lmasa (masalan, Mac'da) YouTube to'g'ridan-to'g'ri ochiladi.
"""
import asyncio
import logging
import shutil
import subprocess

import yt_dlp

from . import config

log = logging.getLogger(__name__)
ADDRESS = "127.0.0.1:25344"
PROXY = f"socks5h://{ADDRESS}"
_process: subprocess.Popen | None = None


def _setup() -> None:
    global _process
    folder = config.DATA_DIR / "warp"
    folder.mkdir(parents=True, exist_ok=True)
    profile = folder / "wgcf-profile.conf"
    if not profile.is_file():
        # chiqishi yozilmaydi: ichida maxfiy kalitlar bo'lishi mumkin
        for args in (["register", "--accept-tos"], ["generate"]):
            subprocess.run(["wgcf", *args], cwd=folder, check=True, capture_output=True, timeout=60)
    settings = folder / "wireproxy.conf"
    settings.write_text(f"{profile.read_text()}\n[Socks5]\nBindAddress = {ADDRESS}\n")
    _process = subprocess.Popen(
        ["wireproxy", "-s", "-c", str(settings)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def _works() -> bool:
    try:
        with yt_dlp.YoutubeDL({"proxy": PROXY, "quiet": True, "socket_timeout": 10}) as ydl:
            return b"warp=on" in ydl.urlopen("https://www.cloudflare.com/cdn-cgi/trace").read()
    except Exception:
        return False


async def start() -> None:
    if config.YT_PROXY:
        log.info("YouTube: YT_PROXY sozlamasidagi proxy ishlatiladi")
        return
    if not shutil.which("wgcf") or not shutil.which("wireproxy"):
        return
    try:
        await asyncio.to_thread(_setup)
        for _ in range(6):
            await asyncio.sleep(3)
            if await asyncio.to_thread(_works):
                config.YT_PROXY = PROXY
                log.info("YouTube: WARP ulandi")
                return
        log.warning("YouTube: WARP ulanmadi, to'g'ridan-to'g'ri ishlatiladi")
    except Exception as e:
        log.warning("YouTube: WARP ishga tushmadi (%s)", type(e).__name__)
