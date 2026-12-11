"""Admin panel: statistika, bloklash, majburiy kanallar, reklama."""
import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from . import config, notify
from .access import is_staff, required_channels
from .storage import Storage
from .texts import clip

log = logging.getLogger(__name__)
router = Router()


async def staff_only(event: Message | CallbackQuery, storage: Storage) -> bool:
    return is_staff(storage, event.from_user.id)


def is_super(event: Message) -> bool:
    return event.from_user.id == config.ADMIN_ID


# ADMIN_ID=0 bo'lsa hech kim admin emas
router.message.filter(staff_only)
router.callback_query.filter(staff_only)
_tasks: set[asyncio.Task] = set()
waiting_ad: set[int] = set()  # /reklama bosib, reklama xabarini yuborishi kutilayotganlar
CHANNEL_RE = re.compile(r"(?:@|(?:https?://)?t\.me/)?([A-Za-z]\w{3,31})/?")


@router.message(Command("admin"))
async def cmd_admin(m: Message):
    text = (
        "🛠 <b>Admin panel</b>\n"
        "/stats — statistika\n"
        "/users — oxirgi foydalanuvchilar\n"
        "/block ID · /unblock ID\n\n"
        "📣 <b>Reklama</b>\n"
        "/reklama — hammaga reklama yuborish\n\n"
        "📢 <b>Majburiy obuna</b>\n"
        "/addchannel @kanal — kanal qo'shish\n"
        "/delchannel @kanal — kanalni olib tashlash\n"
        "/channels — kanallar ro'yxati"
    )
    if is_super(m):
        text += (
            "\n\n👑 <b>Superadmin</b>\n"
            "/addadmin ID yoki @username — admin tayinlash\n"
            "/deladmin ID yoki @username — adminlikdan olish\n"
            "/admins — adminlar ro'yxati\n"
            "/feed — yangi foydalanuvchi xabarlarini yoqish/o'chirish"
        )
    await m.answer(text)


@router.message(Command("addadmin", "deladmin"), is_super)
async def cmd_set_admin(m: Message, command: CommandObject, storage: Storage, bot: Bot):
    arg = (command.args or "").strip()
    if arg.isdigit():
        user_id = int(arg)
    elif arg.startswith("@"):
        user_id = storage.find_user(arg[1:])
        if not user_id:
            await m.answer("Bu odam botda topilmadi. Avval u botga /start bossin.")
            return
    else:
        await m.answer(f"Foydalanish: /{command.command} 123456789 yoki /{command.command} @username")
        return
    if user_id == config.ADMIN_ID:
        await m.answer("👑 Siz superadminsiz, buni o'zgartirib bo'lmaydi.")
        return
    add = command.command == "addadmin"
    storage.set_admin(user_id, add)
    await m.answer(f"✅ <code>{user_id}</code> " + ("admin qilindi" if add else "adminlikdan olindi"))
    try:
        await bot.send_message(
            user_id, "🛠 Siz admin qilib tayinlandingiz: /admin" if add else "Siz endi admin emassiz."
        )
    except TelegramAPIError:
        await m.answer("ℹ️ Unga xabar bormadi: u hali botga /start bosmagan.")


@router.message(Command("admins"), is_super)
async def cmd_admins(m: Message, storage: Storage):
    lines = [f"{notify.who(uid, name, username)} · <code>{uid}</code>" for uid, name, username in storage.admins()]
    await m.answer("🛠 <b>Adminlar</b>\n\n" + ("\n".join(lines) or "Hali yo'q. Tayinlash: /addadmin ID"))


@router.message(Command("stats"))
async def cmd_stats(m: Message, storage: Storage):
    s = storage.stats()
    sites = "\n".join(f"• {clip(site, 40)}: {n}" for site, n in s["sites"]) or "—"
    await m.answer(
        f"📊 <b>Statistika</b>\n👥 Foydalanuvchilar: {s['users']} (bloklangan: {s['blocked']})\n"
        f"📥 Yuklashlar: {s['downloads']} (24 soatda: {s['today']})\n"
        f"⚡ Keshda: {s['cached']}\n\n<b>Saytlar:</b>\n{sites}"
    )


TASHKENT = timezone(timedelta(hours=5))


def when(at: float | None) -> str:
    return datetime.fromtimestamp(at, TASHKENT).strftime("%d.%m %H:%M") if at else "—"


