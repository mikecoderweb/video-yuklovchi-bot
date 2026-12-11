"""Foydalanuvchilar, yuklashlar tarixi va file_id keshi.

DATABASE_URL berilsa Postgres (masalan, Neon), bo'lmasa SQLite fayli.
Postgres kerak, chunki bepul serverda disk har yangilanishda tozalanadi.
"""
import logging
import re
import sqlite3
import time
from pathlib import Path

log = logging.getLogger(__name__)
DAY = 24 * 60 * 60

# Telegram ID 32 bitga sig'maydi (BIGINT), vaqt uchun REAL aniqligi yetmaydi
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS users (id BIGINT PRIMARY KEY, lang TEXT, blocked INTEGER NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS downloads (user_id BIGINT, site TEXT, at DOUBLE PRECISION)",
    "CREATE INDEX IF NOT EXISTS downloads_user ON downloads (user_id, at)",
    "CREATE TABLE IF NOT EXISTS files "
    "(key TEXT PRIMARY KEY, kind TEXT NOT NULL, file_id TEXT NOT NULL, caption TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS channels (username TEXT PRIMARY KEY)",
)
NEW_COLUMNS = (
    ("lang", "TEXT"), ("blocked", "INTEGER NOT NULL DEFAULT 0"),
    ("name", "TEXT"), ("username", "TEXT"), ("seen", "DOUBLE PRECISION"),
    ("admin", "INTEGER NOT NULL DEFAULT 0"),
)


