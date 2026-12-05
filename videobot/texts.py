"""Bot matnlari va formatlash yordamchilari."""
import html

from . import config

WELCOME = (
    "👋 <b>Salom, {name}!</b>\n\n"
    "Men video yuklovchi botman. Instagram, TikTok, YouTube, Facebook, X va "
    "boshqa saytlardan video hamda musiqa yuklab beraman.\n\n"
    "📎 <b>Havolani yuboring</b>, qolganini o'zim qilaman."
)
HELP = (
    "ℹ️ <b>Qanday ishlatiladi?</b>\n\n"
    "1️⃣ Video havolasini yuboring\n"
    "2️⃣ Sifatni yoki 🎵 MP3 ni tanlang\n"
    f"3️⃣ Tayyor fayl yuboriladi (maksimum {config.MAX_FILE_MB} MB, "
    f"{config.MAX_DURATION_MIN} daqiqagacha)\n\n"
    "⚠️ Yopiq (private) akkaunt videolarini yuklab bo'lmaydi.\n"
    "💡 Fayl katta bo'lsa, bot o'zi sifatni pasaytiradi."
)
ABOUT = (
    "🤖 <b>Video Yuklovchi</b>\n"
    "Instagram, TikTok, YouTube, Facebook, X, Pinterest, Reddit, VK va boshqa saytlar.\n\n"
    "⚠️ Faqat shaxsiy foydalanish uchun. Mualliflik huquqlariga rioya qiling."
)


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


def error_text(error: Exception) -> str:
    msg = str(error).lower()
    if any(w in msg for w in ("login", "private", "cookies", "sign in")):
        return "🔒 <b>Video yopiq</b> yoki login talab qiladi."
    if "unsupported url" in msg or "no suitable extractor" in msg:
        return "❌ Bu sayt qo'llab-quvvatlanmaydi."
    if "ffmpeg" in msg or "ffprobe" in msg:
        return "🛠 Serverda ffmpeg sozlanmagan."
    return "❌ <b>Yuklab bo'lmadi.</b>\nHavolani tekshirib, keyinroq urinib ko'ring."
