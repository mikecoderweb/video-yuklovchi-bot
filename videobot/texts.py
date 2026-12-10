"""Bot matnlari (uz / ru / en) va formatlash yordamchilari."""
import html

from . import config

LANGS = {"uz": "🇺🇿 O'zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English"}

# har bir kalit: (uz, ru, en)
_T = {
    "welcome": (
        "👋 <b>Salom, {name}!</b>\n\nInstagram, TikTok, Facebook, X, Pinterest va boshqa saytlardan "
        "video va rasm yuklab beraman.\n\n📎 <b>Havolani yuboring</b>.\n🌐 Til: /lang",
        "👋 <b>Привет, {name}!</b>\n\nСкачиваю видео и фото из Instagram, TikTok, Facebook, X, "
        "Pinterest и других сайтов.\n\n📎 <b>Отправьте ссылку</b>.\n🌐 Язык: /lang",
        "👋 <b>Hi, {name}!</b>\n\nI download videos and photos from Instagram, TikTok, Facebook, X, "
        "Pinterest and more.\n\n📎 <b>Send me a link</b>.\n🌐 Language: /lang",
    ),
    "help": (
        "ℹ️ <b>Qanday ishlatiladi?</b>\n\n1️⃣ Havola yuboring\n2️⃣ Sifatni yoki MP3 ni tanlang\n"
        "3️⃣ Fayl tayyor (maks. {mb} MB, {min} daqiqa)\n\n⚠️ Yopiq akkauntlar yuklanmaydi.",
        "ℹ️ <b>Как пользоваться?</b>\n\n1️⃣ Отправьте ссылку\n2️⃣ Выберите качество или MP3\n"
        "3️⃣ Файл готов (до {mb} МБ, {min} мин)\n\n⚠️ Закрытые аккаунты не скачиваются.",
        "ℹ️ <b>How to use</b>\n\n1️⃣ Send a link\n2️⃣ Pick a quality or MP3\n"
        "3️⃣ Get the file (max {mb} MB, {min} min)\n\n⚠️ Private accounts are not supported.",
    ),
    "about": (
        "🤖 <b>Video Yuklovchi</b>\n⚠️ Faqat shaxsiy foydalanish uchun. Mualliflik huquqiga rioya qiling.",
        "🤖 <b>Загрузчик видео</b>\n⚠️ Только для личного использования. Соблюдайте авторские права.",
        "🤖 <b>Video Downloader</b>\n⚠️ Personal use only. Respect copyright.",
    ),
    "send_link": (
        "📎 Iltimos, video <b>havolasini</b> yuboring.",
        "📎 Пожалуйста, отправьте <b>ссылку</b> на видео.",
        "📎 Please send a video <b>link</b>.",
    ),
    "choose_lang": ("🌐 Tilni tanlang:", "🌐 Выберите язык:", "🌐 Choose a language:"),
    "lang_set": ("✅ Til: o'zbekcha", "✅ Язык: русский", "✅ Language: English"),
    "wait_prev": (
        "⏳ Avvalgi so'rov tugashini kuting.",
        "⏳ Дождитесь окончания прошлого запроса.",
        "⏳ Wait for your previous request to finish.",
    ),
    "checking": ("🔎 Havola tekshirilmoqda...", "🔎 Проверяю ссылку...", "🔎 Checking the link..."),
    "bad_url": (
        "❌ Havola noto'g'ri yoki ruxsat etilmagan.",
        "❌ Неверная или запрещённая ссылка.",
        "❌ Invalid or forbidden link.",
    ),
    "live": ("🔴 Jonli efir yuklanmaydi.", "🔴 Прямые эфиры не скачиваются.", "🔴 Live streams are not supported."),
    "too_long": (
        "⏱ Video juda uzun ({dur}). Maksimum: {min} daqiqa.",
        "⏱ Видео слишком длинное ({dur}). Максимум: {min} мин.",
        "⏱ Video is too long ({dur}). Maximum: {min} min.",
    ),
    "choose_format": ("👇 <b>Formatni tanlang:</b>", "👇 <b>Выберите формат:</b>", "👇 <b>Choose a format:</b>"),
    "cancel": ("✖️ Bekor qilish", "✖️ Отмена", "✖️ Cancel"),
    "stop": ("⛔ To'xtatish", "⛔ Остановить", "⛔ Stop"),
    "cancelled": ("Bekor qilindi", "Отменено", "Cancelled"),
    "stopping": ("To'xtatilmoqda...", "Останавливаю...", "Stopping..."),
    "stopped": ("⛔ Yuklash to'xtatildi.", "⛔ Загрузка остановлена.", "⛔ Download stopped."),
    "expired": (
        "Havola eskirgan, qaytadan yuboring.",
        "Запрос устарел, отправьте ссылку снова.",
        "Request expired, send the link again.",
    ),
    "not_yours": ("Bu sizning so'rovingiz emas.", "Это не ваш запрос.", "This is not your request."),
    "queued": ("🕒 <b>Navbatda turibsiz...</b>", "🕒 <b>Вы в очереди...</b>", "🕒 <b>You are in the queue...</b>"),
    "downloading": ("⏳ <b>{what} yuklanmoqda...</b>", "⏳ <b>Скачиваю {what}...</b>", "⏳ <b>Downloading {what}...</b>"),
    "lowered": (
        "♻️ Hajm katta bo'lgani uchun sifat pasaytirildi",
        "♻️ Качество снижено из-за размера",
        "♻️ Quality lowered because of the size",
    ),
    "sending": ("📤 <b>Yuborilmoqda...</b>", "📤 <b>Отправляю...</b>", "📤 <b>Sending...</b>"),
    "too_big": (
        "⚠️ <b>Fayl {mb} MB dan katta.</b>",
        "⚠️ <b>Файл больше {mb} МБ.</b>",
        "⚠️ <b>The file is larger than {mb} MB.</b>",
    ),
    "private": (
        "🔒 <b>Yopiq kontent</b> yoki login talab qiladi.",
        "🔒 <b>Закрытый контент</b> или требуется вход.",
        "🔒 <b>Private content</b> or login required.",
    ),
    "ig_login": (
        "🔒 <b>Instagram buni bermadi.</b> Akkaunt yopiq, story muddati o'tgan yoki botda Instagram login sozlanmagan.",
        "🔒 <b>Instagram не отдал этот файл.</b> Аккаунт закрыт, история истекла или в боте не настроен вход в Instagram.",
        "🔒 <b>Instagram refused.</b> The account is private, the story expired, or Instagram login is not set up in the bot.",
    ),
    "blocked": (
        "🚧 <b>YouTube hozircha serverimizni bloklayapti.</b> Birozdan keyin urinib ko'ring.",
        "🚧 <b>YouTube временно блокирует наш сервер.</b> Попробуйте позже.",
        "🚧 <b>YouTube is blocking our server right now.</b> Try again later.",
    ),
    "no_youtube": (
        "🚫 YouTube qo'llab-quvvatlanmaydi. Instagram, TikTok, Facebook, X yoki Pinterest havolasini yuboring.",
        "🚫 YouTube не поддерживается. Отправьте ссылку из Instagram, TikTok, Facebook, X или Pinterest.",
        "🚫 YouTube is not supported. Send an Instagram, TikTok, Facebook, X or Pinterest link.",
    ),
    "unsupported": ("❌ Bu sayt qo'llab-quvvatlanmaydi.", "❌ Этот сайт не поддерживается.", "❌ This site is not supported."),
    "failed": (
        "❌ <b>Yuklab bo'lmadi.</b> Keyinroq urinib ko'ring.",
        "❌ <b>Не удалось скачать.</b> Попробуйте позже.",
        "❌ <b>Download failed.</b> Try again later.",
    ),
    "limit": (
        "🚦 Kunlik limit tugadi ({n} ta / 24 soat). Keyinroq urinib ko'ring.",
        "🚦 Дневной лимит исчерпан ({n} за 24 часа). Попробуйте позже.",
        "🚦 Daily limit reached ({n} per 24 hours). Try later.",
    ),
    "subscribe": (
        "📢 Botdan foydalanish uchun kanalga obuna bo'ling, so'ng havolani qayta yuboring.",
        "📢 Подпишитесь на канал и отправьте ссылку ещё раз.",
        "📢 Subscribe to the channel, then send the link again.",
    ),
    "open_channel": ("📢 Kanal", "📢 Канал", "📢 Channel"),
    "check_sub": ("✅ Tekshirish", "✅ Проверить", "✅ Check"),
    "sub_ok": ("✅ Rahmat! Havolani yuboring.", "✅ Спасибо! Отправьте ссылку.", "✅ Thanks! Send a link."),
    "sub_no": ("Hali obuna bo'lmagansiz.", "Вы ещё не подписаны.", "You are not subscribed yet."),
    "find_song": ("🔍 Qo'shiqni topish", "🔍 Найти песню", "🔍 Find the song"),
    "song_wait": ("🎧 Qidirilmoqda...", "🎧 Ищу...", "🎧 Searching..."),
    "song_none": ("🤷 Qo'shiq topilmadi.", "🤷 Песня не найдена.", "🤷 No song found."),
    "song_fail": ("❌ Qo'shiqni aniqlab bo'lmadi.", "❌ Не удалось распознать.", "❌ Recognition failed."),
}


