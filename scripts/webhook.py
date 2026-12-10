"""Webhookni ulash yoki o'chirish.

    python scripts/webhook.py https://loyiha.vercel.app   # Vercel'ga ulash
    python scripts/webhook.py off                         # o'chirish (Mac'da polling uchun)
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot import make_bot, make_dispatcher, set_webhook, setup_bot  # noqa: E402


async def main(arg: str):
    bot = make_bot()
    try:
        if arg == "off":
            await bot.delete_webhook()
            print("Webhook o'chirildi")
            return
        username = await setup_bot(bot)
        await set_webhook(bot, make_dispatcher(), arg.rstrip("/"))
        info = await bot.get_webhook_info()
        print(f"{username} -> {info.url}")
    finally:
        await bot.session.close()


if __name__ == "__main__":
    if len(sys.argv) != 2 or not (sys.argv[1] == "off" or sys.argv[1].startswith("https://")):
        raise SystemExit(__doc__)
    asyncio.run(main(sys.argv[1]))
