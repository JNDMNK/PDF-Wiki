"""Macht aus den Wörtern einer Seite lesbare Blöcke.

Oberste Regel: Lieber ein Bildausschnitt als falsch zusammengesetzter Text. Alles, was
nach Tabelle, Formel oder mehrspaltigen Werten aussieht, bleibt ein Bild aus dem Original.
"""

import re
from dataclasses import dataclass
from statistics import median

Box = tuple[float, float, float, float]  # x0, oben, x1, unten

MATH = set("=∑∫∏√≤≥±≈≠∆∂∞·×÷∝")
BULLET = re.compile(r"^(?:[•▪‣◦●–-]|\d{1,2}[.)]|[a-z]\))$")
NUMBERING = re.compile(r"^(?:\d{1,3}|[A-Z])(?:\.\d{1,3})*\.?$")
HEADING_NUMBER = re.compile(r"^(\d{1,2}(?:\.\d{1,3})*)\.?\s+[A-ZÄÖÜ]")
# Punktreihe in einem Verzeichnis, z. B. "Anzeige ........ 34"
LEADER = re.compile(r"(?:\.\s?){5,}|…{2,}|(?:·\s?){5,}")
ENDS_WITH_PAGE = re.compile(r"(?:\d{1,4}|[ivxl]{1,6})$")
NO_JOIN = {"und", "oder", "sowie", "bzw.", "bzw", "bis"}


@dataclass
class Word:
    text: str
    x0: float
    top: float
    x1: float
    bottom: float
    size: float
    bold: bool = False
    conf: float = 100.0

    @property
    def box(self) -> Box:
        return (self.x0, self.top, self.x1, self.bottom)


def union(boxes: list[Box]) -> Box:
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def overlaps(a: Box, b: Box, margin: float = 0.0) -> bool:
    return (
        a[0] < b[2] + margin
        and b[0] < a[2] + margin
        and a[1] < b[3] + margin
        and b[1] < a[3] + margin
    )


def merge_boxes(boxes: list[Box], margin: float = 2.0) -> list[Box]:
    merged: list[Box] = []
    for box in boxes:
        while True:
            hit = next((other for other in merged if overlaps(box, other, margin)), None)
            if hit is None:
                break
            merged.remove(hit)
            box = union([box, hit])
        merged.append(box)
    return merged


def group_lines(words: list[Word]) -> list[list[Word]]:
    """Wörter, die sich in der Höhe überwiegend überdecken, bilden eine Zeile."""
    lines: list[list[Word]] = []
    bounds: list[tuple[float, float]] = []
    for word in sorted(words, key=lambda w: (w.top + w.bottom, w.x0)):
        if lines:
            top, bottom = bounds[-1]
            shared = min(bottom, word.bottom) - max(top, word.top)
            if shared > 0.5 * min(bottom - top, word.bottom - word.top):
                lines[-1].append(word)
                bounds[-1] = (min(top, word.top), max(bottom, word.bottom))
                continue
        lines.append([word])
        bounds.append((word.top, word.bottom))
    for line in lines:
        line.sort(key=lambda w: w.x0)
    return lines


def segments(line: list[Word]) -> list[list[Word]]:
    """Teilt eine Zeile an auffällig großen Lücken."""
    size = median(w.size for w in line)
    parts = [[line[0]]]
    for word in line[1:]:
        if word.x0 - parts[-1][-1].x1 > 1.8 * size:
            parts.append([word])
        else:
            parts[-1].append(word)
    # Aufzählungszeichen und Kapitelnummern gehören zum folgenden Text.
    if len(parts) == 2 and len(parts[0]) == 1:
        label = parts[0][0].text
        if BULLET.match(label) or NUMBERING.match(label):
            if len(parts[1]) > 1 or not any(c.isdigit() for c in parts[1][0].text):
                return [parts[0] + parts[1]]
    return parts


def text_of(words: list[Word]) -> str:
    return " ".join(w.text for w in words)


