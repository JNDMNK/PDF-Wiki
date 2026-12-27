"""Volltextsuche über Seiten und Dokumentdaten."""

import json
import re
import sqlite3
from dataclasses import dataclass

from . import db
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


def index_all_documents(database) -> None:
    """Beim Start: Titel können sich durch ein Update geändert haben."""
    with db.connect(database) as connection, db.transaction(connection):
        for row in connection.execute("SELECT id FROM documents").fetchall():
            index_document(connection, row["id"])


# --- Suchen ---


def _matches(connection, term: Term, include_old: bool, user_id: int) -> list[sqlite3.Row]:
    table = "search_words" if term.whole else "search_parts"
    current = (
        ""
        if include_old
        else " AND (e.kind NOT IN ('page', 'note') OR e.version_id = d.current_version_id)"
    )
    quoted = '"' + term.text.replace('"', '""') + '"'
    # Fremde private Notizen werden schon hier ausgeschlossen: sie zählen nirgends mit.
    return connection.execute(
        f"SELECT e.id, e.kind, e.document_id, e.version_id, e.page, e.ref_id FROM {table} f"
        " JOIN search_entries e ON e.id = f.rowid"
        " LEFT JOIN documents d ON d.id = e.document_id"
        " LEFT JOIN versions v ON v.id = e.version_id"
        " LEFT JOIN notes n ON e.kind = 'note' AND n.id = e.ref_id"
        " LEFT JOIN articles a ON e.kind = 'article' AND a.id = e.ref_id"
        f" WHERE {table} MATCH ? AND d.deleted_at IS NULL AND a.deleted_at IS NULL"
        " AND coalesce(v.pending, 0) = 0"  # ungeprüfte Ausgaben bleiben verborgen
        " AND (e.kind != 'note' OR n.visibility = 'all' OR n.user_id = ?)"
        f"{current}",
        (quoted, user_id),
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


def _tagged(connection, table: str, column: str, tag_ids: list[int]) -> set[int]:
    allowed = None
    for tag_id in tag_ids:
        rows = connection.execute(f"SELECT {column} FROM {table} WHERE tag_id = ?", (tag_id,))
        ids = {row[0] for row in rows}
        allowed = ids if allowed is None else allowed & ids
    return allowed or set()


def search(
    connection,
    query: str,
    tag_ids: list[int],
    include_old: bool,
    offset: int = 0,
    user_id: int = 0,
    kind: str = "",
) -> dict:
    """kind: "" (alles), "pdf", "article" oder "note"."""
    terms = parse(query)
    if not terms:
        return {"total": 0, "documents": [], "articles": []}

    per_term = [_matches(connection, term, include_old, user_id) for term in terms]
    # Ein Begriff darf auch in Titel, Nummer oder Tags stehen statt auf der Seite.
    meta = [{r["document_id"] for r in rows if r["kind"] == "document"} for rows in per_term]

    def complete(entry_kind: str) -> list[sqlite3.Row]:
        """Einträge, in denen (samt Dokumentdaten) alle Begriffe vorkommen."""
        hits = [{r["id"] for r in rows if r["kind"] == entry_kind} for rows in per_term]
        rows = {r["id"]: r for group in per_term for r in group if r["kind"] == entry_kind}
        return [
            row
            for entry_id, row in rows.items()
            if all(
                entry_id in h or row["document_id"] in m for h, m in zip(hits, meta, strict=True)
            )
        ]

    found: dict[int, dict] = {}

    def entry(document_id: int) -> dict:
        return found.setdefault(document_id, {"meta": False, "pages": [], "notes": []})

    if kind in ("", "pdf"):
        for document_id in set.intersection(*meta):
            entry(document_id)["meta"] = True
        for row in complete("page"):
            entry(row["document_id"])["pages"].append(row)
    if kind in ("", "note"):
        for row in complete("note"):
            entry(row["document_id"])["notes"].append(row)
    articles = sorted(r["ref_id"] for r in complete("article")) if kind in ("", "article") else []

    if tag_ids:
        documents = _tagged(connection, "document_tags", "document_id", tag_ids)
        found = {k: v for k, v in found.items() if k in documents}
        allowed = _tagged(connection, "article_tags", "article_id", tag_ids)
        articles = [a for a in articles if a in allowed]

    order = sorted(
        found,
        key=lambda k: (not found[k]["meta"], -len(found[k]["pages"]) - len(found[k]["notes"]), k),
    )
    results = [
        _describe(connection, document_id, found[document_id], terms)
        for document_id in order[offset : offset + PAGE_SIZE]
    ]
    return {
        "total": len(order),
        "documents": results,
        "articles": [_article(connection, a, terms) for a in articles[:50]] if not offset else [],
    }


def _article(connection, article_id: int, terms: list[Term]) -> dict:
    row = connection.execute(
        "SELECT title, body FROM articles WHERE id = ?", (article_id,)
    ).fetchone()
    piece = snippet(plain_text(row["body"]), terms)
    return {
        "id": article_id,
        "title": row["title"],
        "snippet": piece[0] if piece else None,
        "marks": piece[1] if piece else [],
    }


def _note(connection, note_id: int, terms: list[Term], current_version: int) -> dict:
    row = connection.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    piece = snippet(row["body"], terms) or snippet(row["quote"], terms)
    return {
        "id": note_id,
        "page": row["page"],
        "version_id": row["version_id"],
        "old": row["version_id"] != current_version,
        "snippet": piece[0] if piece else row["body"][:160],
        "marks": piece[1] if piece else [],
    }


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
        "notes": [
            _note(connection, r["ref_id"], terms, document["current_version_id"])
            for r in sorted(match["notes"], key=lambda r: (r["page"], r["ref_id"]))[:5]
        ],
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
                f" WHERE {table} MATCH ? AND e.version_id = ?"
                " AND e.kind = 'page'",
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


def index_note(connection, note_id: int) -> None:
    connection.execute("DELETE FROM search_entries WHERE kind = 'note' AND ref_id = ?", (note_id,))
    row = connection.execute(
        "SELECT n.*, v.document_id FROM notes n JOIN versions v ON v.id = n.version_id"
        " WHERE n.id = ?",
        (note_id,),
    ).fetchone()
    if row is None:
        return
    text = f"{fold(row['body'])} | {fold(row['quote'])}"
    connection.execute(
        "INSERT INTO search_entries (kind, document_id, version_id, page, ref_id, text)"
        " VALUES ('note', ?, ?, ?, ?, ?)",
        (row["document_id"], row["version_id"], row["page"], note_id, text),
    )


def plain_text(markdown: str) -> str:
    """Markdown ohne Zeichen für die Gestaltung, für Suche und Ausschnitte."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    text = re.sub(r"\[!(HINWEIS|ACHTUNG|WICHTIG)\]", "", text)
    text = re.sub(r"(?m)^\s*(#{1,6}|>+|[-*+]|\d+\.)\s+", "", text)
    text = re.sub(r"(?m)^\s*\|?[\s:|-]+\|[\s:|-]*$", "", text)
    return re.sub(r"[*_`~|]+", " ", text)


def index_article(connection, article_id: int) -> None:
    """Nur der veröffentlichte Stand ist durchsuchbar."""
    connection.execute(
        "DELETE FROM search_entries WHERE kind = 'article' AND ref_id = ?", (article_id,)
    )
    row = connection.execute(
        "SELECT title, body FROM articles WHERE id = ? AND published_at IS NOT NULL",
        (article_id,),
    ).fetchone()
    if row is None:
        return
    tags = connection.execute(
        "SELECT t.name FROM article_tags a JOIN tags t ON t.id = a.tag_id WHERE a.article_id = ?",
        (article_id,),
    )
    parts = (row["title"], plain_text(row["body"]), *(tag["name"] for tag in tags))
    connection.execute(
        "INSERT INTO search_entries (kind, ref_id, text) VALUES ('article', ?, ?)",
        (article_id, " | ".join(fold(part) for part in parts)),
    )
