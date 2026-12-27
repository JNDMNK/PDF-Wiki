"""SQLite-Datenbank mit Schema-Updates und automatischer Sicherung davor."""

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

log = logging.getLogger("app.db")

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


class DatabaseError(RuntimeError):
    """Die Datenbank kann nicht sicher verwendet werden. Die App startet dann nicht."""


@contextmanager
def connect(path: Path) -> Iterator[sqlite3.Connection]:
    # Eine Anfrage wird nacheinander in verschiedenen Threads bearbeitet, nie gleichzeitig.
    with closing(
        sqlite3.connect(path, timeout=30, autocommit=True, check_same_thread=False)
    ) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.row_factory = sqlite3.Row
        yield connection


@contextmanager
def transaction(connection: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Alles oder nichts. Sperrt sofort für Schreibzugriffe."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")


TAG_COLORS = ["#2f6fb2", "#b5562f", "#2f8a57", "#8a4fb0", "#a8791a", "#b03d66", "#1f8a8a"]


def ensure_tag(connection: sqlite3.Connection, name: str) -> None:
    """Legt ein Tag an, falls es noch keines mit diesem Namen gibt."""
    count = connection.execute("SELECT count(*) FROM tags").fetchone()[0]
    connection.execute(
        "INSERT INTO tags (name, color) VALUES (?, ?) ON CONFLICT DO NOTHING",
        (name, TAG_COLORS[count % len(TAG_COLORS)]),
    )


def load_migrations(directory: Path = MIGRATIONS_DIR) -> list[tuple[int, str]]:
    """Liest Dateien wie 0001_name.sql. Die Nummern müssen lückenlos ab 1 sein."""
    migrations = [
        (int(path.name.split("_", 1)[0]), path.read_text(encoding="utf-8"))
        for path in sorted(directory.glob("*.sql"))
    ]
    if [number for number, _ in migrations] != list(range(1, len(migrations) + 1)):
        raise DatabaseError("Die Nummern der Datenbank-Updates sind nicht lückenlos")
    return migrations


def schema_version(connection: sqlite3.Connection) -> int:
    return connection.execute("PRAGMA user_version").fetchone()[0]


def backup(connection: sqlite3.Connection, target: Path) -> None:
    """Sichert die laufende Datenbank und prüft die Sicherung."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    partial.unlink(missing_ok=True)
    try:
        with closing(sqlite3.connect(partial)) as copy:
            connection.backup(copy)
            result = copy.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise DatabaseError(f"Die Sicherung ist beschädigt: {result}")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def migrate(database: Path, backup_dir: Path, directory: Path = MIGRATIONS_DIR) -> None:
    """Bringt die Datenbank auf den neuesten Stand: alles oder nichts."""
    migrations = load_migrations(directory)
    latest = len(migrations)
    database.parent.mkdir(parents=True, exist_ok=True)

    with connect(database) as connection:
        current = schema_version(connection)
        if current > latest:
            raise DatabaseError(
                f"Die Datenbank (Stand {current}) stammt von einer neueren Version der App "
                f"(diese kennt Stand {latest}). Bitte die neuere Version starten oder eine "
                "Sicherung wiederherstellen."
            )
        connection.execute("PRAGMA journal_mode = WAL")
        if current == latest:
            return

        if current > 0:
            stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
            target = backup_dir / f"vor-update-stand{current}-{stamp}.sqlite3"
            try:
                backup(connection, target)
            except (OSError, sqlite3.Error) as error:
                raise DatabaseError(f"Sicherung vor dem Update fehlgeschlagen: {error}") from error
            log.info("Sicherung vor dem Update angelegt: %s", target)

        steps = "\n".join(sql for _, sql in migrations[current:])
        try:
            connection.executescript(
                f"BEGIN IMMEDIATE;\n{steps}\n;PRAGMA user_version = {latest};\nCOMMIT;"
            )
        except sqlite3.Error as error:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise DatabaseError(f"Datenbank-Update fehlgeschlagen: {error}") from error
        log.info("Datenbank von Stand %s auf %s gebracht", current, latest)
