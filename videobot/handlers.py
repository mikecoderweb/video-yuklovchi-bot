"""Telegram buyruqlari, havola kartochkasi va yuklash."""
import asyncio
import logging
import re
import shutil
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from . import config, downloader, media, texts
from .security import is_safe_url, platform_name
from .storage import Storage

log = logging.getLogger(__name__)
router = Router()

URL_RE = re.compile(r"https?://[^\s<>\"']+")
PENDING_LIMIT = 500


@dataclass
class Request:
    user: int
    url: str
    key: str
    caption: str
    qualities: list[int]
    sizes: dict[int, int | None]
    cancel: threading.Event = field(default_factory=threading.Event)


pending: "OrderedDict[str, Request]" = OrderedDict()  # token -> so'rov
running: dict[str, Request] = {}  # token -> yuklanayotgan so'rov
busy_users: set[int] = set()  # bir foydalanuvchi = bitta ish
download_slots = asyncio.Semaphore(config.MAX_CONCURRENT)
probe_slots = asyncio.Semaphore(config.MAX_CONCURRENT * 2)


def remember(token: str, req: Request) -> None:
    pending[token] = req
    while len(pending) > PENDING_LIMIT:
        pending.popitem(last=False)


def format_keyboard(token: str, req: Request) -> InlineKeyboardMarkup:
    icons = {1080: "🔥", 720: "🎬", 480: "📺", 360: "📱"}
    kb = InlineKeyboardBuilder()
    for q in req.qualities:
        label = f"{icons[q]} {q}p"
        size = req.sizes.get(q)
        if size:
            label += f" · {texts.fmt_size(size)}" + (" ⚠️" if size > config.MAX_BYTES else "")
        kb.button(text=label, callback_data=f"dl:{q}:{token}")
    kb.button(text="🎵 MP3 (audio)", callback_data=f"dl:a:{token}")
    kb.button(text="✖️ Bekor qilish", callback_data=f"cancel:{token}")
    n = len(req.qualities)
    kb.adjust(*[2] * (n // 2), *[1] * (n % 2), 1, 1)
    return kb.as_markup()


def stop_keyboard(token: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="⛔ To'xtatish", callback_data=f"cancel:{token}")
    return kb.as_markup()


async def safe_answer(c: CallbackQuery, text: str | None = None, alert: bool = False):
    try:
        await c.answer(text, show_alert=alert)
    except TelegramBadRequest as e:
        log.debug("callback answer: %s", e)


async def safe_edit(msg: Message, text: str, kb: InlineKeyboardMarkup | None = None):
    try:
        if msg.photo:
            await msg.edit_caption(caption=text, reply_markup=kb)
        else:
            await msg.edit_text(text, reply_markup=kb)
    except TelegramAPIError as e:
        log.debug("edit: %s", e)


async def safe_delete(msg: Message):
    try:
        await msg.delete()
    except TelegramAPIError as e:
        log.debug("delete: %s", e)


# ---------------------------------------------------------------- buyruqlar
@router.message(CommandStart())
async def cmd_start(m: Message, storage: Storage):
    storage.add_user(m.from_user.id)
    text = texts.WELCOME.format(name=texts.clip(m.from_user.first_name or "do'st", 64))
    banner = config.ASSETS / "welcome.jpg"
    if banner.is_file():
        try:
            await m.answer_photo(FSInputFile(banner), caption=text)
            return
        except TelegramAPIError:
            log.exception("Banner yuborilmadi")
    await m.answer(text)


@router.message(Command("help"))
async def cmd_help(m: Message):
    await m.answer(texts.HELP)


@router.message(Command("about"))
async def cmd_about(m: Message):
    await m.answer(texts.ABOUT)


@router.message(Command("stats"), F.from_user.id == config.ADMIN_ID)
async def cmd_stats(m: Message, storage: Storage):
    s = storage.stats()
    await m.answer(
        f"📊 <b>Statistika</b>\n👥 Foydalanuvchilar: {s['users']}\n"
        f"📥 Yuklashlar: {s['downloads']}\n⚡ Keshdagi fayllar: {s['cached']}"
    )


# ---------------------------------------------------------------- havola
@router.message(F.text.regexp(URL_RE, mode="search") | F.caption.regexp(URL_RE, mode="search"))
async def on_link(m: Message, storage: Storage):
    if not m.from_user:
        return
    user = m.from_user.id
    if user in busy_users:
        await m.reply("⏳ Avvalgi so'rov tugashini kuting.")
        return
    url = URL_RE.search(m.text or m.caption).group(0).rstrip(".,;:!?)")
    busy_users.add(user)
    try:
        storage.add_user(user)
        await show_card(m, url)
    finally:
        busy_users.discard(user)


async def show_card(m: Message, url: str):
    wait = await m.reply("🔎 Havola tekshirilmoqda...")
    try:
        if not await asyncio.to_thread(is_safe_url, url):
            await wait.edit_text("❌ Havola noto'g'ri yoki ruxsat etilmagan.")
            return
        async with probe_slots:
            info = await asyncio.wait_for(asyncio.to_thread(downloader.fetch_info, url), timeout=60)
    except Exception as e:
        log.warning("fetch_info: %s", e)
        await wait.edit_text(texts.error_text(e))
        return

    duration = info.get("duration")
    if info.get("is_live"):
        await wait.edit_text("🔴 Jonli efirni yuklab bo'lmaydi.")
        return
    if duration and duration > config.MAX_DURATION_MIN * 60:
        await wait.edit_text(
            f"⏱ Video juda uzun ({texts.fmt_duration(duration)}).\n"
            f"Maksimum: {config.MAX_DURATION_MIN} daqiqa."
        )
        return

    uploader = texts.clip(info.get("uploader") or "", 60)
    caption = (
        f"<b>{texts.clip(info.get('title') or 'Video', 150)}</b>\n\n"
        f"{texts.clip(platform_name(url), 60)}\n"
        + (f"👤 {uploader}\n" if uploader else "")
        + f"⏱ {texts.fmt_duration(duration)}\n\n👇 <b>Formatni tanlang:</b>"
    )
    qualities = downloader.available_qualities(info)
    req = Request(
        user=m.from_user.id,
        url=url,
        key=f"{info.get('extractor_key')}:{info.get('id')}" if info.get("id") else url,
        caption=caption,
        qualities=qualities,
        sizes={q: downloader.estimate_size(info, q) for q in qualities},
    )
    token = uuid.uuid4().hex[:12]
    remember(token, req)
    markup = format_keyboard(token, req)

    # saytning muqovasi -> zaxira rasm -> oddiy matn
    cover = config.ASSETS / "cover.jpg"
    photos = [info.get("thumbnail"), FSInputFile(cover) if cover.is_file() else None]
    for photo in filter(None, photos):
        try:
            await m.reply_photo(photo, caption=caption, reply_markup=markup)
            break
        except TelegramAPIError as e:
            log.info("Muqova yuborilmadi: %s", e)
    else:
        await m.reply(caption, reply_markup=markup)
    await safe_delete(wait)


# ---------------------------------------------------------------- tugmalar
@router.callback_query(F.data.startswith("cancel:"))
async def on_cancel(c: CallbackQuery):
    token = c.data.split(":", 1)[1]
    req = running.get(token) or pending.get(token)
    if req and req.user != c.from_user.id:
        await safe_answer(c, "Bu sizning so'rovingiz emas.", alert=True)
        return
    if token in running:
        req.cancel.set()
        await safe_answer(c, "To'xtatilmoqda...")
        return
    pending.pop(token, None)
    await safe_answer(c, "Bekor qilindi")
    await safe_delete(c.message)


@router.callback_query(F.data.startswith("dl:"))
async def on_download(c: CallbackQuery, storage: Storage, bot_username: str):
    _, kind, token = c.data.split(":", 2)
    req = pending.get(token)
    if not req:
        await safe_answer(c, "Havola eskirgan, qaytadan yuboring.", alert=True)
        return
    if c.from_user.id != req.user:
        await safe_answer(c, "Bu sizning so'rovingiz emas.", alert=True)
        return
    if req.user in busy_users:
        await safe_answer(c, "Avvalgi yuklash tugashini kuting ⏳", alert=True)
        return

    pending.pop(token)
    busy_users.add(req.user)
    running[token] = req
    req.cancel.clear()
    card = c.message
    quality = None if kind == "a" else int(kind)
    cache_key = f"{req.key}|{quality or 'mp3'}"
    try:
        await safe_answer(c)
        if await send_cached(card, storage, cache_key):
            await safe_delete(card)
        else:
            await download_and_send(card, token, req, quality, storage, cache_key, bot_username)
        storage.count_download()
    except Exception as e:
        if isinstance(e, downloader.CancelledByUser):
            note = "⛔ Yuklash to'xtatildi."
        elif isinstance(e, downloader.TooBigError):
            note = f"⚠️ <b>Fayl {config.MAX_FILE_MB} MB dan katta.</b>\nMP3 ni sinab ko'ring."
        else:
            log.warning("Yuklashda xato (%s)", req.url, exc_info=True)
            note = texts.error_text(e)
        # tugmalar qaytadi: havolani qayta yubormasdan urinib ko'rish mumkin
        remember(token, req)
        await safe_edit(card, f"{req.caption}\n\n{note}", format_keyboard(token, req))
    finally:
        running.pop(token, None)
        busy_users.discard(req.user)


async def send_cached(card: Message, storage: Storage, key: str) -> bool:
    cached = storage.get_file(key)
    if not cached:
        return False
    kind, file_id, caption = cached
    send = {"audio": card.answer_audio, "video": card.answer_video, "document": card.answer_document}[kind]
    try:
        await send(file_id, caption=caption)
    except TelegramBadRequest:
        storage.forget_file(key)
        return False
    return True


def quality_ladder(req: Request, quality: int) -> list[int]:
    """Tanlangan sifatdan pastga; taxminan katta chiqadiganlari o'tkazib yuboriladi."""
    ladder = [q for q in config.QUALITIES if q <= quality]
    fits = [q for q in ladder if (req.sizes.get(q) or 0) <= config.MAX_BYTES]
    return fits or ladder[-1:]


async def download_and_send(card, token, req, quality, storage, cache_key, bot_username):
    loop = asyncio.get_running_loop()
    stop = stop_keyboard(token)
    workdir = config.DOWNLOAD_DIR / uuid.uuid4().hex
    attempts = [None] if quality is None else quality_ladder(req, quality)
    try:
        if download_slots.locked():
            await safe_edit(card, "🕒 <b>Navbatda turibsiz...</b>", stop)
        async with download_slots:
            for i, q in enumerate(attempts):
                if req.cancel.is_set():
                    raise downloader.CancelledByUser
                note = f"⏳ <b>{'🎵 MP3' if q is None else f'🎬 {q}p'} yuklanmoqda...</b>"
                if q != quality:
                    note += "\n♻️ Hajm katta bo'lgani uchun sifat pasaytirildi"
                await safe_edit(card, f"{note}\n\n{texts.progress_bar(0)}", stop)

                last = 0.0

                def on_progress(pct: float, note=note):
                    nonlocal last
                    if time.monotonic() - last < 3:
                        return
                    last = time.monotonic()
                    asyncio.run_coroutine_threadsafe(
                        safe_edit(card, f"{note}\n\n{texts.progress_bar(pct)}", stop), loop
                    )

                shutil.rmtree(workdir, ignore_errors=True)
                workdir.mkdir(parents=True)
                try:
                    result = await asyncio.to_thread(
                        downloader.download_media, req.url, q, workdir, on_progress, req.cancel
                    )
                    break
                except downloader.TooBigError:
                    if i == len(attempts) - 1:
                        raise

        await safe_edit(card, "📤 <b>Telegramga yuborilmoqda...</b>")
        await send_result(card, result, quality, storage, cache_key, bot_username)
        await safe_delete(card)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


async def send_result(card, result, quality, storage, cache_key, bot_username):
    path: Path = result["path"]
    caption = f"<b>{texts.clip(result['title'], 200)}</b>\n\n📥 {bot_username}"
    duration = int(result["duration"]) if result["duration"] else None

    if quality is None:
        sent = await card.answer_audio(
            FSInputFile(path),
            title=result["title"][:64],
            performer=(result["uploader"] or "")[:64] or None,
            duration=duration,
            caption=caption,
        )
        kind, file = "audio", sent.audio
    elif path.suffix.lower() == ".mp4":
        thumb = await media.make_thumb(path)
        width, height, real_duration = await media.probe_video(path)
        sent = await card.answer_video(
            FSInputFile(path),
            caption=caption,
            duration=real_duration or duration,
            width=width or result["width"],
            height=height or result["height"],
            thumbnail=FSInputFile(thumb) if thumb else None,
            supports_streaming=True,
        )
        kind, file = "video", sent.video
    else:
        sent = await card.answer_document(FSInputFile(path), caption=caption)
        kind, file = "document", sent.document

    # Telegram turini o'zgartirishi mumkin (masalan, ovozsiz video -> GIF)
    if file:
        storage.save_file(cache_key, kind, file.file_id, caption)


@router.message(F.chat.type == ChatType.PRIVATE)
async def on_other(m: Message):
    await m.answer("📎 Iltimos, video <b>havolasini</b> yuboring (https://...).")
