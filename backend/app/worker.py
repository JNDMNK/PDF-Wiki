"""Arbeitet die wartenden Ausgaben nacheinander ab. Die Warteschlange steht in der Datenbank."""

import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

from . import db
from .config import Settings

log = logging.getLogger("app.worker")


class Worker:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._process: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self.requeue_interrupted()
        if self.settings.worker_enabled:
            self._thread = threading.Thread(target=self._loop, name="worker", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._process and self._process.poll() is None:
            self._process.terminate()
        if self._thread:
            self._thread.join(timeout=15)

    def wake(self) -> None:
        self._wake.set()

    def requeue_interrupted(self) -> None:
        """Nach einem Neustart geht es mit den offenen Aufträgen weiter."""
        with db.connect(self.settings.database_path) as connection:
            connection.execute("UPDATE versions SET status = 'waiting' WHERE status = 'processing'")

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                if self.run_next():
                    continue
            except Exception:
                log.exception("Fehler in der Warteschlange")
            self._wake.wait(timeout=30)

    def run_next(self) -> bool:
        with db.connect(self.settings.database_path) as connection:
            row = connection.execute(
                "UPDATE versions SET status = 'processing' WHERE id = ("
                " SELECT id FROM versions WHERE status = 'waiting' ORDER BY id LIMIT 1)"
                " RETURNING id"
            ).fetchone()
        if row is None:
            return False
        self._process_one(row["id"])
        return True

    def _process_one(self, version_id: int) -> None:
        environment = {
            **os.environ,
            "APP_URL": self.settings.app_url,
            "DATA_DIR": str(self.settings.data_dir),
            "PROCESSING_MEMORY_MB": str(self.settings.processing_memory_mb),
        }
        self._process = subprocess.Popen(
            [sys.executable, "-m", "app.processing", str(version_id)],
            cwd=Path(__file__).parent.parent,
            env=environment,
        )
        message = "Die Verarbeitung wurde unerwartet abgebrochen."
        try:
            self._process.wait(timeout=self.settings.processing_timeout_minutes * 60)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
            message = "Die Verarbeitung hat zu lange gedauert."
        status = "waiting" if self._stop.is_set() else "error"
        with db.connect(self.settings.database_path) as connection:
            # Hat der Prozess selbst ein Ergebnis eingetragen, bleibt es.
            connection.execute(
                "UPDATE versions SET status = ?, error = ? WHERE id = ? AND status = 'processing'",
                (status, message if status == "error" else "", version_id),
            )
