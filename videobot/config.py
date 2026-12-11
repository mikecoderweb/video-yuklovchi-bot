"""Sozlamalar: .env faylidan o'qiladi."""
import hashlib
import os
import shutil
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _int(name: str, default: int) -> int:
    value = os.getenv(name, "").strip()
    return int(value) if value else default


def find_ffmpeg() -> str | None:
    """venv faollashtirilmagan bo'lsa ham ffmpeg ni topadi."""
    candidates = [
        os.getenv("FFMPEG_PATH", "").strip(),
        shutil.which("ffmpeg"),
        Path(sys.prefix) / "bin" / "ffmpeg",
        BASE_DIR / "node_modules" / "ffmpeg-static" / "ffmpeg",
    ]
    try:
        import imageio_ffmpeg  # Vercel: tizimda ffmpeg yo'q, paket ichidagisi ishlatiladi

        candidates.append(imageio_ffmpeg.get_ffmpeg_exe())
    except (ImportError, RuntimeError):
        pass
    for c in candidates:
        if c and Path(c).is_file() and os.access(c, os.X_OK):
            return str(c)
    return None


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = _int("ADMIN_ID", 0)
MAX_FILE_MB = _int("MAX_FILE_MB", 50)
MAX_BYTES = MAX_FILE_MB * 1024 * 1024
MAX_CONCURRENT = _int("MAX_CONCURRENT", 3)
MAX_DURATION_MIN = _int("MAX_DURATION_MIN", 60)
# Render'da Secret File nomi cookies.txt bo'lsa, COOKIES_FILE yozish shart emas
_SECRET_COOKIES = Path("/etc/secrets/cookies.txt")
COOKIES_FILE = os.getenv("COOKIES_FILE", "").strip() or (str(_SECRET_COOKIES) if _SECRET_COOKIES.is_file() else "")
DAILY_LIMIT = _int("DAILY_LIMIT", 30)  # 0 = cheksiz
REQUIRED_CHANNEL = os.getenv("REQUIRED_CHANNEL", "").strip()  # @kanal
BOT_API_URL = os.getenv("BOT_API_URL", "").strip()  # Local Bot API server
BOT_API_LOCAL_FILES = _int("BOT_API_LOCAL_FILES", 0) == 1
FFMPEG = find_ffmpeg()
# faqat YouTube uchun proxy. Bo'sh bo'lsa Docker'da tekin WARP ulanadi (warp.py)
YT_PROXY = os.getenv("YT_PROXY", "").strip()

# Webhook: Render o'zi RENDER_EXTERNAL_URL beradi. Bo'sh bo'lsa polling ishlaydi.
SERVERLESS = bool(os.getenv("VERCEL"))
WEBHOOK_URL = (os.getenv("WEBHOOK_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
WEBHOOK_PATH = "/webhook"
# faqat Telegram so'rov yubora olishi uchun; berilmasa tokendan hosil qilinadi
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip() or hashlib.sha256(f"webhook:{BOT_TOKEN}".encode()).hexdigest()
PORT = _int("PORT", 8080)

ASSETS = BASE_DIR / "assets"
# Vercel'da faqat /tmp ga yozish mumkin
DATA_DIR = Path(os.getenv("DATA_DIR", "").strip() or ("/tmp" if SERVERLESS else BASE_DIR))
DOWNLOAD_DIR = DATA_DIR / "downloads"
DB_PATH = DATA_DIR / "bot.db"
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()  # Postgres (Neon)


def writable_cookies(path: str, folder: Path) -> str:
    """yt-dlp cookie faylini qayta yozadi, Render'dagi Secret File esa faqat o'qiladi."""
    source = Path(path)
    if not path or not source.is_file() or os.access(source, os.W_OK):
        return path
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "cookies.txt"
    shutil.copyfile(source, target)
    return str(target)


COOKIES_FILE = writable_cookies(COOKIES_FILE, DATA_DIR)


def cookie_summary(path: str) -> str:
    """Logga: qaysi saytga login bor. Cookie qiymatlari hech qachon yozilmaydi."""
    if not path or not Path(path).is_file():
        return "cookies.txt yo'q"
    now = time.time()
    found = {}  # (sayt, cookie nomi) -> muddati o'tmaganmi
    for line in Path(path).read_text(errors="ignore").splitlines():
        parts = line.removeprefix("#HttpOnly_").split("\t")
        if len(parts) == 7:
            expires = int(parts[4]) if parts[4].isdigit() else 0
            found[(parts[0].lstrip(".").removeprefix("www."), parts[5])] = not expires or expires > now
    result = []
    for site, needed in (("instagram.com", ("sessionid",)), ("youtube.com", ("LOGIN_INFO", "__Secure-3PSID")),
                         ("facebook.com", ("c_user", "xs"))):
        count = sum(1 for domain, _ in found if domain == site)
        missing = [name for name in needed if not found.get((site, name))]
        result.append(f"{site}: {count} ta, " + (f"login YO'Q ({', '.join(missing)})" if missing else "login bor"))
    return "cookies.txt | " + " | ".join(result)
QUALITIES = [1080, 720, 480, 360]
