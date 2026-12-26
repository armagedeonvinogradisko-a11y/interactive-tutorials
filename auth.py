"""SQLite-backed accounts and progress storage for the tutorial app."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from pathlib import Path

DB_PATH = os.environ.get("APP_DB_PATH", str(Path(__file__).with_name("data") / "app.db"))
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(ValueError):
    pass


def _connect() -> sqlite3.Connection:
    path = Path(DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with _connect() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS progress (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                domain TEXT NOT NULL,
                language TEXT NOT NULL,
                chapter TEXT NOT NULL,
                completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, domain, language, chapter)
            );
            """
        )


def _password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    iterations = 210_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return (
        "pbkdf2_sha256$"
        + str(iterations)
        + "$"
        + salt.hex()
        + "$"
        + digest.hex()
    )


def _password_matches(password: str, encoded: str) -> bool:
    try:
        algorithm, raw_iterations, salt_hex, digest_hex = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(raw_iterations)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (TypeError, ValueError):
        return False


def _validate_credentials(email: str, password: str) -> tuple[str, str]:
    email = email.strip().lower()
    if not EMAIL_PATTERN.fullmatch(email):
        raise AuthError("Введите корректный e-mail.")
    if len(password) < 8:
        raise AuthError("Пароль должен содержать минимум 8 символов.")
    if len(password) > 256:
        raise AuthError("Пароль слишком длинный.")
    return email, password


def _public_user(row: sqlite3.Row) -> dict[str, object]:
    return {"id": row["id"], "email": row["email"]}


def create_user(email: str, password: str) -> dict[str, object]:
    email, password = _validate_credentials(email, password)
    with _connect() as connection:
        try:
            cursor = connection.execute(
                "INSERT INTO users (email, password_hash) VALUES (?, ?)",
                (email, _password_hash(password)),
            )
        except sqlite3.IntegrityError as error:
            raise AuthError("Аккаунт с таким e-mail уже существует.") from error
        row = connection.execute(
            "SELECT id, email FROM users WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return _public_user(row)


def authenticate(email: str, password: str) -> dict[str, object] | None:
    email = email.strip().lower()
    with _connect() as connection:
        row = connection.execute(
            "SELECT id, email, password_hash FROM users WHERE email = ?",
            (email,),
        ).fetchone()
    if not row or not _password_matches(password, row["password_hash"]):
        return None
    return _public_user(row)


def mark_completed(user_id: int, domain: str, language: str, chapter: str) -> None:
    with _connect() as connection:
        connection.execute(
            """
            INSERT OR IGNORE INTO progress (user_id, domain, language, chapter)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, domain, language, chapter),
        )


def get_progress(user_id: int, domain: str) -> list[dict[str, str]]:
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT language, chapter, completed_at
            FROM progress
            WHERE user_id = ? AND domain = ?
            ORDER BY completed_at DESC, chapter
            """,
            (user_id, domain),
        ).fetchall()
    return [dict(row) for row in rows]
