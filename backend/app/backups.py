"""Sicherung und Wiederherstellung aller Daten in einer .tar-Datei.

Wiederhergestellt wird immer beim Start, bevor die App die Datenbank öffnet. Der bisherige Stand
wird dabei nicht gelöscht, sondern beiseitegelegt.
"""

import io
import json
import logging
import re
import shutil
import sqlite3
import tarfile
import tempfile
import threading
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

from . import db, project
from .config import Settings

log = logging.getLogger("app.backups")

NAME = re.compile(r"(sicherung|auto)-\d{8}-\d{6}(-\d+)?\.tar")
FOLDERS = ("files", "assets", "derived")
INTERVALS = {"off": 0, "daily": 86400, "weekly": 7 * 86400}
DEFAULTS = {"backup_interval": "weekly", "backup_keep": "3"}
_lock = threading.Lock()


class BackupError(RuntimeError):
    pass


def read_setting(connection, name: str) -> str:
    row = connection.execute("SELECT value FROM settings WHERE key = ?", (name,)).fetchone()
    return row["value"] if row else DEFAULTS[name]


def write_setting(connection, name: str, value: str) -> None:
    connection.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?)"
        " ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (name, value),
    )


def path_of(settings: Settings, name: str) -> Path:
    path = settings.backup_dir / name
    if not NAME.fullmatch(name) or not path.is_file():
        raise BackupError("Diese Sicherung gibt es nicht.")
    return path


def listing(settings: Settings) -> list[dict]:
    if not settings.backup_dir.is_dir():
        return []
    found = [
        {"name": path.name, "size": path.stat().st_size, "created_at": int(path.stat().st_mtime)}
        for path in settings.backup_dir.iterdir()
        if NAME.fullmatch(path.name)
    ]
    return sorted(found, key=lambda item: (item["created_at"], item["name"]), reverse=True)


def create(settings: Settings, automatic: bool = False) -> Path:
    """Erst die Datenbank, dann die Dateien: alles, was sie kennt, ist damit dabei."""
    with _lock:
        folder = settings.backup_dir
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        prefix = "auto" if automatic else "sicherung"
        target = folder / f"{prefix}-{stamp}.tar"
        number = 1
        while target.exists():
            number += 1
            target = folder / f"{prefix}-{stamp}-{number}.tar"
        partial = target.with_name(target.name + ".part")
        try:
            with tempfile.TemporaryDirectory(dir=folder) as temporary:
                copy = Path(temporary) / "wiki.sqlite3"
                with db.connect(settings.database_path) as connection:
                    db.backup(connection, copy)
                    schema = db.schema_version(connection)
                manifest = json.dumps(
                    {"version": project.version(), "schema": schema, "created": stamp}
                ).encode()
                with tarfile.open(partial, "w") as archive:
                    info = tarfile.TarInfo("manifest.json")
                    info.size, info.mtime = len(manifest), int(time.time())
                    archive.addfile(info, io.BytesIO(manifest))
                    archive.add(copy, "db/wiki.sqlite3")
                    for name in FOLDERS:
                        for path in sorted((settings.data_dir / name).rglob("*")):
                            try:
                                if path.is_file() and not path.name.endswith(".part"):
                                    archive.add(path, path.relative_to(settings.data_dir))
                            except FileNotFoundError:
                                pass  # inzwischen endgültig gelöscht
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)
        if automatic:
            _rotate(settings)
        log.info("Sicherung angelegt: %s", target.name)
        return target


def _rotate(settings: Settings) -> None:
    with db.connect(settings.database_path) as connection:
        keep = int(read_setting(connection, "backup_keep"))
    automatic = [b for b in listing(settings) if b["name"].startswith("auto-")]
    for old in automatic[keep:]:
        (settings.backup_dir / old["name"]).unlink(missing_ok=True)


def check(path: Path) -> dict:
    """Ist das eine Sicherung, die diese Version lesen kann?"""
    try:
        with tarfile.open(path) as archive:
            manifest = json.load(archive.extractfile("manifest.json"))
            archive.getmember("db/wiki.sqlite3")
            schema = int(manifest["schema"])
    except (OSError, tarfile.TarError, KeyError, ValueError, TypeError) as error:
        raise BackupError("Das ist keine vollständige Sicherung dieser App.") from error
    if schema > len(db.load_migrations()):
        raise BackupError(
            "Die Sicherung stammt von einer neueren Version der App. Bitte erst aktualisieren."
        )
    return manifest


def pending_marker(settings: Settings) -> Path:
    return settings.data_dir / "wiederherstellen.txt"


def request_restore(settings: Settings, name: str) -> None:
    check(path_of(settings, name))
    pending_marker(settings).write_text(name, encoding="utf-8")


def apply_pending(settings: Settings) -> None:
    """Läuft beim Start. Schlägt etwas fehl, bleiben die bisherigen Daten in Benutzung."""
    marker = pending_marker(settings)
    if not marker.is_file():
        return
    try:
        _restore(settings, marker)
    except Exception:
        # Umbenennen, damit die App nicht bei jedem Start wieder daran scheitert.
        marker.replace(marker.with_name("wiederherstellen-fehlgeschlagen.txt"))
        log.exception("Wiederherstellung fehlgeschlagen. Die bisherigen Daten bleiben.")


def _restore(settings: Settings, marker: Path) -> None:
    name = marker.read_text(encoding="utf-8").strip()
    path = path_of(settings, name)
    check(path)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    staging = Path(tempfile.mkdtemp(prefix="wiederherstellung-", dir=settings.data_dir))
    try:
        with tarfile.open(path) as archive:
            members = [
                m
                for m in archive.getmembers()
                if (m.isfile() or m.isdir())
                and (m.name == "db/wiki.sqlite3" or m.name.split("/")[0] in FOLDERS)
            ]
            archive.extractall(staging, members=members, filter="data")
        with closing(sqlite3.connect(staging / "db" / "wiki.sqlite3")) as connection:
            if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("Die Datenbank in der Sicherung ist beschädigt.")
            # Abgemeldete Sitzungen sollen nicht wieder gültig werden.
            connection.execute("DELETE FROM sessions")
            connection.commit()
        aside = settings.data_dir / f"vor-wiederherstellung-{stamp}"
        aside.mkdir()
        for part in ("db", *FOLDERS):
            current = settings.data_dir / part
            if current.exists():
                current.rename(aside / part)
            if (staging / part).exists():
                (staging / part).rename(current)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    marker.unlink()
    log.warning("Sicherung %s wiederhergestellt. Vorheriger Stand: %s", name, aside)


def due(settings: Settings, now: float) -> bool:
    with db.connect(settings.database_path) as connection:
        interval = INTERVALS[read_setting(connection, "backup_interval")]
        # Ohne Benutzer gibt es noch nichts zu sichern.
        if not interval or not connection.execute("SELECT 1 FROM users").fetchone():
            return False
    last = [b["created_at"] for b in listing(settings) if b["name"].startswith("auto-")]
    return not last or now - max(last) >= interval


class Scheduler:
    """Prüft stündlich, ob eine automatische Sicherung fällig ist."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self.settings.worker_enabled:
            self._thread = threading.Thread(target=self._loop, name="backups", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=15)

    def _loop(self) -> None:
        delay = 60
        while not self._stop.wait(delay):
            delay = 3600
            try:
                if due(self.settings, time.time()):
                    create(self.settings, automatic=True)
            except Exception:
                log.exception("Automatische Sicherung fehlgeschlagen")
