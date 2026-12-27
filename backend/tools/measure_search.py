"""Misst die Suche mit erzeugten Testdaten: python tools/measure_search.py [PDFs] [Seiten je PDF]"""

import json
import random
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app import db, search  # noqa: E402

WORDS = (
    "die der und Leitung Schutz Schalter Leitungsschutzschalter Schutzmaßnahme Anlage Prüfung"
    " Strom Spannung Netz Erdung Verteiler Stromkreis Fehler Abschaltung Querschnitt Verlegung"
    " Betriebsmittel Messung Widerstand Isolation Kabel Klemme Sicherung Photovoltaik KNX FI PE TN"
    " nach bei für mit von zu ist wird muss kann soll eine einer im am auf"
).split()


def main(documents: int = 500, pages: int = 100) -> None:
    random.seed(1)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "wiki.sqlite3"
        db.migrate(path, Path(folder) / "backups")
        with db.connect(path) as connection:
            started = time.perf_counter()
            for number in range(1, documents + 1):
                with db.transaction(connection):
                    connection.execute(
                        "INSERT INTO documents (id, title, number, current_version_id, created_at,"
                        " updated_at) VALUES (?, ?, ?, ?, 0, 0)",
                        (number, f"Handbuch {number}", f"VDE 0100-{number:03d}", number),
                    )
                    connection.execute(
                        "INSERT INTO versions (id, document_id, sha256, filename, size, status,"
                        " created_at, uploaded_by) VALUES (?, ?, ?, 'x.pdf', 1, 'done', 0, 'test')",
                        (number, number, str(number)),
                    )
                    search.index_document(connection, number)
                    for page in range(1, pages + 1):
                        # Etwa 2500 Zeichen je Seite, dazu seltene Kunstwörter
                        words = random.choices(WORDS, k=300) + [f"Typ{random.randrange(200000)}"]
                        lines = [" ".join(words[i : i + 10]) for i in range(0, len(words), 10)]
                        connection.execute(
                            "INSERT INTO pages (version_id, number, width, height, text, source,"
                            " unsure, blocks) VALUES (?, ?, 595, 842, ?, 'pdf', 0, ?)",
                            (
                                number,
                                page,
                                "\n".join(lines),
                                json.dumps([{"type": "paragraph", "text": " ".join(words)}]),
                            ),
                        )
                        search.index_page(connection, number, number, page, "\n".join(lines))
            size = path.stat().st_size / 1e9
            print(
                f"{documents} PDFs, {documents * pages} Seiten in "
                f"{time.perf_counter() - started:.0f} s angelegt, Datenbank {size:.2f} GB"
            )
            queries = [
                "schutzschalter",
                "schutzmassnahme",
                "FI",
                "PE TN",
                "VDE 0100-410",
                "0100 410",
                '"Schutz Schalter"',
                "Typ4711",
                "Leitung Prüfung Erdung Kabel",
            ]
            for query in queries:
                started = time.perf_counter()
                result = search.search(connection, query, [], False)
                took = time.perf_counter() - started
                print(f"{query!r:34} {result['total']:4} Dokumente  {took:6.2f} s")


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
