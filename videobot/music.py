"""Qo'shiqni aniqlash (audd.io). AUDD_TOKEN bo'lmasa o'chirilgan."""
from pathlib import Path

import aiohttp

from . import config, media

API_URL = "https://api.audd.io/"


async def recognize(video: Path) -> dict | None:
    """{'artist', 'title', 'song_link'} yoki topilmasa None."""
    clip = video.with_suffix(".clip.mp3")
    await media.cut_audio(video, clip, seconds=20)
    form = aiohttp.FormData()
    form.add_field("api_token", config.AUDD_TOKEN)
    form.add_field("file", clip.read_bytes(), filename="clip.mp3")
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as session:
        async with session.post(API_URL, data=form) as response:
            response.raise_for_status()
            data = await response.json(content_type=None)
    if data.get("status") != "success":
        raise RuntimeError(f"AudD: {data.get('error')}")
    return data.get("result")