def t(lang: str, key: str, **values) -> str:
    text = _T[key][list(LANGS).index(lang if lang in LANGS else "uz")]
    return text.format(**values) if values else text


def guess_lang(code: str | None) -> str:
    code = (code or "uz")[:2]
    return code if code in LANGS else ("ru" if code in ("be", "kk", "ky", "tg", "uk") else "en")


def clip(text: str, limit: int) -> str:
    """Avval qirqadi, keyin escape qiladi (HTML belgilari buzilmaydi)."""
    return html.escape(text[:limit])


def fmt_duration(sec) -> str:
    if not sec:
        return "—"
    h, rem = divmod(int(sec), 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_size(size: int) -> str:
    return f"{size / 1024 / 1024:.1f} MB"


def progress_bar(pct: float, width: int = 12) -> str:
    pct = max(0, min(100, pct))
    filled = round(width * pct / 100)
    return "▰" * filled + "▱" * (width - filled) + f" <b>{int(pct)}%</b>"


def error_key(error: Exception) -> str:
    msg = str(error).lower()
    # "Sign in to confirm you're not a bot": video yopiq emas, server IP bloklangan
    if "not a bot" in msg:
        return "blocked"
    if any(w in msg for w in ("login", "private", "cookies", "sign in", "401 unauthorized")):
        return "private"
    if "unsupported url" in msg or "no suitable extractor" in msg:
        return "unsupported"
    return "failed"


def too_big(lang: str) -> str:
    return t(lang, "too_big", mb=config.MAX_FILE_MB)
