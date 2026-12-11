"""Qo'shiqni aniqlash (Shazam, tekin, token kerak emas).

shazamio norasmiy kutubxona: Shazam o'zgarsa ishlamay qolishi mumkin.
"""
import asyncio
from pathlib import Path

from shazamio import Shazam

from . import media


def parse(data: dict) -> dict | None:
    track = data.get("track")
    if not track:
        return None
    return {"artist": track.get("subtitle"), "title": track.get("title"), "song_link": track.get("url")}


async def recognize(video: Path) -> dict | None:
    """{'artist', 'title', 'song_link'} yoki topilmasa None."""
    clip = video.with_suffix(".clip.mp3")
    await media.cut_audio(video, clip, seconds=20)
    async with Shazam() as shazam:  # ulanish yopiladi
        return parse(await asyncio.wait_for(shazam.recognize(str(clip)), timeout=60))