@router.message(Command("users"))
async def cmd_users(m: Message, storage: Storage):
    lines = [
        f"{'⛔ ' if blocked else ''}{notify.who(uid, name, username)}\n"
        f"   <code>{uid}</code> · 📥 {count} · {when(seen)}"
        for uid, name, username, seen, blocked, count in storage.recent_users()
    ]
    total = storage.stats()["users"]
    await m.answer(f"👥 <b>Foydalanuvchilar: {total}</b>\n\n" + ("\n".join(lines) or "—"))


@router.message(Command("feed"), is_super)
async def cmd_feed(m: Message):
    notify.feed_on = not notify.feed_on
    await m.answer("🔔 Jonli xabarlar yoqildi" if notify.feed_on else "🔕 Jonli xabarlar o'chirildi")


@router.message(Command("block", "unblock"))
async def cmd_block(m: Message, command: CommandObject, storage: Storage):
    arg = (command.args or "").strip()
    if not arg.isdigit():
        await m.answer("Foydalanish: /block 123456789")
        return
    blocked = command.command == "block"
    if blocked and is_staff(storage, int(arg)):
        await m.answer("Adminni bloklab bo'lmaydi.")
        return
    storage.set_blocked(int(arg), blocked)
    await m.answer("⛔ Bloklandi" if blocked else "✅ Blokdan chiqarildi")


def channel_name(arg: str | None) -> str | None:
    """@kanal, kanal yoki t.me/kanal -> @kanal. Yopiq (taklif) havolalari mos kelmaydi."""
    found = CHANNEL_RE.fullmatch((arg or "").strip())
    return f"@{found[1].lower()}" if found else None


@router.message(Command("addchannel"))
async def cmd_add_channel(m: Message, command: CommandObject, storage: Storage, bot: Bot):
    channel = channel_name(command.args)
    if not channel:
        await m.answer("Foydalanish: /addchannel @kanal")
        return
    try:
        member = await bot.get_chat_member(channel, bot.id)
        is_bot_admin = member.status == ChatMemberStatus.ADMINISTRATOR
    except TelegramAPIError:
        is_bot_admin = False
    if not is_bot_admin:
        await m.answer(f"❌ Avval botni {channel} kanaliga <b>admin</b> qilib qo'shing, keyin qayta urinib ko'ring.")
        return
    storage.add_channel(channel)
    await m.answer(f"✅ {channel} qo'shildi. Endi foydalanuvchilar unga obuna bo'lmasa, botdan foydalana olmaydi.")


@router.message(Command("delchannel"))
async def cmd_del_channel(m: Message, command: CommandObject, storage: Storage):
    channel = channel_name(command.args)
    if not channel:
        await m.answer("Foydalanish: /delchannel @kanal")
    elif storage.remove_channel(channel):
        await m.answer(f"✅ {channel} olib tashlandi.")
    else:
        await m.answer("Bu kanal ro'yxatda yo'q: /channels")


@router.message(Command("channels"))
async def cmd_channels(m: Message, storage: Storage):
    channels = required_channels(storage)
    await m.answer(
        "📢 <b>Majburiy kanallar</b>\n\n" + "\n".join(channels) if channels
        else "Majburiy obuna o'chiq. Yoqish: /addchannel @kanal"
    )


async def confirm_ad(m: Message, ad: Message, storage: Storage):
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Yuborish", callback_data=f"bc:{ad.message_id}")
    kb.button(text="✖️ Bekor", callback_data="bc:no")
    await m.answer(f"{len(storage.user_ids())} kishiga yuborilsinmi?", reply_markup=kb.as_markup())


@router.message(Command("reklama", "broadcast"))
async def cmd_broadcast(m: Message, storage: Storage):
    if m.reply_to_message:
        await confirm_ad(m, m.reply_to_message, storage)
        return
    waiting_ad.add(m.from_user.id)
    await m.answer("📣 Reklama xabarini yuboring (matn, rasm yoki video).\nBekor qilish: /cancel")


@router.message(Command("cancel"))
async def cmd_cancel(m: Message):
    waiting_ad.discard(m.from_user.id)
    await m.answer("Bekor qilindi.")


# buyruq bo'lmagan keyingi xabar reklama deb olinadi (havolali bo'lsa ham yuklanmaydi)
@router.message(lambda m: m.from_user.id in waiting_ad and not (m.text or "").startswith("/"))
async def on_ad(m: Message, storage: Storage):
    waiting_ad.discard(m.from_user.id)
    await confirm_ad(m, m, storage)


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
