"""Verarbeitet eine Ausgabe in einem eigenen Prozess mit Speichergrenze.

Stürzt er an einer defekten Datei ab, läuft die App unbeeindruckt weiter.
"""

import json
import logging
import resource
import shutil
import sys

import pdfplumber
import pypdfium2 as pdfium

from .. import db, search
from ..config import Settings
from . import extract, metadata

MAX_PAGES = 5000
log = logging.getLogger("app.processing")


class Unusable(Exception):
    """Ein Fehler mit einer Meldung, die der Benutzer versteht."""


def open_pdf(path):
    try:
        return pdfium.PdfDocument(path)
    except pdfium.PdfiumError as error:
        if "password" in str(error).lower():
            raise Unusable("Die PDF ist mit einem Kennwort geschützt.") from None
        raise Unusable("Die Datei ist beschädigt und lässt sich nicht öffnen.") from None


def run(settings: Settings, version_id: int) -> None:
    with db.connect(settings.database_path) as connection:
        version = connection.execute(
            "SELECT * FROM versions WHERE id = ?", (version_id,)
        ).fetchone()
        if version is None:
            return
        path = settings.file_path(version["sha256"])
        document = open_pdf(path)
        count = len(document)
        if count == 0:
            raise Unusable("Die PDF enthält keine Seiten.")
        if count > MAX_PAGES:
            raise Unusable(f"Die PDF hat mehr als {MAX_PAGES} Seiten.")

        target = settings.derived_path(version_id)
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        connection.execute("DELETE FROM pages WHERE version_id = ?", (version_id,))
        connection.execute("DELETE FROM search_entries WHERE version_id = ?", (version_id,))
        connection.execute(
            "UPDATE versions SET pages = ?, pages_done = 0 WHERE id = ?", (count, version_id)
        )

        thumbnail = extract.render(document[0], 72)
        thumbnail.thumbnail((360, 510))
        thumbnail.save(target / "thumb.webp", "WEBP", quality=80)

        first_text, first_blocks = "", []
        with pdfplumber.open(path) as plumber:
            for index in range(count):
                try:
                    page = extract.process_page(plumber, document, index, target)
                except MemoryError:
                    raise
                except Exception:
                    log.exception(
                        "Seite %s von Ausgabe %s erscheint nur als Bild", index + 1, version_id
                    )
                    page = extract.picture_page(document, index, target)
                plumber.pages[index].close()  # Zwischenspeicher freigeben
                if index == 0:
                    first_text, first_blocks = page["text"], page["blocks"]
                with db.transaction(connection):
                    connection.execute(
                        "INSERT INTO pages (version_id, number, width, height, text, source,"
                        " unsure, blocks, words) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            version_id,
                            index + 1,
                            page["width"],
                            page["height"],
                            page["text"],
                            page["source"],
                            int(page["unsure"]),
                            json.dumps(page["blocks"], ensure_ascii=False),
                            json.dumps(page["words"], ensure_ascii=False)
                            if page["words"] is not None
                            else None,
                        ),
                    )
                    connection.execute(
                        "UPDATE versions SET pages_done = ? WHERE id = ?", (index + 1, version_id)
                    )
                    search.index_page(
                        connection, version["document_id"], version_id, index + 1, page["text"]
                    )

        with db.transaction(connection):
            connection.execute(
                "UPDATE versions SET status = 'done', error = '',"
                " issue_date = CASE WHEN issue_date = '' THEN ? ELSE issue_date END WHERE id = ?",
                (metadata.issue_date(first_text), version_id),
            )
            connection.execute(
                "UPDATE documents SET title = ?, number = ? WHERE id = ? AND auto_title = 1"
                # Eine ungeprüfte Ausgabe ändert noch nichts am Dokument.
                " AND current_version_id = ?",
                (
                    metadata.title(
                        document.get_metadata_value("Title"), first_blocks, version["filename"]
                    ),
                    metadata.document_number(first_text, version["filename"]),
                    version["document_id"],
                    version_id,
                ),
            )
            search.index_document(connection, version["document_id"])


def fail(settings: Settings, version_id: int, message: str) -> None:
    with db.connect(settings.database_path) as connection:
        connection.execute(
            "UPDATE versions SET status = 'error', error = ? WHERE id = ?", (message, version_id)
        )


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    settings = Settings()
    version_id = int(sys.argv[1])
    limit = settings.processing_memory_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    try:
        run(settings, version_id)
    except Unusable as error:
        fail(settings, version_id, str(error))
    except MemoryError:
        fail(settings, version_id, "Die Verarbeitung braucht mehr Speicher als erlaubt.")
    except Exception:
        log.exception("Verarbeitung von Ausgabe %s fehlgeschlagen", version_id)
        fail(
            settings,
            version_id,
            "Die Datei konnte nicht verarbeitet werden. Details stehen im Container-Log.",
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