def split_columns(lines: list[list[Word]], width: float) -> list[list[list[Word]]]:
    """Erkennt zweispaltigen Fließtext und liefert die Zeilen in Lesereihenfolge."""
    gutters = []
    for line in lines:
        parts = segments(line)
        if len(parts) != 2:
            continue
        left, right = parts
        centre = (left[-1].x1 + right[0].x0) / 2
        if 0.38 * width < centre < 0.62 * width:
            # Fließtext hat lange Stücke, Tabellenzellen sind kurz.
            if len(text_of(left)) >= 25 and len(text_of(right)) >= 25:
                gutters.append(centre)
    if len(gutters) < 6 or len(gutters) < 0.4 * len(lines):
        return [lines]
    gutter = median(gutters)

    sections: list[list[list[Word]]] = []
    left_lines: list[list[Word]] = []
    right_lines: list[list[Word]] = []

    def flush():
        for column in (left_lines, right_lines):
            if column:
                sections.append(list(column))
                column.clear()

    for line in lines:
        if any(w.x0 < gutter < w.x1 for w in line):  # geht über beide Spalten
            flush()
            sections.append([line])
            continue
        left = [w for w in line if w.x1 <= gutter]
        right = [w for w in line if w.x0 >= gutter]
        if left:
            left_lines.append(left)
        if right:
            right_lines.append(right)
    flush()
    # Aufeinanderfolgende volle Zeilen wieder zusammenfassen.
    return sections


def looks_like_formula(line: list[Word]) -> bool:
    text = text_of(line)
    if len(text) <= 90 and any(c in MATH for c in text):
        return True
    size = median(w.size for w in line)
    base = median(w.bottom for w in line)
    # Hoch- oder tiefgestellte Zeichen würden als Text ihre Bedeutung verlieren.
    return any(w.size < 0.8 * size and abs(w.bottom - base) > 0.15 * size for w in line)


def is_contents_line(line: list[Word]) -> bool:
    """Eindeutig ein Eintrag im Verzeichnis: eine Punktreihe und am Ende die Seitenzahl."""
    text = text_of(line)
    found = list(LEADER.finditer(text))
    if len(found) != 1 or len(segments(line)) > 3:
        return False
    return bool(ENDS_WITH_PAGE.match(text[found[0].end() :].strip()))


def unreliable_lines(lines: list[list[Word]]) -> list[bool]:
    """Welche Zeilen dürfen nicht als Text erscheinen?"""
    parts = [segments(line) for line in lines]
    tabular = [
        len(p) >= 2 and not is_contents_line(line) for p, line in zip(parts, lines, strict=True)
    ]
    flags = []
    for index, line in enumerate(lines):
        flag = looks_like_formula(line)
        if tabular[index]:
            neighbours = (index > 0 and tabular[index - 1]) or (
                index + 1 < len(lines) and tabular[index + 1]
            )
            has_digit = any(c.isdigit() for c in text_of(line))
            flag = flag or len(parts[index]) >= 3 or neighbours or has_digit
        # Texterkennung: unsichere Zahlen niemals als Text zeigen.
        if any(w.conf < 90 and any(c.isdigit() for c in w.text) for w in line):
            flag = True
        if sum(w.conf for w in line) / len(line) < 60:
            flag = True
        flags.append(flag)
    return flags


def join_lines(lines: list[str]) -> str:
    """Fügt Zeilen zusammen und hebt Trennungen am Zeilenende auf."""
    text = ""
    for line in lines:
        if not text:
            text = line
            continue
        first = line.split(" ", 1)[0]
        if len(text) > 2 and text.endswith("-") and text[-2].isalnum():
            if text[-2].islower() and first[:1].islower() and first not in NO_JOIN:
                text = text[:-1] + line
            elif first.lower() in NO_JOIN:
                text = f"{text} {line}"
            else:
                text += line  # Bindestrich gehört zum Wort, z. B. VDE 0100-410
        else:
            text = f"{text} {line}"
    return text


