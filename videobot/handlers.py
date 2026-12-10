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
from urllib.parse import urlsplit

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    InputMediaVideo,
    Message,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from . import config, downloader, gallery, media, music, texts
from .access import is_subscribed
from .notify import notify_admin
from .security import is_safe_url, platform_name
from .storage import Storage
from .texts import t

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
    lang: str = "uz"
    site: str = ""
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


def restore_request(card: Message, token: str, lang: str) -> Request | None:
    """Xotirada yo'q so'rovni (qayta ishga tushish, Vercel) kartochkaning o'zidan tiklaydi.

    Kartochka havola yozilgan xabarga reply, sifatlar esa tugmalarda turadi.
    """
    source = getattr(card, "reply_to_message", None)
    markup = getattr(card, "reply_markup", None)
    if not source or not source.from_user or not markup:
        return None
    found = URL_RE.search(source.text or source.caption or "")
    data = [b.callback_data or "" for row in markup.inline_keyboard for b in row]
    # faqat shu tokenli format tugmalari bor kartochka tiklanadi
    if not found or f"dl:a:{token}" not in data:
        return None
    url = found.group(0).rstrip(".,;:!?)")
    qualities = [q for q in config.QUALITIES if f"dl:{q}:{token}" in data]
    head, sep, _ = card.html_text.partition(t(lang, "choose_format"))
    return Request(
        user=source.from_user.id, url=url, key=url, caption=head + sep,
        qualities=qualities, sizes={}, lang=lang, site=site_of(url),
    )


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
    kb.button(text=t(req.lang, "cancel"), callback_data=f"cancel:{token}")
    n = len(req.qualities)
    kb.adjust(*[2] * (n // 2), *[1] * (n % 2), 1, 1)
    return kb.as_markup()


def stop_keyboard(token: str, lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "stop"), callback_data=f"cancel:{token}")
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
async def cmd_start(m: Message, storage: Storage, lang: str):
    storage.add_user(m.from_user.id)
    text = t(lang, "welcome", name=texts.clip(m.from_user.first_name or "👤", 64))
    banner = config.ASSETS / "welcome.jpg"
    if banner.is_file():
        try:
            await m.answer_photo(FSInputFile(banner), caption=text)
            return
        except TelegramAPIError:
            log.exception("Banner yuborilmadi")
    await m.answer(text)


@router.message(Command("help"))
async def cmd_help(m: Message, lang: str):
    await m.answer(t(lang, "help", mb=config.MAX_FILE_MB, min=config.MAX_DURATION_MIN))


@router.message(Command("about"))
async def cmd_about(m: Message, lang: str):
    await m.answer(t(lang, "about"))


@router.message(Command("lang"))
async def cmd_lang(m: Message, lang: str):
    kb = InlineKeyboardBuilder()
    for code, name in texts.LANGS.items():
        kb.button(text=name, callback_data=f"lang:{code}")
    kb.adjust(1)
    await m.answer(t(lang, "choose_lang"), reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("lang:"))
async def on_lang(c: CallbackQuery, storage: Storage):
    code = c.data.split(":", 1)[1]
    if code in texts.LANGS:
        storage.set_lang(c.from_user.id, code)
        await safe_edit(c.message, t(code, "lang_set"))
    await safe_answer(c)


@router.callback_query(F.data == "checksub")
async def on_check_sub(c: CallbackQuery, bot: Bot, lang: str):
    if await is_subscribed(bot, c.from_user.id):
        await safe_answer(c)
        await safe_edit(c.message, t(lang, "sub_ok"))
    else:
        await safe_answer(c, t(lang, "sub_no"), alert=True)


# ---------------------------------------------------------------- havola
def site_of(url: str) -> str:
    return (urlsplit(url).hostname or "?").lower().removeprefix("www.").removeprefix("m.")


def over_limit(storage: Storage, user: int) -> bool:
    if not config.DAILY_LIMIT or user == config.ADMIN_ID:
        return False
    return storage.downloads_today(user) >= config.DAILY_LIMIT


@router.message(F.text.regexp(URL_RE, mode="search") | F.caption.regexp(URL_RE, mode="search"))
async def on_link(m: Message, storage: Storage, bot: Bot, lang: str, bot_username: str):
    user = m.from_user.id
    storage.add_user(user)
    if user in busy_users:
        await m.reply(t(lang, "wait_prev"))
        return
    if over_limit(storage, user):
        await m.reply(t(lang, "limit", n=config.DAILY_LIMIT))
        return
    url = URL_RE.search(m.text or m.caption).group(0).rstrip(".,;:!?)")
    busy_users.add(user)
    try:
        wait = await m.reply(t(lang, "checking"))
        if not await asyncio.to_thread(is_safe_url, url):
            await wait.edit_text(t(lang, "bad_url"))
            return
        if gallery.is_gallery_url(url):
            if await send_gallery(m, url, bot_username):
                storage.log_download(user, site_of(url))
                await safe_delete(wait)
                return
            # story'ni yt-dlp ham login'siz ocholmaydi
            if gallery.is_story_url(url):
                await wait.edit_text(t(lang, "ig_login"))
                await notify_admin(bot, "Instagram story ochilmadi", "cookies.txt yo'q yoki eskirgan")
                return
        await show_card(m, wait, url, bot, lang)
    finally:
        busy_users.discard(user)


async def send_gallery(m: Message, url: str, bot_username: str) -> bool:
    """False bo'lsa oddiy video yo'li bilan davom etiladi."""
    workdir = config.DOWNLOAD_DIR / uuid.uuid4().hex
    workdir.mkdir(parents=True)
    try:
        async with download_slots:
            files = await gallery.download_gallery(url, workdir)
        await send_files(m, files, f"📥 {bot_username}")
        return True
    except Exception as e:
        log.warning("gallery (%s): %s", url, e)
        return False
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


async def send_files(m: Message, files: list[Path], caption: str):
    """Rasm/videolar albom bo'lib, 10 MB dan katta rasmlar hujjat bo'lib ketadi."""
    album, documents = [], []
    for path in files:
        if path.suffix.lower() in gallery.VIDEO_EXT:
            album.append(InputMediaVideo(media=FSInputFile(path), supports_streaming=True))
        elif path.stat().st_size <= 10 * 1024 * 1024:
            album.append(InputMediaPhoto(media=FSInputFile(path)))
        else:
            documents.append(path)
    if len(album) > 1:
        # aiogram obyektlari o'zgarmas: nusxa olinadi
        album[0] = album[0].model_copy(update={"caption": caption})
        await m.reply_media_group(album)
    elif album:
        item = album[0]
        send = m.reply_video if isinstance(item, InputMediaVideo) else m.reply_photo
        await send(item.media, caption=caption)
    for path in documents:
        await m.reply_document(FSInputFile(path), caption=caption)


async def show_card(m: Message, wait: Message, url: str, bot: Bot, lang: str):
    try:
        async with probe_slots:
            info = await asyncio.wait_for(asyncio.to_thread(downloader.fetch_info, url), timeout=60)
    except Exception as e:
        log.warning("fetch_info: %s", e)
        key = texts.error_key(e)
        if site_of(url).endswith("instagram.com") and key in ("private", "failed"):
            key = "ig_login"
        if key in ("failed", "ig_login", "blocked"):
            await notify_admin(bot, f"Havola ochilmadi: {site_of(url)}", f"{url}\n{e!r}")
        await wait.edit_text(t(lang, key))
        return

    duration = info.get("duration")
    if info.get("is_live"):
        await wait.edit_text(t(lang, "live"))
        return
    if duration and duration > config.MAX_DURATION_MIN * 60:
        await wait.edit_text(
            t(lang, "too_long", dur=texts.fmt_duration(duration), min=config.MAX_DURATION_MIN)
        )
        return

    uploader = texts.clip(info.get("uploader") or "", 60)
    caption = (
        f"<b>{texts.clip(info.get('title') or 'Video', 150)}</b>\n\n"
        f"{texts.clip(platform_name(url), 60)}\n"
        + (f"👤 {uploader}\n" if uploader else "")
        + f"⏱ {texts.fmt_duration(duration)}\n\n" + t(lang, "choose_format")
    )
    qualities = downloader.available_qualities(info)
    req = Request(
        user=m.from_user.id,
        url=url,
        key=f"{info.get('extractor_key')}:{info.get('id')}" if info.get("id") else url,
        caption=caption,
        qualities=qualities,
        sizes={q: downloader.estimate_size(info, q) for q in qualities},
        lang=lang,
        site=site_of(url),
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
async def on_cancel(c: CallbackQuery, lang: str):
    token = c.data.split(":", 1)[1]
    req = running.get(token) or pending.get(token) or restore_request(c.message, token, lang)
    if req and req.user != c.from_user.id:
        await safe_answer(c, t(lang, "not_yours"), alert=True)
        return
    if token in running:
        req.cancel.set()
        await safe_answer(c, t(lang, "stopping"))
        return
    pending.pop(token, None)
    await safe_answer(c, t(lang, "cancelled"))
    await safe_delete(c.message)


@router.callback_query(F.data.startswith("dl:"))
async def on_download(c: CallbackQuery, storage: Storage, bot: Bot, lang: str, bot_username: str):
    _, kind, token = c.data.split(":", 2)
    req = pending.get(token)
    if not req and token not in running:
        req = restore_request(c.message, token, lang)
        if req and not await asyncio.to_thread(is_safe_url, req.url):
            req = None
    if not req:
        await safe_answer(c, t(lang, "expired"), alert=True)
        return
    if c.from_user.id != req.user:
        await safe_answer(c, t(lang, "not_yours"), alert=True)
        return
    if req.user in busy_users:
        await safe_answer(c, t(lang, "wait_prev"), alert=True)
        return
    if over_limit(storage, req.user):
        await safe_answer(c, t(lang, "limit", n=config.DAILY_LIMIT), alert=True)
        return

    pending.pop(token, None)
    req.lang = lang
    busy_users.add(req.user)
    running[token] = req
    req.cancel.clear()
    card = c.message
    quality = None if kind == "a" else int(kind)
    cache_key = f"{req.key}|{quality or 'mp3'}"
    try:
        await safe_answer(c)
        if await send_cached(card, storage, cache_key, lang):
            await safe_delete(card)
        else:
            await download_and_send(card, token, req, quality, storage, cache_key, bot_username)
        storage.log_download(req.user, req.site)
    except Exception as e:
        if isinstance(e, downloader.CancelledByUser):
            note = t(lang, "stopped")
        elif isinstance(e, downloader.TooBigError):
            note = texts.too_big(lang)
        else:
            log.warning("Yuklashda xato (%s)", req.url, exc_info=True)
            key = texts.error_key(e)
            note = t(lang, key)
            if key == "failed":
                await notify_admin(bot, f"Yuklashda xato: {req.site}", f"{req.url}\n{e!r}")
        # tugmalar qaytadi: havolani qayta yubormasdan urinib ko'rish mumkin
        remember(token, req)
        await safe_edit(card, f"{req.caption}\n\n{note}", format_keyboard(token, req))
    finally:
        running.pop(token, None)
        busy_users.discard(req.user)


def song_keyboard(lang: str) -> InlineKeyboardMarkup | None:
    if not config.AUDD_TOKEN:
        return None
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "find_song"), callback_data="song")
    return kb.as_markup()


