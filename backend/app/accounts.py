"""Sitzungen, Zwischenschritte, Links und Protokoll."""

import json
import sqlite3
import time

from . import security
from .config import Settings

SESSION_MAX_AGE = 30 * 86400
SESSION_IDLE = 7 * 86400
FLOW_MAX_AGE = 300
RECOVERY_CODES = 10


def now() -> int:
    return int(time.time())


def audit(connection: sqlite3.Connection, actor: str, action: str, detail: str, ip: str) -> None:
    connection.execute(
        "INSERT INTO audit_log (at, actor, action, detail, ip) VALUES (?, ?, ?, ?, ?)",
        (now(), actor[:64], action, detail[:300], ip),
    )


# --- Sitzungen ---


def create_session(connection, user_id: int, ip: str, user_agent: str) -> str:
    token = security.new_token()
    connection.execute(
        "DELETE FROM sessions WHERE created_at < ? OR last_seen_at < ?",
        (now() - SESSION_MAX_AGE, now() - SESSION_IDLE),
    )
    connection.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, last_seen_at, ip, user_agent)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (security.digest(token), user_id, now(), now(), ip, user_agent[:300]),
    )
    return token


def find_session(connection, token: str) -> sqlite3.Row | None:
    row = connection.execute(
        "SELECT s.id AS session_id, s.last_seen_at, u.id AS id, u.username, u.role"
        " FROM sessions s JOIN users u ON u.id = s.user_id"
        " WHERE s.token_hash = ? AND u.active = 1 AND s.created_at >= ? AND s.last_seen_at >= ?",
        (security.digest(token), now() - SESSION_MAX_AGE, now() - SESSION_IDLE),
    ).fetchone()
    if row and row["last_seen_at"] < now() - 60:
        connection.execute(
            "UPDATE sessions SET last_seen_at = ? WHERE id = ?", (now(), row["session_id"])
        )
    return row


# --- Zwischenschritte (nur einmal verwendbar) ---


def create_flow(connection, kind: str, data: dict) -> str:
    token = security.new_token()
    connection.execute("DELETE FROM flows WHERE expires_at < ?", (now(),))
    connection.execute(
        "INSERT INTO flows (token_hash, kind, data, expires_at) VALUES (?, ?, ?, ?)",
        (security.digest(token), kind, json.dumps(data), now() + FLOW_MAX_AGE),
    )
    return token


def get_flow(connection, token: str | None, kind: str) -> dict | None:
    row = connection.execute(
        "SELECT data FROM flows WHERE token_hash = ? AND kind = ? AND expires_at >= ?",
        (security.digest(token or ""), kind, now()),
    ).fetchone()
    return json.loads(row["data"]) if row else None


def take_flow(connection, token: str | None, kind: str) -> dict | None:
    data = get_flow(connection, token, kind)
    if data is not None:
        connection.execute("DELETE FROM flows WHERE token_hash = ?", (security.digest(token),))
    return data


# --- Einladungen und Zurücksetzen ---


def create_link(
    connection,
    settings: Settings,
    kind: str,
    hours: int,
    *,
    role: str | None = None,
    user_id: int | None = None,
    note: str = "",
) -> str:
    token = security.new_token()
    connection.execute(
        "INSERT INTO links (token_hash, kind, role, user_id, note, created_at, expires_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (security.digest(token), kind, role, user_id, note[:100], now(), now() + hours * 3600),
    )
    path = "einladung" if kind == "invite" else "zuruecksetzen"
    # Der Teil nach # wird nicht an Server geschickt und landet so in keinem Proxy-Protokoll.
    return f"{settings.app_url}/{path}#{token}"


def find_link(connection, token: str, kind: str) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT l.*, u.username FROM links l LEFT JOIN users u ON u.id = l.user_id"
        " WHERE l.token_hash = ? AND l.kind = ? AND l.used_at IS NULL AND l.expires_at >= ?",
        (security.digest(token), kind, now()),
    ).fetchone()


def reset_credentials(connection, settings: Settings, user_id: int, hours: int = 24) -> str:
    """Entfernt Passkeys, Codes und Sitzungen und erzeugt einen Link zum Neu-Einrichten."""
    for table in ("passkeys", "recovery_codes", "sessions"):
        connection.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
    connection.execute("DELETE FROM links WHERE user_id = ? AND kind = 'reset'", (user_id,))
    return create_link(connection, settings, "reset", hours, user_id=user_id)


def new_recovery_codes(connection, user_id: int) -> list[str]:
    codes = [security.new_code(3) for _ in range(RECOVERY_CODES)]
    connection.execute("DELETE FROM recovery_codes WHERE user_id = ?", (user_id,))
    connection.executemany(
        "INSERT INTO recovery_codes (user_id, code_hash) VALUES (?, ?)",
        [(user_id, security.digest(security.normalize_code(code))) for code in codes],
    )
    return codes
