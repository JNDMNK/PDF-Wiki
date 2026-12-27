"""Einrichtung, Einladung, Anmeldung. Diese Adressen sind ohne Sitzung erreichbar."""

import logging
import secrets
import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from webauthn.helpers.exceptions import WebAuthnException

from .. import accounts, db, passkeys, project, security
from ..config import Settings
from ..web import (
    Connection,
    SettingsDep,
    client_ip,
    delete_cookie,
    optional_user,
    read_cookie,
    set_cookie,
)

log = logging.getLogger("app.auth")
router = APIRouter(prefix="/api/auth")

Username = Annotated[str, Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")]
Password = Annotated[str, Field(min_length=10, max_length=200)]
Token = Annotated[str, Field(max_length=100)]


class SetupStart(BaseModel):
    code: str = Field(max_length=100)
    username: Username
    password: Password


class InviteStart(BaseModel):
    token: Token
    username: Username
    password: Password


class ResetStart(BaseModel):
    token: Token
    password: Password


class LinkInfo(BaseModel):
    token: Token
    kind: Literal["invite", "reset"]


class Finish(BaseModel):
    credential: dict
    passkey_name: str = Field(min_length=1, max_length=50)


class PasswordLogin(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=200)


class PasskeyLogin(BaseModel):
    credential: dict


class RecoveryLogin(BaseModel):
    code: str = Field(max_length=100)


def prepare_setup(settings: Settings) -> str | None:
    """Solange es kein Konto gibt: neuen Einrichtungscode erzeugen und ins Log schreiben."""
    with db.connect(settings.database_path) as connection:
        if connection.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            connection.execute("DELETE FROM settings WHERE key = 'setup_code'")
            return None
        code = security.new_code(4)
        connection.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('setup_code', ?)",
            (security.digest(security.normalize_code(code)),),
        )
    log.warning("Noch kein Konto vorhanden. Einrichtungscode: %s (gilt bis zum Neustart)", code)
    return code


def _guard(request: Request, **limits: int) -> None:
    keys = {key: maximum for key, maximum in limits.items()}
    wait = request.app.state.limiter.blocked_for(keys)
    if wait:
        minutes = (wait + 59) // 60
        raise HTTPException(
            429,
            f"Zu viele Versuche. Bitte warte {minutes} Minute(n).",
            headers={"Retry-After": str(wait)},
        )


def _fail(request: Request, *keys: str) -> None:
    request.app.state.limiter.fail(*keys)


def _flow_response(response, settings, connection, kind: str, data: dict) -> None:
    token = accounts.create_flow(connection, kind, data)
    set_cookie(response, settings, "flow", token, accounts.FLOW_MAX_AGE)


def _start_session(request, response, settings, connection, user_id: int) -> None:
    token = accounts.create_session(
        connection, user_id, client_ip(request), request.headers.get("user-agent", "")
    )
    set_cookie(response, settings, "session", token, accounts.SESSION_MAX_AGE)
    delete_cookie(response, settings, "flow")


@router.get("/state")
def state(
    settings: SettingsDep,
    connection: Connection,
    user: Annotated[sqlite3.Row | None, Depends(optional_user)],
):
    return {
        "title": project.app_info()["title"],
        "app_url": settings.app_url,
        "origin": settings.origin,
        "setup_required": connection.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None,
        "user": {"username": user["username"], "role": user["role"]} if user else None,
    }


# --- Konto einrichten (erster Start, Einladung, Zurücksetzen) ---


def _enroll(response, settings, connection, data: dict, handle: bytes) -> dict:
    options, challenge = passkeys.registration_options(
        settings, project.app_info()["title"], data["username"], handle, []
    )
    data.update(challenge=challenge, handle=handle.hex())
    _flow_response(response, settings, connection, "enroll", data)
    return options


@router.post("/setup/start")
def setup_start(
    body: SetupStart,
    request: Request,
    response: Response,
    settings: SettingsDep,
    connection: Connection,
):
    ip = f"setup:{client_ip(request)}"
    _guard(request, **{ip: 10})
    stored = connection.execute("SELECT value FROM settings WHERE key = 'setup_code'").fetchone()
    given = security.digest(security.normalize_code(body.code))
    has_users = connection.execute("SELECT 1 FROM users LIMIT 1").fetchone()
    if has_users or not stored or not secrets.compare_digest(stored["value"], given):
        _fail(request, ip)
        raise HTTPException(400, "Der Einrichtungscode ist falsch.")
    data = {
        "mode": "setup",
        "username": body.username,
        "password_hash": security.hash_password(body.password),
        "role": "admin",
    }
    return _enroll(response, settings, connection, data, secrets.token_bytes(32))


