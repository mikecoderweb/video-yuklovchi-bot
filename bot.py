"""Video yuklovchi Telegram bot: ishga tushirish nuqtasi."""
import asyncio
import logging
import shutil

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand, ErrorEvent

from videobot import admin, config
from videobot.access import AccessMiddleware
from videobot.handlers import router
from videobot.notify import notify_admin
from videobot.storage import Storage

log = logging.getLogger("video_bot")

COMMANDS = {
    "uz": ("Ishga tushirish", "Qanday ishlatiladi", "Tilni tanlash", "Bot haqida"),
    "ru": ("Запустить", "Как пользоваться", "Выбрать язык", "О боте"),
    "en": ("Start", "How to use", "Choose language", "About"),
}
DESCRIPTIONS = {
    "uz": "📥 Instagram, TikTok, YouTube va boshqa saytlardan video, rasm va MP3 yuklab beraman.",
    "ru": "📥 Скачиваю видео, фото и MP3 из Instagram, TikTok, YouTube и других сайтов.",
    "en": "📥 I download video, photos and MP3 from Instagram, TikTok, YouTube and more.",
}


def make_session() -> AiohttpSession:
    if not config.BOT_API_URL:
        return AiohttpSession(timeout=600)
    server = TelegramAPIServer.from_base(config.BOT_API_URL, is_local=config.BOT_API_LOCAL_FILES)
    return AiohttpSession(api=server, timeout=1800)


def make_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.message.middleware(AccessMiddleware())
    dp.callback_query.middleware(AccessMiddleware())
    dp.include_routers(admin.router, router)

    @dp.errors()
    async def on_error(event: ErrorEvent, bot: Bot):
        log.error("Kutilmagan xato", exc_info=event.exception)
        await notify_admin(bot, f"Kutilmagan xato: {type(event.exception).__name__}", repr(event.exception))

    return dp


async def setup_bot(bot: Bot) -> str:
    me = await bot.get_me()
    try:
        for code in (None, "ru", "en"):
            lang = code or "uz"
            await bot.set_my_commands(
                [BotCommand(command=c, description=d) for c, d in zip(("start", "help", "lang", "about"), COMMANDS[lang])],
                language_code=code,
            )
            await bot.set_my_short_description(DESCRIPTIONS[lang], language_code=code)
            await bot.set_my_description(DESCRIPTIONS[lang], language_code=code)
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
    config.DOWNLOAD_DIR.mkdir(parents=True)

    bot = Bot(
        token=config.BOT_TOKEN,
        session=make_session(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = make_dispatcher()
    username = await setup_bot(bot)
    log.info("Bot ishga tushdi: %s", username)
    await dp.start_polling(bot, storage=Storage(config.DB_PATH), bot_username=username)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    asyncio.run(main())