async def send_cached(card: Message, storage: Storage, key: str, lang: str) -> bool:
    cached = storage.get_file(key)
    if not cached:
        return False
    kind, file_id, caption = cached
    send = {"audio": card.answer_audio, "video": card.answer_video, "document": card.answer_document}[kind]
    try:
        extra = {"reply_markup": song_keyboard(lang)} if kind == "video" else {}
        await send(file_id, caption=caption, **extra)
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
    stop = stop_keyboard(token, req.lang)
    workdir = config.DOWNLOAD_DIR / uuid.uuid4().hex
    attempts = [None] if quality is None else quality_ladder(req, quality)
    try:
        if download_slots.locked():
            await safe_edit(card, t(req.lang, "queued"), stop)
        async with download_slots:
            for i, q in enumerate(attempts):
                if req.cancel.is_set():
                    raise downloader.CancelledByUser
                note = t(req.lang, "downloading", what="🎵 MP3" if q is None else f"🎬 {q}p")
                if q != quality:
                    note += "\n" + t(req.lang, "lowered")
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

        await safe_edit(card, t(req.lang, "sending"))
        await send_result(card, result, quality, storage, cache_key, bot_username, req.lang)
        await safe_delete(card)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


async def send_result(card, result, quality, storage, cache_key, bot_username, lang):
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
            reply_markup=song_keyboard(lang),
        )
        kind, file = "video", sent.video
    else:
        sent = await card.answer_document(FSInputFile(path), caption=caption)
        kind, file = "document", sent.document

    # Telegram turini o'zgartirishi mumkin (masalan, ovozsiz video -> GIF)
    if file:
        storage.save_file(cache_key, kind, file.file_id, caption)