def _require_link(request: Request, connection, token: str, kind: str) -> sqlite3.Row:
    ip = f"link:{client_ip(request)}"
    _guard(request, **{ip: 20})
    link = accounts.find_link(connection, token, kind)
    if link is None:
        _fail(request, ip)
        raise HTTPException(400, "Dieser Link ist ungültig, abgelaufen oder schon benutzt.")
    return link


@router.post("/link")
def link_info(body: LinkInfo, request: Request, connection: Connection):
    link = _require_link(request, connection, body.token, body.kind)
    return {"username": link["username"]}


def _username_taken(connection, username: str) -> bool:
    return (
        connection.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
        is not None
    )


@router.post("/invite/start")
def invite_start(
    body: InviteStart,
    request: Request,
    response: Response,
    settings: SettingsDep,
    connection: Connection,
):
    link = _require_link(request, connection, body.token, "invite")
    if _username_taken(connection, body.username):
        raise HTTPException(409, "Diesen Benutzernamen gibt es schon.")
    data = {
        "mode": "invite",
        "link_id": link["id"],
        "username": body.username,
        "password_hash": security.hash_password(body.password),
        "role": link["role"],
    }
    return _enroll(response, settings, connection, data, secrets.token_bytes(32))


@router.post("/reset/start")
def reset_start(
    body: ResetStart,
    request: Request,
    response: Response,
    settings: SettingsDep,
    connection: Connection,
):
    link = _require_link(request, connection, body.token, "reset")
    user = connection.execute("SELECT * FROM users WHERE id = ?", (link["user_id"],)).fetchone()
    data = {
        "mode": "reset",
        "link_id": link["id"],
        "user_id": user["id"],
        "username": user["username"],
        "password_hash": security.hash_password(body.password),
    }
    return _enroll(response, settings, connection, data, user["handle"])


@router.post("/enroll/finish")
def enroll_finish(
    body: Finish,
    request: Request,
    response: Response,
    settings: SettingsDep,
    connection: Connection,
):
    flow_token = read_cookie(request, settings, "flow")
    with db.transaction(connection):
        data = accounts.take_flow(connection, flow_token, "enroll")
        if data is None:
            raise HTTPException(400, "Die Zeit ist abgelaufen. Bitte beginne von vorn.")
        try:
            verified = passkeys.verify_registration(settings, body.credential, data["challenge"])
        except (WebAuthnException, ValueError, KeyError) as error:
            log.info("Passkey abgelehnt: %s", error)
            raise HTTPException(400, "Der Passkey konnte nicht geprüft werden.") from None

        if data["mode"] == "setup":
            if connection.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                raise HTTPException(409, "Die Einrichtung ist bereits abgeschlossen.")
        else:
            used = connection.execute(
                "UPDATE links SET used_at = ? WHERE id = ? AND used_at IS NULL AND expires_at >= ?",
                (accounts.now(), data["link_id"], accounts.now()),
            )
            if used.rowcount != 1:
                raise HTTPException(400, "Dieser Link ist abgelaufen oder schon benutzt.")

        if data["mode"] == "reset":
            user_id = data["user_id"]
            connection.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?", (data["password_hash"], user_id)
            )
            connection.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        else:
            if _username_taken(connection, data["username"]):
                raise HTTPException(409, "Diesen Benutzernamen gibt es schon.")
            user_id = connection.execute(
                "INSERT INTO users (username, password_hash, role, handle, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    data["username"],
                    data["password_hash"],
                    data["role"],
                    bytes.fromhex(data["handle"]),
                    accounts.now(),
                ),
            ).lastrowid
        connection.execute(
            "INSERT INTO passkeys (user_id, name, credential_id, public_key, sign_count,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                user_id,
                body.passkey_name,
                verified.credential_id,
                verified.credential_public_key,
                verified.sign_count,
                accounts.now(),
            ),
        )
        codes = accounts.new_recovery_codes(connection, user_id)
        connection.execute("DELETE FROM settings WHERE key = 'setup_code'")
        actions = {
            "setup": "Admin-Konto eingerichtet",
            "invite": "Konto über Einladung angelegt",
            "reset": "Zugang neu eingerichtet",
        }
        accounts.audit(connection, data["username"], actions[data["mode"]], "", client_ip(request))
        _start_session(request, response, settings, connection, user_id)
    return {"recovery_codes": codes}


# --- Anmelden ---


