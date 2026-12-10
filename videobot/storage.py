"""SQLite: foydalanuvchilar, yuklashlar tarixi va file_id keshi."""
import sqlite3
import time
from pathlib import Path

DAY = 24 * 60 * 60


class Storage:
    def __init__(self, path: Path | str):
        self.db = sqlite3.connect(path)
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, lang TEXT, blocked INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS downloads (user_id INTEGER, site TEXT, at REAL);
            CREATE INDEX IF NOT EXISTS downloads_user ON downloads (user_id, at);
            CREATE TABLE IF NOT EXISTS files (
                key TEXT PRIMARY KEY, kind TEXT NOT NULL, file_id TEXT NOT NULL, caption TEXT NOT NULL
            );
            """
        )
        # eski bazada bu ustunlar yo'q
        have = {r[1] for r in self.db.execute("PRAGMA table_info(users)")}
        new_columns = (
            ("lang", "TEXT"), ("blocked", "INTEGER NOT NULL DEFAULT 0"),
            ("name", "TEXT"), ("username", "TEXT"), ("seen", "REAL"),
        )
        for column, kind in new_columns:
            if column not in have:
                self._run(f"ALTER TABLE users ADD COLUMN {column} {kind}")

    def _run(self, sql: str, *args) -> None:
        with self.db:
            self.db.execute(sql, args)

    def _one(self, sql: str, *args):
        return self.db.execute(sql, args).fetchone()

    # foydalanuvchilar
    def add_user(self, user_id: int) -> None:
        self._run("INSERT OR IGNORE INTO users (id) VALUES (?)", user_id)

    def touch(self, user_id: int, name: str, username: str | None) -> bool:
        """Ism va oxirgi faollikni yozadi. True: bu odam birinchi marta keldi."""
        new = not self._one("SELECT 1 FROM users WHERE id=?", user_id)
        self.add_user(user_id)
        self._run("UPDATE users SET name=?, username=?, seen=? WHERE id=?", name, username, time.time(), user_id)
        return new

    def recent_users(self, limit: int = 20) -> list[tuple]:
        """(id, ism, username, oxirgi faollik, bloklangan, yuklashlar soni)"""
        return self.db.execute(
            "SELECT id, name, username, seen, blocked,"
            " (SELECT COUNT(*) FROM downloads d WHERE d.user_id=users.id)"
            " FROM users ORDER BY seen DESC LIMIT ?", (limit,)
        ).fetchall()

    def recent_downloads(self, limit: int = 20) -> list[tuple]:
        """(vaqt, sayt, id, ism, username)"""
        return self.db.execute(
            "SELECT d.at, d.site, d.user_id, u.name, u.username FROM downloads d"
            " LEFT JOIN users u ON u.id=d.user_id ORDER BY d.at DESC LIMIT ?", (limit,)
        ).fetchall()

    def user_ids(self) -> list[int]:
        return [r[0] for r in self.db.execute("SELECT id FROM users WHERE blocked=0")]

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
            "sites": self.db.execute(
                "SELECT site, COUNT(*) n FROM downloads GROUP BY site ORDER BY n DESC LIMIT 8"
            ).fetchall(),
        }

    # kesh
    def get_file(self, key: str) -> tuple[str, str, str] | None:
        return self._one("SELECT kind, file_id, caption FROM files WHERE key=?", key)

    def save_file(self, key: str, kind: str, file_id: str, caption: str) -> None:
        self._run("INSERT OR REPLACE INTO files VALUES (?,?,?,?)", key, kind, file_id, caption)

    def forget_file(self, key: str) -> None:
        self._run("DELETE FROM files WHERE key=?", key)