class Storage:
    def __init__(self, path: Path | str, url: str = ""):
        self.path, self.url = path, url
        self.db = self._connect()
        for statement in SCHEMA:
            self._run(statement)
        # eski bazada bu ustunlar yo'q
        have = self._columns("users")
        for column, kind in NEW_COLUMNS:
            if column not in have:
                self._run(f"ALTER TABLE users ADD COLUMN {column} {kind}")

    def _connect(self):
        if not self.url:
            return sqlite3.connect(self.path, isolation_level=None)  # har so'rov darhol saqlanadi
        import psycopg

        # prepare_threshold=None: Neon'ning "pooled" manzili bilan ham ishlaydi
        return psycopg.connect(self.url, autocommit=True, connect_timeout=15, prepare_threshold=None)

    def _query(self, sql: str, args: tuple = ()):
        if not self.url:
            return self.db.execute(sql, args)
        import psycopg

        sql = sql.replace("?", "%s")
        try:
            return self.db.execute(sql, args)
        except psycopg.OperationalError:
            # Neon bo'sh turganda ulanishni uzadi: qayta ulanamiz
            log.info("Bazaga qayta ulanish")
            self.db.close()
            self.db = self._connect()
            return self.db.execute(sql, args)

    def _columns(self, table: str) -> set[str]:
        cursor = self._query(f"SELECT * FROM {table} LIMIT 0")
        return {c[0] for c in cursor.description}

    def _run(self, sql: str, *args) -> None:
        self._query(sql, args)

    def _one(self, sql: str, *args):
        return self._query(sql, args).fetchone()

    # foydalanuvchilar
    def add_user(self, user_id: int) -> None:
        self._run("INSERT INTO users (id) VALUES (?) ON CONFLICT (id) DO NOTHING", user_id)

    def touch(self, user_id: int, name: str, username: str | None) -> bool:
        """Ism va oxirgi faollikni yozadi. True: bu odam birinchi marta keldi."""
        new = not self._one("SELECT 1 FROM users WHERE id=?", user_id)
        self.add_user(user_id)
        self._run("UPDATE users SET name=?, username=?, seen=? WHERE id=?", name, username, time.time(), user_id)
        return new

    def recent_users(self, limit: int = 20) -> list[tuple]:
        """(id, ism, username, oxirgi faollik, bloklangan, yuklashlar soni)"""
        return self._query(
            "SELECT id, name, username, seen, blocked,"
            " (SELECT COUNT(*) FROM downloads d WHERE d.user_id=users.id)"
            " FROM users ORDER BY seen DESC NULLS LAST LIMIT ?", (limit,)
        ).fetchall()

    def user_ids(self) -> list[int]:
        return [r[0] for r in self._query("SELECT id FROM users WHERE blocked=0").fetchall()]

    def get_lang(self, user_id: int) -> str | None:
        row = self._one("SELECT lang FROM users WHERE id=?", user_id)
        return row[0] if row else None

    def set_lang(self, user_id: int, lang: str) -> None:
        self.add_user(user_id)
        self._run("UPDATE users SET lang=? WHERE id=?", lang, user_id)

    def set_blocked(self, user_id: int, blocked: bool) -> None:
        self.add_user(user_id)
        self._run("UPDATE users SET blocked=? WHERE id=?", int(blocked), user_id)

    def is_blocked(self, user_id: int) -> bool:
        row = self._one("SELECT blocked FROM users WHERE id=?", user_id)
        return bool(row and row[0])

    # adminlar (superadmin bazada emas, ADMIN_ID da turadi)
    def set_admin(self, user_id: int, admin: bool) -> None:
        self.add_user(user_id)
        # yangi admin bloklangan bo'lsa, blokdan chiqadi
        sql = "UPDATE users SET admin=1, blocked=0 WHERE id=?" if admin else "UPDATE users SET admin=0 WHERE id=?"
        self._run(sql, user_id)

    def is_admin(self, user_id: int) -> bool:
        row = self._one("SELECT admin FROM users WHERE id=?", user_id)
        return bool(row and row[0])

    def admins(self) -> list[tuple]:
        """(id, ism, username)"""
        return self._query("SELECT id, name, username FROM users WHERE admin=1 ORDER BY id").fetchall()

    def find_user(self, username: str) -> int | None:
        row = self._one("SELECT id FROM users WHERE LOWER(username)=LOWER(?) ORDER BY seen DESC", username)
        return row[0] if row else None

    # majburiy obuna kanallari (@nom ko'rinishida)
    def add_channel(self, username: str) -> None:
        self._run("INSERT INTO channels VALUES (?) ON CONFLICT (username) DO NOTHING", username.lower())

    def remove_channel(self, username: str) -> bool:
        return self._query("DELETE FROM channels WHERE username=?", (username.lower(),)).rowcount > 0

    def channels(self) -> list[str]:
        return [r[0] for r in self._query("SELECT username FROM channels ORDER BY username").fetchall()]

    # yuklashlar
    def log_download(self, user_id: int, site: str) -> None:
        self._run("INSERT INTO downloads VALUES (?,?,?)", user_id, site, time.time())

    def downloads_today(self, user_id: int) -> int:
        return self._one(
            "SELECT COUNT(*) FROM downloads WHERE user_id=? AND at>?", user_id, time.time() - DAY
        )[0]

    def stats(self) -> dict:
        since = time.time() - DAY
        return {
            "users": self._one("SELECT COUNT(*) FROM users")[0],
            "blocked": self._one("SELECT COUNT(*) FROM users WHERE blocked=1")[0],
            "downloads": self._one("SELECT COUNT(*) FROM downloads")[0],
            "today": self._one("SELECT COUNT(*) FROM downloads WHERE at>?", since)[0],
            "cached": self._one("SELECT COUNT(*) FROM files")[0],
            "sites": self._query(
                "SELECT site, COUNT(*) AS n FROM downloads GROUP BY site ORDER BY n DESC LIMIT 8"
            ).fetchall(),
        }

    # kesh
    def get_file(self, key: str) -> tuple[str, str, str] | None:
        return self._one("SELECT kind, file_id, caption FROM files WHERE key=?", key)

    def save_file(self, key: str, kind: str, file_id: str, caption: str) -> None:
        self._run(
            "INSERT INTO files VALUES (?,?,?,?) ON CONFLICT (key) DO UPDATE SET"
            " kind=excluded.kind, file_id=excluded.file_id, caption=excluded.caption",
            key, kind, file_id, caption,
        )

    def forget_file(self, key: str) -> None:
        self._run("DELETE FROM files WHERE key=?", key)


def open_storage(path: Path | str, url: str = "") -> Storage:
    """Tashqi baza ishlamasa ham bot to'xtamaydi: SQLite'ga o'tadi."""
    if url:
        # Neon'dan "psql '...'" ko'rinishida nusxalangan bo'lsa ham manzilni ajratib olamiz
        found = re.search(r"postgres(?:ql)?://[^\s'\"]+", url)
        try:
            storage = Storage(path, found[0] if found else url)
            log.info("Baza: Postgres (ma'lumotlar saqlanib qoladi)")
            return storage
        except Exception as e:
            # xato matnida parol bo'lishi mumkin: faqat turi yoziladi
            log.error("Postgres'ga ulanib bo'lmadi (%s), SQLite ishlatiladi", type(e).__name__)
    log.info("Baza: SQLite (server yangilanganda o'chadi)")
    return Storage(path)
