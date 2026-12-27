"""Volltextsuche über Seiten und Dokumentdaten."""

import json
import re
import sqlite3
from dataclasses import dataclass

from .processing.layout import join_lines
from .textfold import fold, fold_map

SNIPPET = 90
PAGE_SIZE = 20


@dataclass(frozen=True)
class Term:
    text: str  # vereinheitlicht
    whole: bool  # nur als ganzes Wort bzw. genaue Wortgruppe


def parse(query: str) -> list[Term]:
    terms: list[Term] = []
    for phrase, word in re.findall(r'"([^"]*)"?|([^\s"]+)', query[:200]):
        text = fold(phrase or word)
        if not any(c.isalnum() for c in text):
            continue
        whole = bool(phrase) or len(text) < 3
        # "0100 410" meint dasselbe wie "0100-410": Ziffernfolgen gehören zusammen.
        if not phrase and text.replace(" ", "").isdigit() and terms:
            last = terms[-1]
            if last.text.replace(" ", "").isdigit():
                terms[-1] = Term(f"{last.text} {text}", False)
                continue
        terms.append(Term(text, whole))
    return terms[:12]


def find(haystack: str, term: Term) -> list[tuple[int, int]]:
    """Fundstellen im vereinheitlichten Text."""
    found = []
    start = haystack.find(term.text)
    while start >= 0:
        end = start + len(term.text)
        if not term.whole or (
            (start == 0 or not haystack[start - 1].isalnum())
            and (end == len(haystack) or not haystack[end].isalnum())
        ):
            found.append((start, end))
        start = haystack.find(term.text, start + 1)
    return found


def spans(haystack: str, terms: list[Term]) -> list[tuple[int, int]]:
    """Alle Fundstellen, sortiert und ohne Überschneidungen."""
    merged: list[tuple[int, int]] = []
    for start, end in sorted(span for term in terms for span in find(haystack, term)):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


# --- Index pflegen ---


def index_page(connection, document_id: int, version_id: int, page: int, text: str) -> None:
    connection.execute(
        "INSERT INTO search_entries (kind, document_id, version_id, page, text)"
        " VALUES ('page', ?, ?, ?, ?)",
        (document_id, version_id, page, fold(join_lines(text.splitlines()))),
    )


def index_document(connection, document_id: int) -> None:
    """Titel, Nummer, Beschreibung und Tags eines Dokuments."""
    connection.execute(
        "DELETE FROM search_entries WHERE document_id = ? AND kind = 'document'", (document_id,)
    )
    row = connection.execute(
        "SELECT title, number, description FROM documents WHERE id = ?", (document_id,)
    ).fetchone()
    if row is None:
        return
    tags = [
        tag["name"]
        for tag in connection.execute(
            "SELECT t.name FROM document_tags d JOIN tags t ON t.id = d.tag_id"
            " WHERE d.document_id = ?",
            (document_id,),
        )
    ]
    # Zeilenumbrüche trennen die Felder, damit keine Wortgruppe über zwei Felder reicht.
    text = " | ".join(
        fold(part) for part in (row["title"], row["number"], row["description"], *tags)
    )
    connection.execute(
        "INSERT INTO search_entries (kind, document_id, text) VALUES ('document', ?, ?)",
        (document_id, text),
    )


# --- Suchen ---


def _matches(connection, term: Term, include_old: bool) -> list[sqlite3.Row]:
    table = "search_words" if term.whole else "search_parts"
    current = (
        "" if include_old else " AND (e.kind != 'page' OR e.version_id = d.current_version_id)"
    )
    quoted = '"' + term.text.replace('"', '""') + '"'
    return connection.execute(
        f"SELECT e.id, e.kind, e.document_id, e.version_id, e.page FROM {table} f"
        " JOIN search_entries e ON e.id = f.rowid"
        " JOIN documents d ON d.id = e.document_id"
        f" WHERE {table} MATCH ? AND d.deleted_at IS NULL{current}",
        (quoted,),
    ).fetchall()


def _readable(blocks: str) -> str:
    """Nur Text, den auch die Leseansicht zeigt. Tabellenwerte erscheinen nie als Ausschnitt."""
    return "\n".join(b["text"] for b in json.loads(blocks) if b["type"] != "image")


def snippet(text: str, terms: list[Term]) -> tuple[str, list[list[int]]] | None:
    folded, positions = fold_map(text)
    found = spans(folded, terms)
    if not found:
        return None
    first = positions[found[0][0]]
    start = max(0, first - SNIPPET)
    end = min(len(text), first + SNIPPET)
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    while end < len(text) and not text[end].isspace():
        end += 1
    marks = []
    for a, b in found:
        left, right = positions[a], positions[b - 1] + 1
        if left >= start and right <= end:
            marks.append([left - start, right - start])
    prefix = "… " if start > 0 else ""
    piece = prefix + text[start:end].replace("\n", " ") + (" …" if end < len(text) else "")
    return piece, [[a + len(prefix), b + len(prefix)] for a, b in marks]


