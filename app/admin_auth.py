from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3


_PASSWORD_KEY = "admin_password_hash"
_ITERATIONS = 240_000


def _digest(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _ITERATIONS
    ).hex()


def has_admin_password(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT 1 FROM meta WHERE key=?", (_PASSWORD_KEY,)).fetchone()
    return row is not None


def set_admin_password(conn: sqlite3.Connection, password: str) -> None:
    if len(password) < 8:
        raise ValueError("The admin password must contain at least 8 characters.")
    salt = secrets.token_bytes(16)
    value = f"{_ITERATIONS}${salt.hex()}${_digest(password, salt)}"
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (_PASSWORD_KEY, value),
    )


def verify_admin_password(conn: sqlite3.Connection, password: str) -> bool:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (_PASSWORD_KEY,)).fetchone()
    if not row:
        return False
    try:
        iterations_text, salt_hex, expected = row[0].split("$", 2)
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations_text),
        ).hex()
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)
