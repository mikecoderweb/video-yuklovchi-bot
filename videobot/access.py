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


async def is_subscribed(bot: Bot, user_id: int) -> bool:
    if not config.REQUIRED_CHANNEL or user_id == config.ADMIN_ID:
        return True
    try:
        member = await bot.get_chat_member(config.REQUIRED_CHANNEL, user_id)
    except TelegramAPIError as e:
        # noto'g'ri sozlama butun botni to'xtatib qo'ymasin
        log.error("Obunani tekshirib bo'lmadi: %s", e)
        await notify_admin(bot, "Obuna tekshiruvi ishlamayapti", f"Bot kanalda adminmi? {e}")
        return True
    if member.status == ChatMemberStatus.RESTRICTED:
        return member.is_member
    return member.status not in (ChatMemberStatus.LEFT, ChatMemberStatus.KICKED)


def subscribe_keyboard(lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "open_channel"), url=f"https://t.me/{config.REQUIRED_CHANNEL.lstrip('@')}")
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
        if not staff and needs_subscription(event) and not await is_subscribed(data["bot"], user.id):
            if isinstance(event, CallbackQuery):
                await event.answer(t(lang, "sub_no"), show_alert=True)
            else:
                await event.reply(t(lang, "subscribe"), reply_markup=subscribe_keyboard(lang))
            return None
        return await handler(event, data)
