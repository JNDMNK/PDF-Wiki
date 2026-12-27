"""Das eigene Konto: Passkeys, Passwort, Codes, Sitzungen."""

import logging

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from webauthn.helpers.exceptions import WebAuthnException

from .. import accounts, db, passkeys, project, security
from ..web import Connection, SettingsDep, User, client_ip, read_cookie, set_cookie
from .auth import Finish, Password

log = logging.getLogger("app.account")
router = APIRouter(prefix="/api/account")


class Name(BaseModel):
    name: str = Field(min_length=1, max_length=50)


class CurrentPassword(BaseModel):
    password: str = Field(max_length=200)


class PasswordChange(CurrentPassword):
    new_password: Password


def _confirm_password(request: Request, connection, user, password: str) -> None:
    """Für heikle Änderungen reicht eine offene Sitzung allein nicht."""
    key = f"confirm:{user['id']}"
    if request.app.state.limiter.blocked_for({key: 5}):
        raise HTTPException(429, "Zu viele Versuche. Bitte warte ein paar Minuten.")
    row = connection.execute(
        "SELECT password_hash FROM users WHERE id = ?", (user["id"],)
    ).fetchone()
    if not security.verify_password(row["password_hash"], password):
        request.app.state.limiter.fail(key)
        raise HTTPException(403, "Das Passwort ist falsch.")


@router.get("")
def overview(user: User, connection: Connection):
    keys = connection.execute(
        "SELECT id, name, created_at, last_used_at FROM passkeys WHERE user_id = ? ORDER BY id",
        (user["id"],),
    ).fetchall()
    sessions = connection.execute(
        "SELECT id, created_at, last_seen_at, ip, user_agent FROM sessions"
        " WHERE user_id = ? ORDER BY last_seen_at DESC",
        (user["id"],),
    ).fetchall()
    codes = connection.execute(
        "SELECT count(*) FROM recovery_codes WHERE user_id = ?", (user["id"],)
    ).fetchone()[0]
    return {
        "passkeys": [dict(row) for row in keys],
        "sessions": [{**dict(row), "current": row["id"] == user["session_id"]} for row in sessions],
        "recovery_codes": codes,
    }


@router.post("/passkeys/start")
def add_passkey_start(
    body: CurrentPassword,
    user: User,
    request: Request,
    response: Response,
    settings: SettingsDep,
    connection: Connection,
):
    _confirm_password(request, connection, user, body.password)
    handle = connection.execute("SELECT handle FROM users WHERE id = ?", (user["id"],)).fetchone()
    existing = [
        row["credential_id"]
        for row in connection.execute(
            "SELECT credential_id FROM passkeys WHERE user_id = ?", (user["id"],)
        )
    ]
    options, challenge = passkeys.registration_options(
        settings, project.app_info()["title"], user["username"], handle["handle"], existing
    )
    token = accounts.create_flow(connection, "add", {"user_id": user["id"], "challenge": challenge})
    set_cookie(response, settings, "flow", token, accounts.FLOW_MAX_AGE)
    return options


@router.post("/passkeys/finish")
def add_passkey_finish(
    body: Finish,
    user: User,
    request: Request,
    settings: SettingsDep,
    connection: Connection,
):
    data = accounts.take_flow(connection, read_cookie(request, settings, "flow"), "add")
    if data is None or data["user_id"] != user["id"]:
        raise HTTPException(400, "Die Zeit ist abgelaufen. Bitte beginne von vorn.")
    try:
        verified = passkeys.verify_registration(settings, body.credential, data["challenge"])
    except (WebAuthnException, ValueError, KeyError) as error:
        log.info("Passkey abgelehnt: %s", error)
        raise HTTPException(400, "Der Passkey konnte nicht geprüft werden.") from None
    if connection.execute(
        "SELECT 1 FROM passkeys WHERE credential_id = ?", (verified.credential_id,)
    ).fetchone():
        raise HTTPException(409, "Dieser Passkey ist schon angelegt.")
    connection.execute(
        "INSERT INTO passkeys (user_id, name, credential_id, public_key, sign_count, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (
            user["id"],
            body.passkey_name,
            verified.credential_id,
            verified.credential_public_key,
            verified.sign_count,
            accounts.now(),
        ),
    )
    accounts.audit(
        connection, user["username"], "Passkey angelegt", body.passkey_name, client_ip(request)
    )
    return {"ok": True}


@router.patch("/passkeys/{passkey_id}")
def rename_passkey(passkey_id: int, body: Name, user: User, connection: Connection):
    changed = connection.execute(
        "UPDATE passkeys SET name = ? WHERE id = ? AND user_id = ?",
        (body.name, passkey_id, user["id"]),
    )
    if changed.rowcount != 1:
        raise HTTPException(404, "Diesen Passkey gibt es nicht.")
    return {"ok": True}


@router.delete("/passkeys/{passkey_id}")
def delete_passkey(passkey_id: int, user: User, request: Request, connection: Connection):
    with db.transaction(connection):
        key = connection.execute(
            "SELECT name FROM passkeys WHERE id = ? AND user_id = ?", (passkey_id, user["id"])
        ).fetchone()
        if key is None:
            raise HTTPException(404, "Diesen Passkey gibt es nicht.")
        count = connection.execute(
            "SELECT count(*) FROM passkeys WHERE user_id = ?", (user["id"],)
        ).fetchone()[0]
        if count <= 1:
            raise HTTPException(409, "Der letzte Passkey kann nicht gelöscht werden.")
        connection.execute("DELETE FROM passkeys WHERE id = ?", (passkey_id,))
        accounts.audit(
            connection, user["username"], "Passkey gelöscht", key["name"], client_ip(request)
        )
    return {"ok": True}


@router.post("/recovery-codes")
def recovery_codes(body: CurrentPassword, user: User, request: Request, connection: Connection):
    _confirm_password(request, connection, user, body.password)
    with db.transaction(connection):
        codes = accounts.new_recovery_codes(connection, user["id"])
        accounts.audit(
            connection,
            user["username"],
            "Neue Wiederherstellungscodes",
            "",
            client_ip(request),
        )
    return {"recovery_codes": codes}


@router.post("/password")
def change_password(body: PasswordChange, user: User, request: Request, connection: Connection):
    _confirm_password(request, connection, user, body.password)
    with db.transaction(connection):
        connection.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (security.hash_password(body.new_password), user["id"]),
        )
        connection.execute(
            "DELETE FROM sessions WHERE user_id = ? AND id != ?", (user["id"], user["session_id"])
        )
        accounts.audit(connection, user["username"], "Passwort geändert", "", client_ip(request))
    return {"ok": True}


@router.delete("/sessions/{session_id}")
def end_session(session_id: int, user: User, connection: Connection):
    removed = connection.execute(
        "DELETE FROM sessions WHERE id = ? AND user_id = ?", (session_id, user["id"])
    )
    if removed.rowcount != 1:
        raise HTTPException(404, "Diese Sitzung gibt es nicht.")
    return {"ok": True}
