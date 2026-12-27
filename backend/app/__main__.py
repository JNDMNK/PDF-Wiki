"""Startet den Server: python -m app"""

import logging
import sys

import uvicorn
from pydantic import ValidationError

from . import backups, db, project
from .config import Settings
from .main import create_app


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log = logging.getLogger("app")
    try:
        settings = Settings()
    except ValidationError as error:
        for problem in error.errors():
            log.error("Einstellung %s: %s", str(problem["loc"][0]).upper(), problem["msg"])
        return 2

    log.info(
        "%s %s startet, Adresse: %s",
        project.app_info()["title"],
        project.version(),
        settings.app_url,
    )
    try:
        # Vor dem Start, damit ein Fehler den Start sauber abbricht.
        backups.apply_pending(settings)
        db.migrate(settings.database_path, settings.backup_dir)
    except db.DatabaseError as error:
        log.error("Start abgebrochen: %s", error)
        return 1

    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",
        port=settings.port,
        proxy_headers=bool(settings.trusted_proxies),
        forwarded_allow_ips=settings.trusted_proxies,
        server_header=False,
        timeout_graceful_shutdown=20,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
