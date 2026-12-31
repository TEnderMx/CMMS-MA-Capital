from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3


_PASSWORD_KEY = "admin_password_hash"
_ITERATIONS = 240_000
_PPM_ITERATIONS = 240_000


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


def _password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PPM_ITERATIONS).hex()
    return f"{_PPM_ITERATIONS}${salt.hex()}${digest}"


def _verify_password(password_hash: str, password: str) -> bool:
    try:
        iterations_text, salt_hex, expected = password_hash.split("$", 2)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations_text)
        ).hex()
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def add_ppm_user(conn: sqlite3.Connection, username: str, password: str) -> None:
    username = username.strip()
    if not username or len(username) > 80:
        raise ValueError("Enter a username (up to 80 characters).")
    if len(password) < 8:
        raise ValueError("The PPM user password must contain at least 8 characters.")
    conn.execute(
        "INSERT INTO ppm_users(username, password_hash) VALUES(?, ?)",
        (username, _password_hash(password)),
    )


def list_ppm_users(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, username, active, created_at FROM ppm_users ORDER BY username COLLATE NOCASE"
    ).fetchall()


def deactivate_ppm_user(conn: sqlite3.Connection, user_id: int) -> None:
    conn.execute("UPDATE ppm_users SET active=0 WHERE id=?", (user_id,))


def verify_ppm_user(conn: sqlite3.Connection, username: str, password: str) -> str | None:
    row = conn.execute(
        "SELECT username, password_hash FROM ppm_users WHERE username=? COLLATE NOCASE AND active=1",
        (username.strip(),),
    ).fetchone()
    if row and _verify_password(row["password_hash"], password):
        return str(row["username"])
    return None
