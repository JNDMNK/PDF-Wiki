"""Benutzerverwaltung und Protokoll. Nur für Admins."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import accounts, db
from ..web import Admin, Connection, SettingsDep, client_ip, require_admin

# Die Prüfung hängt am ganzen Bereich, damit keine neue Adresse sie vergessen kann.
router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])

Role = Literal["admin", "editor", "reader"]
ROLE_NAMES = {"admin": "Admin", "editor": "Bearbeiter", "reader": "Leser"}


class Invite(BaseModel):
    role: Role
    hours: int = Field(72, ge=1, le=24 * 14)
    note: str = Field("", max_length=100)


class UserChange(BaseModel):
    role: Role | None = None
    active: bool | None = None


def _user(connection, user_id: int):
    user = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        raise HTTPException(404, "Diesen Benutzer gibt es nicht.")
    return user


@router.get("/users")
def users(connection: Connection):
    rows = connection.execute(
        "SELECT u.id, u.username, u.role, u.active, u.created_at,"
        " (SELECT count(*) FROM passkeys p WHERE p.user_id = u.id) AS passkeys"
        " FROM users u ORDER BY u.username"
    )
    return [{**dict(row), "active": bool(row["active"])} for row in rows]


@router.patch("/users/{user_id}")
def change_user(
    user_id: int, body: UserChange, admin: Admin, request: Request, connection: Connection
):
    with db.transaction(connection):
        user = _user(connection, user_id)
        role = body.role or user["role"]
        active = user["active"] if body.active is None else int(body.active)
        if user["role"] == "admin" and user["active"] and (role != "admin" or not active):
            others = connection.execute(
                "SELECT count(*) FROM users WHERE role = 'admin' AND active = 1 AND id != ?",
                (user_id,),
            ).fetchone()[0]
            if not others:
                raise HTTPException(409, "Es muss mindestens ein aktiver Admin bleiben.")
        connection.execute(
            "UPDATE users SET role = ?, active = ? WHERE id = ?", (role, active, user_id)
        )
        if not active:
            connection.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        detail = f"{user['username']}: {ROLE_NAMES[role]}, {'aktiv' if active else 'gesperrt'}"
        accounts.audit(
            connection, admin["username"], "Benutzer geändert", detail, client_ip(request)
        )
    return {"ok": True}


@router.post("/users/{user_id}/reset")
def reset_user(
    user_id: int,
    admin: Admin,
    request: Request,
    settings: SettingsDep,
    connection: Connection,
):
    with db.transaction(connection):
        user = _user(connection, user_id)
        if user_id == admin["id"]:
            raise HTTPException(409, "Dein eigenes Konto verwaltest du unter „Mein Konto“.")
        link = accounts.reset_credentials(connection, settings, user_id)
        accounts.audit(
            connection,
            admin["username"],
            "Passkeys zurückgesetzt",
            user["username"],
            client_ip(request),
        )
    return {"link": link}


@router.get("/invites")
def invites(connection: Connection):
    rows = connection.execute(
        "SELECT id, role, note, created_at, expires_at FROM links"
        " WHERE kind = 'invite' AND used_at IS NULL AND expires_at >= ? ORDER BY id DESC",
        (accounts.now(),),
    )
    return [dict(row) for row in rows]


@router.post("/invites")
def create_invite(
    body: Invite,
    admin: Admin,
    request: Request,
    settings: SettingsDep,
    connection: Connection,
):
    with db.transaction(connection):
        link = accounts.create_link(
            connection, settings, "invite", body.hours, role=body.role, note=body.note
        )
        detail = f"{ROLE_NAMES[body.role]} {body.note}".strip()
        accounts.audit(
            connection, admin["username"], "Einladung erstellt", detail, client_ip(request)
        )
    return {"link": link}


@router.delete("/invites/{invite_id}")
def delete_invite(invite_id: int, admin: Admin, request: Request, connection: Connection):
    removed = connection.execute("DELETE FROM links WHERE id = ? AND kind = 'invite'", (invite_id,))
    if removed.rowcount != 1:
        raise HTTPException(404, "Diese Einladung gibt es nicht.")
    accounts.audit(
        connection, admin["username"], "Einladung gelöscht", str(invite_id), client_ip(request)
    )
    return {"ok": True}


@router.get("/audit")
def audit_log(connection: Connection):
    rows = connection.execute(
        "SELECT id, at, actor, action, detail, ip FROM audit_log ORDER BY id DESC LIMIT 500"
    )
    return [dict(row) for row in rows]
