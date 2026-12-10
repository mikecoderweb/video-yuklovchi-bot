"""Vercel: Telegram webhook qabul qiluvchi ASGI funksiya."""
import asyncio
import hmac
import json
import logging
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiogram.types import Update  # noqa: E402

from bot import make_bot, make_dispatcher  # noqa: E402
from videobot import config  # noqa: E402
from videobot.storage import open_storage  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
log = logging.getLogger("vercel")

TIME_LIMIT = 280  # Vercel funksiyani 300 soniyada o'chiradi

config.DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
dp = make_dispatcher()
storage = open_storage(config.DB_PATH, config.DATABASE_URL)
# javob kechiksa Telegram shu update'ni qayta yuboradi
seen: deque[int] = deque(maxlen=500)
bot_username = ""


async def process(payload: dict) -> None:
    global bot_username
    bot = make_bot()
    try:
        update = Update.model_validate(payload, context={"bot": bot})
        if update.update_id in seen:
            return
        seen.append(update.update_id)
        if not bot_username:
            bot_username = f"@{(await bot.get_me()).username}"
        await asyncio.wait_for(
            dp.feed_update(bot, update, storage=storage, bot_username=bot_username), TIME_LIMIT
        )
    finally:
        await bot.session.close()


async def reply(send, status: int, text: str) -> None:
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"text/plain; charset=utf-8")]})
    await send({"type": "http.response.body", "body": text.encode()})


async def app(scope, receive, send):
    if scope["type"] != "http":
        return
    if scope["method"] != "POST":
        await reply(send, 200, "ok")
        return
    headers = dict(scope["headers"])
    secret = headers.get(b"x-telegram-bot-api-secret-token", b"")
    if not config.BOT_TOKEN or not hmac.compare_digest(secret, config.WEBHOOK_SECRET.encode()):
        await reply(send, 401, "unauthorized")
        return
    body, more = b"", True
    while more:
        message = await receive()
        body += message.get("body", b"")
        more = message.get("more_body", False)
    try:
        await process(json.loads(body))
    except Exception:
        # 200 qaytariladi: aks holda Telegram xato update'ni qayta-qayta yuboradi
        log.exception("Update bajarilmadi")
    await reply(send, 200, "ok")