@router.post("/login/password")
def login_password(
    body: PasswordLogin,
    request: Request,
    response: Response,
    settings: SettingsDep,
    connection: Connection,
):
    ip = client_ip(request)
    name = body.username.strip().lower()
    pair, single = f"login:{ip}:{name}", f"login-ip:{ip}"
    _guard(request, **{pair: 5, single: 30})

    user = connection.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()
    valid = security.verify_password(user["password_hash"] if user else None, body.password)
    if not valid or not user["active"]:
        _fail(request, pair, single)
        accounts.audit(connection, name, "Anmeldung fehlgeschlagen", "Passwort", ip)
        raise HTTPException(401, "Benutzername oder Passwort ist falsch.")

    ids = [
        row["credential_id"]
        for row in connection.execute(
            "SELECT credential_id FROM passkeys WHERE user_id = ?", (user["id"],)
        )
    ]
    options, challenge = passkeys.authentication_options(settings, ids)
    _flow_response(
        response, settings, connection, "login", {"user_id": user["id"], "challenge": challenge}
    )
    return options


def _pending_login(request, settings, connection) -> tuple[sqlite3.Row, dict, str, str]:
    """Der zweite Schritt: nur nach richtigem Passwort."""
    token = read_cookie(request, settings, "flow")
    data = accounts.get_flow(connection, token, "login")
    user = (
        data
        and connection.execute(
            "SELECT * FROM users WHERE id = ? AND active = 1", (data["user_id"],)
        ).fetchone()
    )
    if not user:
        raise HTTPException(400, "Die Zeit ist abgelaufen. Bitte gib dein Passwort erneut ein.")
    key = f"second:{client_ip(request)}:{user['id']}"
    _guard(request, **{key: 5})
    return user, data, token, key


@router.post("/login/passkey")
def login_passkey(
    body: PasskeyLogin,
    request: Request,
    response: Response,
    settings: SettingsDep,
    connection: Connection,
):
    user, data, token, key = _pending_login(request, settings, connection)
    # Die Aufgabe gilt nur für einen Versuch.
    if accounts.take_flow(connection, token, "login") is None:
        raise HTTPException(400, "Bitte gib dein Passwort erneut ein.")
    try:
        stored = connection.execute(
            "SELECT * FROM passkeys WHERE user_id = ? AND credential_id = ?",
            (user["id"], passkeys.credential_id(body.credential)),
        ).fetchone()
        if stored is None:
            raise ValueError("unbekannter Passkey")
        verified = passkeys.verify_authentication(
            settings, body.credential, data["challenge"], stored["public_key"], stored["sign_count"]
        )
    except (WebAuthnException, ValueError, KeyError) as error:
        log.info("Passkey abgelehnt: %s", error)
        _fail(request, key)
        accounts.audit(
            connection, user["username"], "Anmeldung fehlgeschlagen", "Passkey", client_ip(request)
        )
        raise HTTPException(401, "Der Passkey wurde nicht angenommen.") from None

    connection.execute(
        "UPDATE passkeys SET sign_count = ?, last_used_at = ? WHERE id = ?",
        (verified.new_sign_count, accounts.now(), stored["id"]),
    )
    request.app.state.limiter.reset(key, f"login:{client_ip(request)}:{user['username'].lower()}")
    accounts.audit(
        connection, user["username"], "Angemeldet", f"Passkey {stored['name']}", client_ip(request)
    )
    _start_session(request, response, settings, connection, user["id"])
    return {"ok": True}


@router.post("/login/recovery")
def login_recovery(
    body: RecoveryLogin,
    request: Request,
    response: Response,
    settings: SettingsDep,
    connection: Connection,
):
    user, _, token, key = _pending_login(request, settings, connection)
    used = connection.execute(
        "DELETE FROM recovery_codes WHERE user_id = ? AND code_hash = ?",
        (user["id"], security.digest(security.normalize_code(body.code))),
    )
    if used.rowcount != 1:
        _fail(request, key)
        accounts.audit(
            connection,
            user["username"],
            "Anmeldung fehlgeschlagen",
            "Wiederherstellungscode",
            client_ip(request),
        )
        raise HTTPException(401, "Dieser Wiederherstellungscode ist nicht gültig.")
    accounts.take_flow(connection, token, "login")
    accounts.audit(
        connection, user["username"], "Angemeldet", "Wiederherstellungscode", client_ip(request)
    )
    _start_session(request, response, settings, connection, user["id"])
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response, settings: SettingsDep, connection: Connection):
    token = read_cookie(request, settings, "session")
    if token:
        connection.execute("DELETE FROM sessions WHERE token_hash = ?", (security.digest(token),))
    delete_cookie(response, settings, "session")
    return {"ok": True}
