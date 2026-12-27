"""Befehle im Container, z. B.: docker exec -it pdf-wiki python -m app.cli reset-admin jan"""

import argparse
import os
import sys

from . import accounts, backups, db
from .config import Settings


def drop_root() -> None:
    """Sonst gehörten neue Datenbankdateien root und die App könnte sie nicht schreiben."""
    if hasattr(os, "getuid") and os.getuid() == 0:
        os.setgroups([])
        os.setgid(int(os.environ.get("PGID", "100")))
        os.setuid(int(os.environ.get("PUID", "99")))


def reset_admin(settings: Settings, username: str) -> int:
    with db.connect(settings.database_path) as connection, db.transaction(connection):
        user = connection.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user is None:
            names = [row["username"] for row in connection.execute("SELECT username FROM users")]
            print(f"Diesen Benutzer gibt es nicht. Vorhanden: {', '.join(names) or 'keiner'}")
            return 1
        connection.execute(
            "UPDATE users SET role = 'admin', active = 1 WHERE id = ?", (user["id"],)
        )
        link = accounts.reset_credentials(connection, settings, user["id"], hours=1)
        accounts.audit(
            connection, "Konsole", "Admin-Zugang zurückgesetzt", user["username"], "Konsole"
        )
    print(f"Öffne diesen Link innerhalb einer Stunde und vergib ein neues Passwort:\n\n{link}\n")
    return 0


def backup(settings: Settings) -> int:
    print(f"Sicherung angelegt: {backups.create(settings)}")
    return 0


def restore(settings: Settings, name: str | None) -> int:
    if not name:
        found = [item["name"] for item in backups.listing(settings)]
        print("Vorhandene Sicherungen:\n" + "\n".join(found or ["keine"]))
        return 0 if found else 1
    try:
        backups.request_restore(settings, name)
    except backups.BackupError as error:
        print(error)
        return 1
    print("Vorgemerkt. Starte jetzt den Container neu, dann wird wiederhergestellt.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    reset = commands.add_parser("reset-admin", help="Ausgesperrten Admin wieder hereinlassen")
    reset.add_argument("username")
    commands.add_parser("backup", help="Sofort eine Sicherung anlegen")
    again = commands.add_parser("restore", help="Sicherung beim nächsten Start wiederherstellen")
    again.add_argument("name", nargs="?", help="Dateiname aus /data/backups")
    arguments = parser.parse_args(argv)
    drop_root()
    settings = Settings()
    if arguments.command == "backup":
        return backup(settings)
    if arguments.command == "restore":
        return restore(settings, arguments.name)
    return reset_admin(settings, arguments.username)


if __name__ == "__main__":
    sys.exit(main())
