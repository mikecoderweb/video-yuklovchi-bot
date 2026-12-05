"""SQLite: yuborilgan fayllar keshi (file_id) va statistika."""
import sqlite3
from pathlib import Path


class Storage:
    def __init__(self, path: Path | str):
        self.db = sqlite3.connect(path)
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS files (
                key TEXT PRIMARY KEY, kind TEXT NOT NULL, file_id TEXT NOT NULL, caption TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS stats (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
            """
        )

    def add_user(self, user_id: int) -> None:
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO users VALUES (?)", (user_id,))

    def get_file(self, key: str) -> tuple[str, str, str] | None:
        return self.db.execute("SELECT kind, file_id, caption FROM files WHERE key=?", (key,)).fetchone()

    def save_file(self, key: str, kind: str, file_id: str, caption: str) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO files VALUES (?,?,?,?)", (key, kind, file_id, caption))

    def forget_file(self, key: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM files WHERE key=?", (key,))

    def count_download(self) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO stats VALUES ('downloads', 1) "
                "ON CONFLICT(name) DO UPDATE SET value = value + 1"
            )

    def stats(self) -> dict:
        one = lambda q: (self.db.execute(q).fetchone() or (0,))[0]
        return {
            "users": one("SELECT COUNT(*) FROM users"),
            "downloads": one("SELECT value FROM stats WHERE name='downloads'"),
            "cached": one("SELECT COUNT(*) FROM files"),
        }
