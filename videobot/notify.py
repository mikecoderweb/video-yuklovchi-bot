"""Adminga xato haqida xabar (bir xil xato 10 daqiqada bir marta)."""
import logging
import re
import time

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from . import config
from .texts import clip

log = logging.getLogger(__name__)
INTERVAL = 600
_last: dict[str, float] = {}
feed_on = True  # /feed bilan o'chiriladi


def who(user_id: int, name: str | None, username: str | None) -> str:
    """Bosiladigan ism va (bo'lsa) @username."""
    link = f'<a href="tg://user?id={user_id}">{clip(name or str(user_id), 40)}</a>'
    return link + (f" @{clip(username, 40)}" if username else "")


async def feed(bot: Bot, text: str) -> None:
    """Adminga ovozsiz kuzatuv xabari."""
    if not config.ADMIN_ID or not feed_on:
        return
    try:
        await bot.send_message(config.ADMIN_ID, text, disable_notification=True)
    except TelegramAPIError:
        log.warning("Kuzatuv xabari yuborilmadi", exc_info=True)


async def notify_admin(bot: Bot, kind: str, details: str) -> None:
    if not config.ADMIN_ID:
        return
    now = time.monotonic()
    if kind in _last and now - _last[kind] < INTERVAL:
        return
    _last[kind] = now
    if config.BOT_TOKEN:
        details = details.replace(config.BOT_TOKEN, "<token>")
    # kim nima yuklayotgani adminga ko'rinmaydi: xato matnidagi havolalar o'chiriladi
    details = re.sub(r"https?://[^\s'\"<>)]+", "<havola>", details)
    try:
        await bot.send_message(config.ADMIN_ID, f"🚨 <b>{clip(kind, 100)}</b>\n<code>{clip(details, 700)}</code>")
    except TelegramAPIError:
        log.warning("Adminga xabar yuborilmadi", exc_info=True)