@router.callback_query(F.data == "song")
async def on_song(c: CallbackQuery, storage: Storage, bot: Bot, lang: str):
    user = c.from_user.id
    video = getattr(c.message, "video", None)
    if not config.AUDD_TOKEN or not video:
        await safe_answer(c, t(lang, "song_fail"), alert=True)
        return
    if user in busy_users:
        await safe_answer(c, t(lang, "wait_prev"), alert=True)
        return
    if over_limit(storage, user):
        await safe_answer(c, t(lang, "limit", n=config.DAILY_LIMIT), alert=True)
        return
    busy_users.add(user)
    workdir = config.DOWNLOAD_DIR / uuid.uuid4().hex
    try:
        await safe_answer(c, t(lang, "song_wait"))
        workdir.mkdir(parents=True)
        path = workdir / "video.mp4"
        await bot.download(video.file_id, destination=path, timeout=300)
        song = await music.recognize(path)
        storage.log_download(user, "audd")  # pullik API: limitga kiradi
        if not song:
            await c.message.reply(t(lang, "song_none"))
            return
        text = f"🎵 <b>{texts.clip(song.get('artist') or '?', 100)}</b> — {texts.clip(song.get('title') or '?', 150)}"
        if song.get("song_link"):
            text += f"\n{texts.clip(song['song_link'], 300)}"
        await c.message.reply(text)
    except Exception as e:
        log.warning("Qo'shiq aniqlash", exc_info=True)
        await notify_admin(bot, "Qo'shiq aniqlashda xato", repr(e))
        await c.message.reply(t(lang, "song_fail"))
    finally:
        busy_users.discard(user)
        shutil.rmtree(workdir, ignore_errors=True)


