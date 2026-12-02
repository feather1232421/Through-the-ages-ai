"""Small persistent account store for the friends-only lobby."""

from hashlib import scrypt, sha256
from contextlib import contextmanager
from pathlib import Path
from secrets import compare_digest, token_bytes, token_urlsafe
import sqlite3
import time


ONLINE_SECONDS = 60
MAX_ONLINE = 10


class AccountStore:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS sessions (
                user_id INTEGER PRIMARY KEY REFERENCES users(id),
                token_hash TEXT NOT NULL UNIQUE, last_seen REAL NOT NULL)""")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _password_hash(password: str, salt: bytes | None = None) -> str:
        salt = salt or token_bytes(16)
        value = scrypt(password.encode("utf-8"), salt=salt, n=2**15, r=8, p=3,
                       maxmem=128 * 1024 * 1024)
        return f"scrypt:32768:8:3:{salt.hex()}:{value.hex()}"

    @classmethod
    def _verify(cls, password: str, encoded: str) -> bool:
        try:
            method, n, r, p, salt, expected = encoded.split(":")
            if (method, n, r, p) != ("scrypt", "32768", "8", "3"):
                return False
            actual = cls._password_hash(password, bytes.fromhex(salt)).split(":")[-1]
            return compare_digest(actual, expected)
        except (ValueError, TypeError):
            return False

    def _create_session(self, db: sqlite3.Connection, user_id: int) -> str | None:
        now = time.time()
        db.execute("DELETE FROM sessions WHERE last_seen < ?", (now - ONLINE_SECONDS,))
        already_online = db.execute(
            "SELECT 1 FROM sessions WHERE user_id = ?", (user_id,)
        ).fetchone() is not None
        if not already_online and db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] >= MAX_ONLINE:
            return None
        token = token_urlsafe(32)
        db.execute("""INSERT INTO sessions(user_id, token_hash, last_seen)
            VALUES (?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET
            token_hash = excluded.token_hash, last_seen = excluded.last_seen""",
                   (user_id, sha256(token.encode()).hexdigest(), now))
        return token

    def register(self, username: str, password: str) -> tuple[int, str] | None:
        with self.connect() as db:
            if db.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                raise ValueError("username already exists")
            now = time.time()
            db.execute("DELETE FROM sessions WHERE last_seen < ?", (now - ONLINE_SECONDS,))
            if db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] >= MAX_ONLINE:
                return None
            password_hash = self._password_hash(password)
            user_id = db.execute(
                "INSERT INTO users(username, password_hash) VALUES (?, ?)",
                (username, password_hash),
            ).lastrowid
            token = self._create_session(db, user_id)
            return (user_id, token) if token else None

    def login(self, username: str, password: str) -> tuple[int, str] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT id, password_hash FROM users WHERE username = ?", (username,)
            ).fetchone()
            if row is None or not self._verify(password, row["password_hash"]):
                raise ValueError("invalid username or password")
            token = self._create_session(db, row["id"])
            return (row["id"], token) if token else None

    def authenticate(self, token: str, *, touch: bool = True) -> sqlite3.Row | None:
        now = time.time()
        with self.connect() as db:
            row = db.execute("""SELECT users.id, users.username FROM sessions
                JOIN users ON users.id = sessions.user_id
                WHERE sessions.token_hash = ? AND sessions.last_seen >= ?""",
                (sha256(token.encode()).hexdigest(), now - ONLINE_SECONDS),
            ).fetchone()
            if row and touch:
                db.execute("UPDATE sessions SET last_seen = ? WHERE user_id = ?", (now, row["id"]))
            return row

    def logout(self, token: str) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?",
                       (sha256(token.encode()).hexdigest(),))

    def online_users(self) -> list[dict]:
        with self.connect() as db:
            return [dict(row) for row in db.execute("""SELECT users.id, users.username
                FROM sessions JOIN users ON users.id = sessions.user_id
                WHERE sessions.last_seen >= ? ORDER BY users.username""",
                (time.time() - ONLINE_SECONDS,))]
