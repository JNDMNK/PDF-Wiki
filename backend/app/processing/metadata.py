"""Vorschläge für Titel, Dokumentnummer und Ausgabedatum. Alles bleibt änderbar."""

import re

NUMBER = re.compile(
    r"\b((?:DIN\s+)?(?:VDE|DIN|IEC|EN|ISO|DGUV|VdS|VDI|TRBS|TAB)"
    r"(?:\s+(?:EN|IEC|ISO|VDE|Vorschrift|Regel|Information|AR-N|SPEC))*"
    r"\s*\d{2,6}(?:[-–/.]\d{1,5})*(?:-\d{1,3})*)"
)
DATE = re.compile(r"\b((?:19|20)\d{2}-(?:0[1-9]|1[0-2]))\b")
GERMAN_DATE = re.compile(
    r"\b(Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)"
    r"\s+((?:19|20)\d{2})\b"
)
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
    start = text[:3000]
    match = DATE.search(start)
    if match:
        return match.group(1)
    match = GERMAN_DATE.search(start)
    if match:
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
