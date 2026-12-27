"""Sicherungen und Systemübersicht. Nur für Admins."""

import platform
import shutil
import sqlite3
import subprocess
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import accounts, backups, project
from ..web import Admin, Connection, SettingsDep, client_ip, require_admin

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])

STARTED = time.time()


class Plan(BaseModel):
    interval: Literal["off", "daily", "weekly"]
    keep: int = Field(ge=1, le=60)


def _size(folder) -> int:
    total = 0
    for path in folder.rglob("*"):
        try:
            total += path.stat().st_size if path.is_file() else 0
        except FileNotFoundError:
            pass
    return total


def _languages() -> list[str]:
    try:
        result = subprocess.run(
            ["tesseract", "--list-langs"], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [line for line in result.stdout.splitlines() if line and " " not in line]


@router.get("/status")
def status(request: Request, settings: SettingsDep, connection: Connection):
    def count(query: str, *values) -> int:
        return connection.execute(query, values).fetchone()[0]

    disk = shutil.disk_usage(settings.data_dir)
    failed = connection.execute(
        "SELECT d.id, d.title, v.error FROM versions v JOIN documents d ON d.id = v.document_id"
        " WHERE v.status = 'error' AND d.deleted_at IS NULL ORDER BY d.title"
    )
    saved = backups.listing(settings)
    return {
        "version": project.version(),
        "uptime": int(time.time() - STARTED),
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "ocr_languages": _languages(),
        "app_url": settings.app_url,
        "trusted_proxies": settings.trusted_proxies,
        "max_upload_mb": settings.max_upload_mb,
        "timezone": time.tzname[time.localtime().tm_isdst > 0],
        # So kommt diese Anfrage an: zum Prüfen der Einstellungen am Reverse Proxy.
        "client_ip": client_ip(request),
        "counts": {
            "documents": count("SELECT count(*) FROM documents WHERE deleted_at IS NULL"),
            "pages": count("SELECT count(*) FROM pages"),
            "articles": count("SELECT count(*) FROM articles WHERE deleted_at IS NULL"),
            "notes": count("SELECT count(*) FROM notes"),
            "users": count("SELECT count(*) FROM users WHERE active = 1"),
            "sessions": count(
                "SELECT count(*) FROM sessions WHERE created_at >= ? AND last_seen_at >= ?",
                accounts.now() - accounts.SESSION_MAX_AGE,
                accounts.now() - accounts.SESSION_IDLE,
            ),
        },
        "queue": {
            "waiting": count("SELECT count(*) FROM versions WHERE status = 'waiting'"),
            "processing": count("SELECT count(*) FROM versions WHERE status = 'processing'"),
            "failed": [dict(row) for row in failed],
        },
        "storage": {
            "database": _size(settings.database_path.parent),
            "files": _size(settings.data_dir / "files") + _size(settings.data_dir / "assets"),
            "derived": _size(settings.data_dir / "derived"),
            "backups": _size(settings.backup_dir),
            "free": disk.free,
            "total": disk.total,
        },
        "last_backup": saved[0]["created_at"] if saved else None,
    }


@router.get("/backups")
def list_backups(settings: SettingsDep, connection: Connection):
    marker = backups.pending_marker(settings)
    return {
        "backups": backups.listing(settings),
        "interval": backups.read_setting(connection, "backup_interval"),
        "keep": int(backups.read_setting(connection, "backup_keep")),
        "pending_restore": marker.read_text(encoding="utf-8") if marker.is_file() else None,
    }


@router.put("/backups/plan")
def save_plan(body: Plan, connection: Connection):
    backups.write_setting(connection, "backup_interval", body.interval)
    backups.write_setting(connection, "backup_keep", str(body.keep))
    return {"ok": True}


@router.post("/backups")
def create_backup(admin: Admin, request: Request, settings: SettingsDep, connection: Connection):
    try:
        path = backups.create(settings)
    except OSError as error:
        raise HTTPException(
            507, f"Die Sicherung ist fehlgeschlagen: {error.strerror}. Ist der Speicher voll?"
        ) from None
    accounts.audit(
        connection, admin["username"], "Sicherung angelegt", path.name, client_ip(request)
    )
    return {"name": path.name}


def _existing(settings, name: str):
    try:
        return backups.path_of(settings, name)
    except backups.BackupError as error:
        raise HTTPException(404, str(error)) from None


@router.get("/backups/{name}")
def download_backup(
    name: str, admin: Admin, request: Request, settings: SettingsDep, connection: Connection
):
    path = _existing(settings, name)
    accounts.audit(
        connection, admin["username"], "Sicherung heruntergeladen", name, client_ip(request)
    )
    return FileResponse(path, filename=name, media_type="application/x-tar")


@router.delete("/backups/{name}")
def delete_backup(
    name: str, admin: Admin, request: Request, settings: SettingsDep, connection: Connection
):
    _existing(settings, name).unlink()
    accounts.audit(connection, admin["username"], "Sicherung gelöscht", name, client_ip(request))
    return {"ok": True}


@router.post("/backups/{name}/restore")
def restore_backup(
    name: str, admin: Admin, request: Request, settings: SettingsDep, connection: Connection
):
    _existing(settings, name)
    try:
        backups.request_restore(settings, name)
    except backups.BackupError as error:
        raise HTTPException(409, str(error)) from None
    accounts.audit(
        connection, admin["username"], "Wiederherstellung vorgemerkt", name, client_ip(request)
    )
    return {"ok": True}


@router.delete("/restore")
def cancel_restore(settings: SettingsDep):
    backups.pending_marker(settings).unlink(missing_ok=True)
    return {"ok": True}
