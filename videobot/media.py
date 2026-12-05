"""ffmpeg: video muqovasi va haqiqiy o'lchamlari."""
import asyncio
import re
from pathlib import Path

from . import config


async def _ffmpeg(*args: str) -> str:
    proc = await asyncio.create_subprocess_exec(
        config.FFMPEG, "-hide_banner", *args,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout=60)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return ""
    return err.decode(errors="ignore")


def parse_probe(text: str) -> tuple[int | None, int | None, int | None]:
    width = height = duration = None
    m = re.search(r"Video:.*?,\s*(\d{2,5})x(\d{2,5})", text)
    if m:
        width, height = int(m[1]), int(m[2])
        rot = re.search(r"rotation of (-?\d+)|rotate\s*:\s*(\d+)", text)
        if rot and abs(int(rot[1] or rot[2])) % 180 == 90:
            width, height = height, width
    d = re.search(r"Duration:\s*(\d+):(\d+):(\d+)", text)
    if d:
        duration = int(d[1]) * 3600 + int(d[2]) * 60 + int(d[3])
    return width, height, duration


async def probe_video(path: Path):
    if not config.FFMPEG:
        return None, None, None
    return parse_probe(await _ffmpeg("-i", str(path)))


async def make_thumb(video: Path) -> Path | None:
    if not config.FFMPEG:
        return None
    out = video.with_suffix(".thumb.jpg")
    for second in ("1", "0"):
        await _ffmpeg(
            "-y", "-ss", second, "-i", str(video), "-frames:v", "1",
            "-vf", "scale=320:320:force_original_aspect_ratio=decrease", "-q:v", "5", str(out),
        )
        if out.exists() and out.stat().st_size:
            return out
    return None


async def cut_audio(video: Path, out: Path, seconds: int) -> None:
    if not config.FFMPEG:
        raise RuntimeError("ffmpeg topilmadi")
    await _ffmpeg("-y", "-i", str(video), "-t", str(seconds), "-vn", "-ac", "1", "-b:a", "128k", str(out))
    if not out.exists() or not out.stat().st_size:
        raise RuntimeError("Videoda ovoz yo'q")
