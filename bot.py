"""Video yuklovchi Telegram bot: ishga tushirish nuqtasi."""
import asyncio
import logging
import shutil

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.types import BotCommand, ErrorEvent
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from videobot import admin, config, warp
from videobot.access import AccessMiddleware
from videobot.handlers import router
from videobot.notify import notify_admin
from videobot.storage import open_storage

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


def make_bot() -> Bot:
    return Bot(
        token=config.BOT_TOKEN,
        session=make_session(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


async def set_webhook(bot: Bot, dp: Dispatcher, base_url: str) -> None:
    for attempt in range(5):
        try:
            await bot.set_webhook(
                base_url + config.WEBHOOK_PATH,
                secret_token=config.WEBHOOK_SECRET,
                allowed_updates=dp.resolve_used_update_types(),
            )
            return
        except TelegramRetryAfter as e:
            # tez-tez qayta ishga tushganda Telegram biroz kutishni so'raydi
            if attempt == 4:
                raise
            await asyncio.sleep(e.retry_after + 1)


def make_web_app(bot: Bot, dp: Dispatcher, **data) -> web.Application:
    app = web.Application()

    async def health(_):
        return web.Response(text="ok")

    app.router.add_get("/", health)
    SimpleRequestHandler(dp, bot, secret_token=config.WEBHOOK_SECRET, **data).register(app, path=config.WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)
    return app


async def serve_webhook(bot: Bot, dp: Dispatcher, **data) -> None:
    runner = web.AppRunner(make_web_app(bot, dp, **data))
    await runner.setup()
    try:
        await web.TCPSite(runner, "0.0.0.0", config.PORT).start()
        await set_webhook(bot, dp, config.WEBHOOK_URL)
        log.info("Webhook: %s (port %s)", config.WEBHOOK_URL, config.PORT)
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()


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

    bot = make_bot()
    dp = make_dispatcher()
    username = await setup_bot(bot)
    log.info("Bot ishga tushdi: %s", username)
    log.info(config.cookie_summary(config.COOKIES_FILE))
    data = {"storage": open_storage(config.DB_PATH, config.DATABASE_URL), "bot_username": username}
    # fonda: server portni kutdirmasdan ochsin
    warp_task = asyncio.create_task(warp.start())
    if config.WEBHOOK_URL:
        await serve_webhook(bot, dp, **data)
    else:
        await dp.start_polling(bot, **data)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    asyncio.run(main())
