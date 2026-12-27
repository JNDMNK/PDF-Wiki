"""Vergleicht zwei Ausgaben Wort für Wort.

Verglichen wird der erkannte Text, gezeigt werden die Änderungen aber als Markierungen auf den
Originalseiten: so werden nie falsch zusammengesetzte Werte als Text dargestellt. Seiten mit
gleichem Text, aber anderem Aussehen (Zeichnungen, Bilder) werden zusätzlich gemeldet.
"""

import json
from collections import Counter
from difflib import SequenceMatcher
from typing import NamedTuple

import pypdfium2 as pdfium
from PIL import ImageChops

from .processing import extract

GRAPHIC_DPI = 40
GRAPHIC_THRESHOLD = 0.001  # Anteil deutlich abweichender Bildpunkte


class Token(NamedTuple):
    text: str
    page: int
    boxes: list[list[float]]


def lines(connection, version_id: int) -> list[list[Token]]:
    """Alle Wörter einer Ausgabe als Zeilen. Am Zeilenende getrennte Wörter zählen als eines."""
    result: list[list[Token]] = []
    for row in connection.execute(
        "SELECT number, words FROM pages WHERE version_id = ? ORDER BY number", (version_id,)
    ):
        line: list[Token] = []
        last = None
        for text, *box in json.loads(row["words"] or "[]"):
            # Neue Zeile: deutlich tiefer oder wieder weiter links
            if line and (box[0] < last[0] or box[1] > last[1] + (last[3] - last[1]) / 2):
                result.append(line)
                line = []
            line.append(Token(text, row["number"], [box]))
            last = box
        if line:
            result.append(line)
    return _join_hyphenated(result)


def _join_hyphenated(found: list[list[Token]]) -> list[list[Token]]:
    for line, following in zip(found, found[1:], strict=False):
        if not line or not following:
            continue
        end, start = line[-1], following[0]
        if len(end.text) > 2 and end.text.endswith("-") and end.text[-2].islower():
            if start.text[:1].islower() and end.page == start.page:
                line[-1] = Token(end.text[:-1] + start.text, end.page, end.boxes + start.boxes)
                del following[0]
    return [line for line in found if line]


def diff(old: list[list[Token]], new: list[list[Token]]):
    """Erst zeilenweise (schnell), in abweichenden Blöcken dann Wort für Wort."""

    def keys(found):
        return [" ".join(token.text for token in line) for line in found]

    removed: list[Token] = []
    added: list[Token] = []
    same: list[tuple[Token, Token]] = []
    outer = SequenceMatcher(None, keys(old), keys(new), autojunk=False)
    for tag, i1, i2, j1, j2 in outer.get_opcodes():
        before = [token for line in old[i1:i2] for token in line]
        after = [token for line in new[j1:j2] for token in line]
        if tag == "equal":
            same.extend(zip(before, after, strict=True))
            continue
        inner = SequenceMatcher(
            None, [t.text for t in before], [t.text for t in after], autojunk=False
        )
        for kind, a1, a2, b1, b2 in inner.get_opcodes():
            if kind == "equal":
                same.extend(zip(before[a1:a2], after[b1:b2], strict=True))
            else:
                removed.extend(before[a1:a2])
                added.extend(after[b1:b2])
    return removed, added, same


def page_pairs(old_pages: int, new_pages: int, same) -> list[tuple[int | None, int | None]]:
    """Welche alte Seite entspricht welcher neuen? Maßgeblich sind die gemeinsamen Wörter."""
    shared: dict[int, Counter] = {}
    for before, after in same:
        shared.setdefault(after.page, Counter())[before.page] += 1
    pairs: list[tuple[int | None, int | None]] = []
    next_old = 1
    used: set[int] = set()
    for new in range(1, new_pages + 1):
        partner = None
        if new in shared:
            partner = shared[new].most_common(1)[0][0]
        elif next_old <= old_pages and not any(next_old in c for c in shared.values()):
            partner = next_old  # z. B. reine Abbildungsseiten ohne Text
        if partner is not None:
            for gone in range(next_old, partner):
                if gone not in used:
                    pairs.append((gone, None))
                    used.add(gone)
            used.add(partner)
            next_old = max(next_old, partner + 1)
        pairs.append((partner, new))
    pairs.extend((gone, None) for gone in range(next_old, old_pages + 1) if gone not in used)
    return pairs


def _looks_different(old_pdf, new_pdf, old: int, new: int) -> bool:
    a = extract.render(old_pdf[old - 1], GRAPHIC_DPI).convert("L")
    b = extract.render(new_pdf[new - 1], GRAPHIC_DPI).convert("L")
    if a.size != b.size:
        return True
    histogram = ImageChops.difference(a, b).histogram()
    return sum(histogram[64:]) / (a.width * a.height) > GRAPHIC_THRESHOLD


def compare(connection, old: dict, new: dict, old_file, new_file) -> dict:
    removed, added, same = diff(lines(connection, old["id"]), lines(connection, new["id"]))

    def boxes(tokens):
        found: dict[int, list] = {}
        for token in tokens:
            found.setdefault(token.page, []).extend(token.boxes)
        return found

    gone, fresh = boxes(removed), boxes(added)
    old_pdf, new_pdf = pdfium.PdfDocument(old_file), pdfium.PdfDocument(new_file)
    pages = []
    for before, after in page_pairs(old["pages"], new["pages"], same):
        page = {
            "old": before,
            "new": after,
            "removed": gone.get(before, []),
            "added": fresh.get(after, []),
            "graphic": False,
        }
        if before is None:
            page["status"] = "added"
        elif after is None:
            page["status"] = "removed"
        elif page["removed"] or page["added"]:
            page["status"] = "changed"
        else:
            page["graphic"] = _looks_different(old_pdf, new_pdf, before, after)
            page["status"] = "changed" if page["graphic"] else "same"
        pages.append(page)
    return {"pages": pages}
