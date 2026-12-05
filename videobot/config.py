"""Sozlamalar: .env faylidan o'qiladi."""
import os
import shutil
import sys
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
COOKIES_FILE = os.getenv("COOKIES_FILE", "").strip()
DAILY_LIMIT = _int("DAILY_LIMIT", 30)  # 0 = cheksiz
REQUIRED_CHANNEL = os.getenv("REQUIRED_CHANNEL", "").strip()  # @kanal
AUDD_TOKEN = os.getenv("AUDD_TOKEN", "").strip()
BOT_API_URL = os.getenv("BOT_API_URL", "").strip()  # Local Bot API server
BOT_API_LOCAL_FILES = _int("BOT_API_LOCAL_FILES", 0) == 1
FFMPEG = find_ffmpeg()

ASSETS = BASE_DIR / "assets"
DATA_DIR = Path(os.getenv("DATA_DIR", "").strip() or BASE_DIR)
DOWNLOAD_DIR = DATA_DIR / "downloads"
DB_PATH = DATA_DIR / "bot.db"
QUALITIES = [1080, 720, 480, 360]
