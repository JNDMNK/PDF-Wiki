"""Gemeinsames für alle Adressen: Datenbank, angemeldeter Benutzer, Rollen, Cookies."""

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response

from . import accounts, db
from .config import Settings


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_connection(request: Request) -> Iterator[sqlite3.Connection]:
    with db.connect(request.app.state.settings.database_path) as connection:
        yield connection


SettingsDep = Annotated[Settings, Depends(get_settings)]
Connection = Annotated[sqlite3.Connection, Depends(get_connection, scope="function")]


def client_ip(request: Request) -> str:
    # Hinter einem vertrauenswürdigen Proxy trägt uvicorn hier die echte Adresse ein.
    return request.client.host if request.client else "unbekannt"


def cookie_name(settings: Settings, name: str) -> str:
    return f"__Host-{name}" if settings.secure_cookies else name


def set_cookie(response: Response, settings: Settings, name: str, value: str, max_age: int):
    response.set_cookie(
        cookie_name(settings, name),
        value,
        max_age=max_age,
        path="/",
        httponly=True,
        secure=settings.secure_cookies,
        samesite="strict",
    )


def delete_cookie(response: Response, settings: Settings, name: str):
    response.delete_cookie(
        cookie_name(settings, name),
        path="/",
        httponly=True,
        secure=settings.secure_cookies,
        samesite="strict",
    )


def read_cookie(request: Request, settings: Settings, name: str) -> str | None:
    return request.cookies.get(cookie_name(settings, name))


def optional_user(
    request: Request, settings: SettingsDep, connection: Connection
) -> sqlite3.Row | None:
    token = read_cookie(request, settings, "session")
    return accounts.find_session(connection, token) if token else None


def require_user(user: Annotated[sqlite3.Row | None, Depends(optional_user)]) -> sqlite3.Row:
    if user is None:
        raise HTTPException(401, "Bitte melde dich an.")
    return user


User = Annotated[sqlite3.Row, Depends(require_user)]


def require_admin(user: User) -> sqlite3.Row:
    if user["role"] != "admin":
        raise HTTPException(403, "Dafür brauchst du die Rolle Admin.")
    return user


Admin = Annotated[sqlite3.Row, Depends(require_admin)]


def require_editor(user: User) -> sqlite3.Row:
    if user["role"] not in ("admin", "editor"):
        raise HTTPException(403, "Dafür brauchst du die Rolle Bearbeiter.")
    return user


Editor = Annotated[sqlite3.Row, Depends(require_editor)]
