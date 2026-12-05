"""Video yuklovchi Telegram bot: ishga tushirish nuqtasi."""
import asyncio
import logging
import shutil

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand

from videobot import config
from videobot.handlers import router
from videobot.storage import Storage

log = logging.getLogger("video_bot")


async def setup_bot(bot: Bot) -> str:
    me = await bot.get_me()
    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="Botni ishga tushirish"),
            BotCommand(command="help", description="Qanday ishlatiladi"),
            BotCommand(command="about", description="Bot haqida"),
        ])
        await bot.set_my_short_description(
            "Instagram, TikTok, YouTube, Facebook videolarini yuklab beraman 📥"
        )
        await bot.set_my_description(
            "📥 Video Yuklovchi\n\nInstagram, TikTok, YouTube, Facebook, X va boshqa "
            "saytlardan video va MP3 yuklab beraman.\n\nHavolani yuboring, tayyor!"
        )
    except TelegramAPIError:
        # Telegram bu so'rovlarni cheklashi mumkin; bot baribir ishlashi kerak
        log.warning("Bot tavsifi o'rnatilmadi", exc_info=True)
    return f"@{me.username}"


async def main():
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. .env faylini to'ldiring.")
    if not config.FFMPEG:
        log.warning("ffmpeg topilmadi! Video+audio birlashtirish va MP3 ishlamaydi.")

    # oldingi ishga tushirishdan qolgan chala fayllar
    shutil.rmtree(config.DOWNLOAD_DIR, ignore_errors=True)
    config.DOWNLOAD_DIR.mkdir()

    bot = Bot(
        token=config.BOT_TOKEN,
        session=AiohttpSession(timeout=600),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)
    username = await setup_bot(bot)
    log.info("Bot ishga tushdi: %s", username)
    await dp.start_polling(bot, storage=Storage(config.DB_PATH), bot_username=username)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    asyncio.run(main())
