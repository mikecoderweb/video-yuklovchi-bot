"""Har bir so'rovdan oldin: bloklash, til va majburiy obuna."""
import logging
from typing import Any

from aiogram import BaseMiddleware, Bot
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from . import config
from .notify import feed, notify_admin, who
from .texts import guess_lang, t

log = logging.getLogger(__name__)


def required_channels(storage) -> list[str]:
    """Bot ichida qo'shilgan kanallar va (bo'lsa) REQUIRED_CHANNEL sozlamasi."""
    channels = storage.channels()
    env = config.REQUIRED_CHANNEL.lower()
    return channels + [env] if env and env not in channels else channels


async def missing_channels(bot: Bot, storage, user_id: int) -> list[str]:
    """Foydalanuvchi hali obuna bo'lmagan kanallar."""
    if is_staff(storage, user_id):
        return []
    missing = []
    for channel in required_channels(storage):
        try:
            member = await bot.get_chat_member(channel, user_id)
        except TelegramAPIError as e:
            # noto'g'ri sozlama butun botni to'xtatib qo'ymasin
            log.error("Obunani tekshirib bo'lmadi: %s", e)
            await notify_admin(bot, "Obuna tekshiruvi ishlamayapti", f"Bot {channel} kanalida adminmi? {e}")
            continue
        if member.status == ChatMemberStatus.RESTRICTED:
            joined = member.is_member
        else:
            joined = member.status not in (ChatMemberStatus.LEFT, ChatMemberStatus.KICKED)
        if not joined:
            missing.append(channel)
    return missing


def subscribe_keyboard(lang: str, channels: list[str]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for channel in channels:
        kb.button(text=f"📢 {channel}", url=f"https://t.me/{channel.lstrip('@')}")
    kb.button(text=t(lang, "check_sub"), callback_data="checksub")
    kb.adjust(1)
    return kb.as_markup()


def is_staff(storage, user_id: int) -> bool:
    """Superadmin yoki u tayinlagan admin."""
    return bool(config.ADMIN_ID) and (user_id == config.ADMIN_ID or storage.is_admin(user_id))


def needs_subscription(event: Message | CallbackQuery) -> bool:
    if isinstance(event, CallbackQuery):
        return (event.data or "").startswith(("dl:", "song", "pick:"))
    text = event.text or event.caption or ""
    # havola yoki shaxsiy chatdagi qidiruv so'zi
    return "http" in text or (event.chat.type == "private" and bool(text) and not text.startswith("/"))


class AccessMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: Message | CallbackQuery, data: dict[str, Any]):
        user = event.from_user
        if not user:
            return None
        storage = data["storage"]
        staff = is_staff(storage, user.id)
        if not staff and storage.is_blocked(user.id):
            return None
        if storage.touch(user.id, user.full_name, user.username) and user.id != config.ADMIN_ID:
            total = storage.stats()["users"]
            await feed(data["bot"], f"👤 Yangi foydalanuvchi: {who(user.id, user.full_name, user.username)}\nJami: {total}")
        lang = data["lang"] = storage.get_lang(user.id) or guess_lang(user.language_code)
        missing = await missing_channels(data["bot"], storage, user.id) if needs_subscription(event) else []
        if missing:
            if isinstance(event, CallbackQuery):
                await event.answer(t(lang, "sub_no"), show_alert=True)
            else:
                await event.reply(t(lang, "subscribe"), reply_markup=subscribe_keyboard(lang, missing))
            return None
        return await handler(event, data)