@router.message(Command("id"))
async def cmd_id(m: Message):
    await m.answer(f"🆔 <code>{m.from_user.id}</code>")


# ---------------------------------------------------------------- nom bilan qidirish
@router.message(F.chat.type == ChatType.PRIVATE, F.text, ~F.text.startswith("/"))
async def on_search(m: Message, storage: Storage, lang: str):
    user = m.from_user.id
    storage.add_user(user)
    query = " ".join(m.text.split())[:100]
    if len(query) < 2:
        await m.answer(t(lang, "send_link"))
        return
    if user in busy_users:
        await m.reply(t(lang, "wait_prev"))
        return
    busy_users.add(user)
    try:
        wait = await m.reply(t(lang, "song_wait"))
        try:
            async with probe_slots:
                found = await asyncio.wait_for(asyncio.to_thread(downloader.search_music, query), timeout=60)
        except Exception as e:
            log.warning("Qidiruv (%s): %s", query, e)
            await wait.edit_text(t(lang, "failed"))
            return
        if not found:
            await wait.edit_text(t(lang, "song_none"))
            return
        kb = InlineKeyboardBuilder()
        for item in found:
            label = f"{texts.fmt_duration(item['duration'])} · {item['title']}"
            kb.button(text=label[:60], callback_data=f"pick:{item['id']}")
        kb.adjust(1)
        await wait.edit_text(t(lang, "search_results", q=texts.clip(query, 100)), reply_markup=kb.as_markup())
    finally:
        busy_users.discard(user)


@router.callback_query(F.data.regexp(r"^pick:[\w-]{11}$"))
async def on_pick(c: CallbackQuery, storage: Storage, bot: Bot, lang: str, bot_username: str):
    user = c.from_user.id
    if user in busy_users:
        await safe_answer(c, t(lang, "wait_prev"), alert=True)
        return
    if over_limit(storage, user):
        await safe_answer(c, t(lang, "limit", n=config.DAILY_LIMIT), alert=True)
        return
    video_id = c.data.split(":", 1)[1]
    url = f"https://www.youtube.com/watch?v={video_id}"
    cache_key = f"Youtube:{video_id}|mp3"
    token = uuid.uuid4().hex[:12]
    req = Request(user, url, f"Youtube:{video_id}", "", [], {}, lang=lang, site="youtube.com")
    busy_users.add(user)
    running[token] = req
    card = None
    try:
        await safe_answer(c)
        # natijalar ro'yxati joyida qoladi: boshqa qo'shiqni ham tanlash mumkin
        card = await c.message.answer(t(lang, "downloading", what="🎵 MP3"))
        if await send_cached(card, storage, cache_key, lang):
            await safe_delete(card)
        else:
            await download_and_send(card, token, req, None, storage, cache_key, bot_username)
        storage.log_download(user, req.site)
    except Exception as e:
        if isinstance(e, downloader.CancelledByUser):
            note = t(lang, "stopped")
        elif isinstance(e, downloader.TooBigError):
            note = texts.too_big(lang)
        else:
            log.warning("Yuklashda xato (%s)", url, exc_info=True)
            key = texts.error_key(e)
            note = t(lang, key)
            if key == "failed":
                await notify_admin(bot, "Yuklashda xato: youtube.com", f"{url}\n{e!r}")
        if card:
            await safe_edit(card, note)
    finally:
        running.pop(token, None)
        busy_users.discard(user)


@router.message(F.chat.type == ChatType.PRIVATE)
async def on_other(m: Message, lang: str):
    await m.answer(t(lang, "send_link"))