def search(connection, query: str, tag_ids: list[int], include_old: bool, offset: int = 0) -> dict:
    terms = parse(query)
    if not terms:
        return {"total": 0, "documents": []}

    per_term = [_matches(connection, term, include_old) for term in terms]
    # Ein Begriff darf auch in Titel, Nummer oder Tags stehen statt auf der Seite.
    meta = [{r["document_id"] for r in rows if r["kind"] == "document"} for rows in per_term]
    on_page = [{r["id"] for r in rows if r["kind"] == "page"} for rows in per_term]
    pages: dict[int, sqlite3.Row] = {
        r["id"]: r for rows in per_term for r in rows if r["kind"] == "page"
    }

    found: dict[int, dict] = {}

    def entry(document_id: int) -> dict:
        return found.setdefault(document_id, {"meta": False, "pages": []})

    for document_id in set.intersection(*meta):
        entry(document_id)["meta"] = True
    for entry_id, row in pages.items():
        document_id = row["document_id"]
        if all(entry_id in hits or document_id in m for hits, m in zip(on_page, meta, strict=True)):
            entry(document_id)["pages"].append(row)

    if tag_ids:
        allowed = None
        for tag_id in tag_ids:
            ids = {
                r["document_id"]
                for r in connection.execute(
                    "SELECT document_id FROM document_tags WHERE tag_id = ?", (tag_id,)
                )
            }
            allowed = ids if allowed is None else allowed & ids
        found = {k: v for k, v in found.items() if k in allowed}

    order = sorted(found, key=lambda k: (not found[k]["meta"], -len(found[k]["pages"]), k))
    results = []
    for document_id in order[offset : offset + PAGE_SIZE]:
        results.append(_describe(connection, document_id, found[document_id], terms))
    return {"total": len(order), "documents": results}


def _describe(connection, document_id: int, match: dict, terms: list[Term]) -> dict:
    document = connection.execute(
        "SELECT title, number, current_version_id FROM documents WHERE id = ?", (document_id,)
    ).fetchone()
    # Aktuelle Ausgabe zuerst, dann nach Seitenzahl
    rows = sorted(
        match["pages"],
        key=lambda r: (
            r["version_id"] != document["current_version_id"],
            -r["version_id"],
            r["page"],
        ),
    )
    occurrences = 0
    ids = [r["id"] for r in rows]
    for start in range(0, len(ids), 500):
        part = ids[start : start + 500]
        marks = ",".join("?" * len(part))
        for row in connection.execute(
            f"SELECT text FROM search_entries WHERE id IN ({marks})", part
        ):
            occurrences += sum(len(find(row["text"], term)) for term in terms)

    results = []
    for row in rows[:3]:
        page = connection.execute(
            "SELECT blocks FROM pages WHERE version_id = ? AND number = ?",
            (row["version_id"], row["page"]),
        ).fetchone()
        piece = snippet(_readable(page["blocks"]), terms) if page else None
        results.append(
            {
                "page": row["page"],
                "version_id": row["version_id"],
                "old": row["version_id"] != document["current_version_id"],
                "snippet": piece[0] if piece else None,
                "marks": piece[1] if piece else [],
            }
        )
    return {
        "id": document_id,
        "title": document["title"],
        "number": document["number"],
        "version_id": document["current_version_id"],
        "hits": occurrences,
        "pages_with_hits": len(rows),
        "results": results,
    }


def page_hits(connection, version_id: int, query: str) -> list[dict]:
    """Alle Fundstellen einer Ausgabe mit Position auf der Seite (Anteile 0 bis 1)."""
    terms = parse(query)
    if not terms:
        return []
    candidates: set[int] = set()
    for term in terms:
        table = "search_words" if term.whole else "search_parts"
        quoted = '"' + term.text.replace('"', '""') + '"'
        candidates.update(
            row["page"]
            for row in connection.execute(
                f"SELECT e.page FROM {table} f JOIN search_entries e ON e.id = f.rowid"
                f" WHERE {table} MATCH ? AND e.version_id = ?",
                (quoted, version_id),
            )
        )
    hits = []
    for number in sorted(candidates):
        row = connection.execute(
            "SELECT words FROM pages WHERE version_id = ? AND number = ?", (version_id, number)
        ).fetchone()
        boxes = word_boxes(json.loads(row["words"] or "[]"), terms) if row else []
        # Ohne Positionen wenigstens auf die Seite springen.
        hits.extend({"page": number, "boxes": b} for b in (boxes or [[]]))
    return hits


def word_boxes(words: list[list], terms: list[Term]) -> list[list[list[float]]]:
    """Ordnet Fundstellen den Wörtern zu; am Zeilenende getrennte Wörter zählen als eines."""
    text, owner = "", []
    for index, word in enumerate(words):
        token = word[0]
        following = words[index + 1] if index + 1 < len(words) else None
        broken = (
            following is not None
            and len(token) > 2
            and token.endswith("-")
            and token[-2].islower()
            and following[0][:1].islower()
            and following[1] < word[1]  # nächstes Wort steht wieder links: neue Zeile
        )
        if broken:
            token = token[:-1]
        folded = fold(token)
        text += folded
        owner += [index] * len(folded)
        if not broken:
            text += " "
            owner.append(None)
    result = []
    for start, end in spans(text, terms):
        indexes = sorted({owner[i] for i in range(start, end) if owner[i] is not None})
        result.append([words[i][1:5] for i in indexes])
    return result
