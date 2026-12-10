"""Admin panel: statistika, bloklash, hammaga xabar."""
import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from . import config
from .storage import Storage
from .texts import clip

log = logging.getLogger(__name__)
router = Router()
# ADMIN_ID=0 bo'lsa hech kim admin emas
router.message.filter(F.from_user.id == config.ADMIN_ID)
router.callback_query.filter(F.from_user.id == config.ADMIN_ID)
_tasks: set[asyncio.Task] = set()


@router.message(Command("admin"))
async def cmd_admin(m: Message):
    await m.answer(
        "🛠 <b>Admin panel</b>\n"
        "/stats — statistika\n"
        "/broadcast — xabarga javob (reply) qilib yozing, hammaga yuboriladi\n"
        "/block ID · /unblock ID"
    )


@router.message(Command("stats"))
async def cmd_stats(m: Message, storage: Storage):
    s = storage.stats()
    sites = "\n".join(f"• {clip(site, 40)}: {n}" for site, n in s["sites"]) or "—"
    await m.answer(
        f"📊 <b>Statistika</b>\n👥 Foydalanuvchilar: {s['users']} (bloklangan: {s['blocked']})\n"
        f"📥 Yuklashlar: {s['downloads']} (24 soatda: {s['today']})\n"
        f"⚡ Keshda: {s['cached']}\n\n<b>Saytlar:</b>\n{sites}"
    )


@router.message(Command("block", "unblock"))
async def cmd_block(m: Message, command: CommandObject, storage: Storage):
    arg = (command.args or "").strip()
    if not arg.isdigit():
        await m.answer("Foydalanish: /block 123456789")
        return
    blocked = command.command == "block"
    storage.set_blocked(int(arg), blocked)
    await m.answer("⛔ Bloklandi" if blocked else "✅ Blokdan chiqarildi")


@router.message(Command("broadcast"))
async def cmd_broadcast(m: Message, storage: Storage):
    if not m.reply_to_message:
        await m.answer("Yubormoqchi bo'lgan xabarga reply qilib /broadcast yozing.")
        return
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Yuborish", callback_data=f"bc:{m.reply_to_message.message_id}")
    kb.button(text="✖️ Bekor", callback_data="bc:no")
    await m.answer(f"{len(storage.user_ids())} kishiga yuborilsinmi?", reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("bc:"))
async def on_broadcast(c: CallbackQuery, storage: Storage, bot: Bot):
    arg = c.data.split(":", 1)[1]
    await c.answer()
    if arg == "no":
        await c.message.edit_text("Bekor qilindi.")
        return
    if _tasks:
        await c.message.edit_text("Oldingi tarqatish hali tugamagan.")
        return
    await c.message.edit_text("📨 Yuborilmoqda...")
    if config.SERVERLESS:
        # javob qaytgach funksiya to'xtaydi, fon vazifasi yo'qoladi
        await broadcast(bot, c.message.chat.id, int(arg), storage.user_ids())
        return
    task = asyncio.create_task(broadcast(bot, c.message.chat.id, int(arg), storage.user_ids()))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def broadcast(bot: Bot, from_chat: int, message_id: int, users: list[int]):
    sent = failed = 0
    for user in users:
        for _ in range(3):
            try:
                await bot.copy_message(user, from_chat, message_id)
                sent += 1
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after)
            except TelegramAPIError as e:
                log.info("broadcast %s: %s", user, e)
                failed += 1
                break
        else:
            failed += 1
        await asyncio.sleep(0.05)  # Telegram limiti: ~30 xabar/soniya
    await bot.send_message(from_chat, f"📨 Tugadi: {sent} yuborildi, {failed} yetmadi.")