def heading_level(text: str, size: float, bold: bool, body: float) -> int | None:
    if len(text) > 120 or text.endswith((".", ",", ";", ":")) or not any(c.isalpha() for c in text):
        return None
    numbered = HEADING_NUMBER.match(text)
    if numbered and (bold or size > body * 1.05):
        return min(numbered.group(1).count(".") + 1, 3)
    if size >= body * 1.45:
        return 1
    if size >= body * 1.15:
        return 2
    if bold and len(text) <= 80 and size >= body * 0.95:
        return 3
    return None


def build_blocks(words: list[Word], regions: list[Box], width: float) -> list[dict]:
    """Ergibt Blöcke in Lesereihenfolge. Koordinaten sind noch in Seiteneinheiten.

    regions: Bereiche (Tabellen, Zeichnungen, Fotos), die immer ein Bild bleiben.
    """
    regions = merge_boxes(regions)

    def inside(word: Word) -> bool:
        cx, cy = (word.x0 + word.x1) / 2, (word.top + word.bottom) / 2
        return any(r[0] <= cx <= r[2] and r[1] <= cy <= r[3] for r in regions)

    free = [w for w in words if not inside(w)]
    body = median(w.size for w in free) if free else 10.0
    placed = [False] * len(regions)
    blocks: list[dict] = []

    def add_regions(before: float):
        for index, region in sorted(enumerate(regions), key=lambda item: item[1][1]):
            if not placed[index] and region[1] <= before:
                placed[index] = True
                blocks.append({"type": "image", "box": region})

    paragraph: list[list[Word]] = []
    image: list[list[Word]] = []

    def flush_paragraph():
        if not paragraph:
            return
        words_in = [w for line in paragraph for w in line]
        text = join_lines([text_of(line) for line in paragraph])
        size = median(w.size for w in words_in)
        level = heading_level(text, size, all(w.bold for w in words_in), body)
        block = {"type": "paragraph", "text": text, "box": union([w.box for w in words_in])}
        if is_contents_line(paragraph[-1]):
            block.update(type="item", text=" ".join(LEADER.sub(" … ", text).split()))
        elif level and len(paragraph) <= 3:
            block.update(type="heading", level=level)
        elif BULLET.match(paragraph[0][0].text):
            block["type"] = "item"
        blocks.append(block)
        paragraph.clear()

    def flush_image():
        if image:
            box = union([w.box for line in image for w in line])
            # Über die ganze Textbreite, damit am Rand nie eine Ziffer oder Einheit fehlt.
            box = (min(box[0], left), box[1], max(box[2], right), box[3])
            blocks.append({"type": "image", "box": box})
            image.clear()

    for section in split_columns(group_lines(free), width):
        if not section:  # keine Zeile außerhalb der Bildbereiche
            continue
        left = min(w.x0 for line in section for w in line)
        right = max(w.x1 for line in section for w in line)
        for line, unreliable in zip(section, unreliable_lines(section), strict=True):
            add_before = min(w.top for w in line)
            if any(not placed[i] and r[1] <= add_before for i, r in enumerate(regions)):
                flush_paragraph()
                flush_image()
                add_regions(add_before)
            if unreliable:
                flush_paragraph()
                image.append(line)
                continue
            flush_image()
            if paragraph:
                previous = paragraph[-1]
                height = median(w.bottom - w.top for w in line)
                gap = min(w.top for w in line) - max(w.bottom for w in previous)
                changed = abs(median(w.size for w in line) - median(w.size for w in previous))
                bold_change = all(w.bold for w in line) != all(w.bold for w in previous)
                if gap > 0.8 * height or changed > 0.8 or bold_change or BULLET.match(line[0].text):
                    flush_paragraph()
            paragraph.append(line)
            if is_contents_line(line):
                flush_paragraph()  # jeder Verzeichniseintrag steht für sich
        flush_paragraph()
        flush_image()

    add_regions(float("inf"))
    return blocks
