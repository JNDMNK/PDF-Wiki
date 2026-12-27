"""Vorschläge für Titel, Dokumentnummer und Ausgabedatum. Alles bleibt änderbar."""

import re

NUMBER = re.compile(
    r"\b((?:DIN\s+)?(?:VDE|DIN|IEC|EN|ISO|DGUV|VdS|VDI|TRBS|TAB)"
    r"(?:\s+(?:EN|IEC|ISO|VDE|Vorschrift|Regel|Information|AR-N|SPEC))*"
    r"\s*\d{2,6}(?:[-–/.]\d{1,5})*(?:-\d{1,3})*)"
)
# Ein Datum direkt nach ":" gehört zu einem Verweis, z. B. "DIN 14675-1:2018-04".
DATE = re.compile(r"(?<![:\d])\b((?:19|20)\d{2}-(?:0[1-9]|1[0-2]))\b")
GERMAN_DATE = re.compile(
    r"\b(Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)"
    r"\s+((?:19|20)\d{2})\b"
)
# Nach "Ersatz für" steht die abgelöste Ausgabe, nicht die eigene.
REPLACES = re.compile(r"(?i)\bersatz\s+(?:für|von)\b")
MONTHS = (
    "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
)


def document_number(text: str, filename: str) -> str:
    for source in (text[:3000], filename.replace("_", " ")):
        match = NUMBER.search(source)
        if match:
            return " ".join(match.group(1).split())
    return ""


def issue_date(text: str) -> str:
    """Das erste Datum der Titelseite, das nicht zu einer anderen Ausgabe gehört."""
    start = text[:3000]
    found = sorted(
        [*DATE.finditer(start), *GERMAN_DATE.finditer(start)], key=lambda match: match.start()
    )
    replaced = set()
    for mention in REPLACES.finditer(start):
        after = (m for m in found if 0 <= m.start() - mention.end() < 80)
        replaced.add(next(after, None))
    for match in found:
        if match in replaced:
            continue
        if match.re is DATE:
            return match.group(1)
        return f"{match.group(2)}-{MONTHS.index(match.group(1)) + 1:02d}"
    return ""


def title(pdf_title: str, first_blocks: list[dict], filename: str) -> str:
    useless = re.compile(
        r"(?i)^(untitled|unbenannt|microsoft word|dokument\d*)|\.(docx?|indd|pdf)$"
    )
    candidate = " ".join((pdf_title or "").split())
    if len(candidate) >= 4 and not useless.search(candidate):
        return candidate[:200]
    headings = [b for b in first_blocks if b["type"] == "heading"]
    if headings:
        best = min(headings, key=lambda b: b["level"])
        return best["text"][:200]
    return title_from_filename(filename)


def title_from_filename(filename: str) -> str:
    stem = re.sub(r"(?i)\.pdf$", "", filename)
    return " ".join(stem.replace("_", " ").split())[:200] or "Ohne Titel"
