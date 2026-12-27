"""Liest eine PDF-Seite: vorhandenen Text oder Texterkennung, dazu Bildausschnitte."""

import csv
import io
import logging
import re
import subprocess
from dataclasses import replace
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
from pdfminer.pdffont import PDFFont
from PIL import Image, ImageDraw

from .layout import Box, Word, build_blocks, group_lines, merge_boxes, text_of

log = logging.getLogger(__name__)

OCR_DPI = 250
CROP_DPI = 144
MAX_PIXELS = 25_000_000
OCR_TIMEOUT = 180
MARGIN = 0.1  # Anteil der Seitenbreite, in dem gedrehte Schrift als Randvermerk gilt
DESCENT = -0.2  # Unterlänge unter der Grundlinie, als Anteil der Schriftgröße

# Viele PDFs geben für eine Schrift eine falsche Unterlänge an (häufig bei Cambria). pdfminer
# setzt dann jeden Buchstaben bis zu eine Zeile zu tief: Abschnittsnummern landen in der
# falschen Zeile und Bildausschnitte zeigen die Nachbarzeile. Deshalb zählt für alle
# Schriften dieselbe Lage zur Grundlinie.
PDFFont.get_descent = lambda font: DESCENT


def render(page: "pdfium.PdfPage", dpi: int) -> Image.Image:
    width, height = page.get_size()
    scale = min(dpi / 72, (MAX_PIXELS / max(width * height, 1)) ** 0.5)
    return page.render(scale=scale).to_pil().convert("RGB")


def has_usable_text(text: str) -> bool:
    """Reicht der in der PDF enthaltene Text, oder braucht die Seite Texterkennung?"""
    visible = re.sub(r"\s+", "", text)
    if len(visible) < 20 or visible.count("(cid:") > 3:
        return False
    readable = sum(c.isalnum() or c in ".,;:!?()-–/%„“\"'°+*=<>[]§&" for c in visible)
    return readable / len(visible) > 0.85


# Kurze Wörter und Einheiten, die allein stehen dürfen.
SHORT_WORDS = set(
    "ab am an da du er es im in ja je ob so um wo zu"
    " mm cm km kg ms kv kw hz ah wh va ma mv zb ca nr st bl".split()
)


def is_garbled(words: list[Word]) -> bool:
    """Ist der Text der PDF in Bruchstücke zerrissen ("Be isp ie l")?

    Manche PDFs legen die Buchstaben im Textteil anders ab, als man sie sieht. Erkennbar an
    vielen ein bis zwei Zeichen langen Stücken mit Kleinbuchstaben, die kein Wort sind.
    """
    total = fragments = 0
    previous = ""
    for word in words:
        token = word.text.strip(".,;:!?()[]„“\"'")
        after_number = previous[-1:].isdigit()
        previous = token
        if not token.isalpha():
            continue
        total += 1
        if (
            len(token) <= 2
            and not token.isupper()
            and token.lower() not in SHORT_WORDS
            and not after_number  # Einheit hinter einer Zahl, z. B. "5 m"
        ):
            fragments += 1
    return fragments >= 8 and fragments >= 0.06 * total


def inside(word: Word, boxes: list[Box]) -> bool:
    x, y = (word.x0 + word.x1) / 2, (word.top + word.bottom) / 2
    return any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in boxes)


def is_noise(word: Word) -> bool:
    """Striche und Punkte, die die Texterkennung in Linien hineinliest."""
    return word.conf < 30 and not any(c.isalnum() for c in word.text)


def margin_marks(page) -> list[Box]:
    """Senkrechte Schrift am Rand: wird vor der Texterkennung übermalt."""
    left, right = page.cropbox[0], page.cropbox[2]
    edge = MARGIN * (right - left)
    return [
        (c["x0"], c["top"], c["x1"], c["bottom"])
        for c in page.chars
        if is_vertical(c) and (c["x1"] <= left + edge or c["x0"] >= right - edge)
    ]


def pdf_words(page) -> list[Word]:
    words = page.extract_words(extra_attrs=["size", "fontname"], keep_blank_chars=False)
    return [
        Word(
            text=w["text"],
            x0=w["x0"],
            top=w["top"],
            x1=w["x1"],
            bottom=w["bottom"],
            size=w["size"],
            bold="bold" in w["fontname"].lower(),
        )
        for w in words
    ]


def is_level(char: dict) -> bool:
    """Waagrechte Schrift, auch kursiv.

    "upright" allein reicht nicht: ist eine senkrechte Schrift nur um Bruchteile anders als
    exakt 90 Grad gespeichert, gilt sie dort als aufrecht.
    """
    a, b = char["matrix"][:2]
    return char["upright"] and abs(b) <= 0.1 * abs(a)


def is_vertical(char: dict) -> bool:
    a, b = char["matrix"][:2]
    return not is_level(char) and abs(b) > abs(a)


def split_rotated(page) -> tuple:
    """Trennt gedrehte Schrift ab: sie zerfiele sonst in einzelne Buchstaben.

    Vermerke am äußersten Rand (z. B. Lizenzhinweise beim Download) bleiben weg. Gedrehte
    Schrift mitten auf der Seite, etwa eine quer gesetzte Tabelle, wird zum Bildausschnitt;
    ihre Wörter dienen nur der Suche.

    Liefert die Seite ohne gedrehte Schrift, die Wörter aus der gedrehten und ihre Bereiche.
    """
    level = page.filter(lambda o: o["object_type"] != "char" or is_level(o))
    left, right = page.cropbox[0], page.cropbox[2]
    # Schräge Schrift (Wasserzeichen quer über die Seite) fällt aus dem Text, ohne Bildausschnitt.
    turned = [
        c
        for c in page.chars
        if is_vertical(c)
        and c["x1"] > left + MARGIN * (right - left)
        and c["x0"] < right - MARGIN * (right - left)
    ]
    if not turned:
        return level, [], []
    words = turned_words(turned)
    return level, words, merge_boxes([w.box for w in words], margin=15)


def turned_words(chars: list[dict]) -> list[Word]:
    """Setzt senkrechte Schrift zu Wörtern zusammen: je Zeile von unten nach oben bzw. umgekehrt."""
    upwards = sum(c["matrix"][1] > 0 for c in chars) * 2 >= len(chars)
    lines: list[list[dict]] = []
    for char in sorted(chars, key=lambda c: c["x0"] if upwards else -c["x0"]):
        if lines and abs(char["x0"] - lines[-1][-1]["x0"]) < 0.5 * char["size"]:
            lines[-1].append(char)
        else:
            lines.append([char])

    words: list[list[dict]] = []
    for line in lines:
        line.sort(key=lambda c: -c["bottom"] if upwards else c["top"])
        previous = None
        for char in line:
            if char["text"].isspace():
                previous = None
                continue
            if previous is not None:
                gap = (
                    previous["top"] - char["bottom"]
                    if upwards
                    else char["top"] - previous["bottom"]
                )
            if previous is None or gap > 0.2 * char["size"]:
                words.append([])
            words[-1].append(char)
            previous = char
    return [
        Word(
            text="".join(c["text"] for c in word),
            x0=min(c["x0"] for c in word),
            top=min(c["top"] for c in word),
            x1=max(c["x1"] for c in word),
            bottom=max(c["bottom"] for c in word),
            size=word[0]["size"],
        )
        for word in words
    ]


def pdf_regions(page) -> list[Box]:
    """Tabellen, Fotos und Zeichnungen: bleiben immer Bild."""
    regions: list[Box] = []
    for table in page.find_tables():
        regions.append(table.bbox)
    for image in page.images:
        box = (image["x0"], image["top"], image["x1"], image["bottom"])
        if (box[2] - box[0]) > 20 and (box[3] - box[1]) > 20:
            regions.append(box)
    page_area = page.width * page.height
    shapes = []
    for item in [*page.rects, *page.curves, *page.lines]:
        box = (item["x0"], item["top"], item["x1"], item["bottom"])
        if (box[2] - box[0]) * (box[3] - box[1]) < 0.7 * page_area:  # kein Seitenrahmen
            shapes.append(box)
    if len(shapes) <= 4000:
        counted = merge_boxes(shapes, margin=6)
        for cluster in counted:
            width, height = cluster[2] - cluster[0], cluster[3] - cluster[1]
            members = sum(
                1
                for s in shapes
                if cluster[0] <= s[0] <= cluster[2] and cluster[1] <= s[1] <= cluster[3]
            )
            # Einzelne Linien (Unterstreichung, Trennstrich) sind keine Zeichnung.
            if width > 30 and height > 15 and (members >= 3 or width * height > 0.02 * page_area):
                regions.append(cluster)
    else:
        regions.append((0, 0, page.width, page.height))
    return regions


def visible_words(words: list[Word], origin: tuple, width: float, height: float) -> list[Word]:
    """Rechnet auf den sichtbaren Ausschnitt (CropBox) um, den auch das Bild der Seite zeigt.

    Wörter außerhalb davon sind auf der Seite nicht zu sehen und fallen weg.
    """
    dx, dy = origin
    shifted = [
        replace(w, x0=w.x0 - dx, x1=w.x1 - dx, top=w.top - dy, bottom=w.bottom - dy) for w in words
    ]
    return [
        w for w in shifted if 0 < (w.x0 + w.x1) / 2 < width and 0 < (w.top + w.bottom) / 2 < height
    ]


def visible_boxes(boxes: list[Box], origin: tuple, width: float, height: float) -> list[Box]:
    dx, dy = origin
    clipped = [
        (max(b[0] - dx, 0), max(b[1] - dy, 0), min(b[2] - dx, width), min(b[3] - dy, height))
        for b in boxes
    ]
    return [b for b in clipped if b[2] > b[0] and b[3] > b[1]]


def ocr_words(image: Image.Image, scale: float) -> list[Word]:
    """Texterkennung mit Tesseract. Koordinaten in Seiteneinheiten."""
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "deu+eng", "--dpi", str(OCR_DPI), "tsv"],
        input=buffer.getvalue(),
        capture_output=True,
        timeout=OCR_TIMEOUT,
        check=True,
        env={"OMP_THREAD_LIMIT": "1", "PATH": "/usr/local/bin:/usr/bin:/bin"},
    )
    rows = csv.DictReader(
        io.StringIO(result.stdout.decode("utf-8", "replace")),
        delimiter="\t",
        quoting=csv.QUOTE_NONE,
    )
    words, line_of = [], []
    for row in rows:
        text = (row.get("text") or "").strip()
        conf = float(row.get("conf") or -1)
        if not text or conf < 0:
            continue
        left, top = int(row["left"]) / scale, int(row["top"]) / scale
        width, height = int(row["width"]) / scale, int(row["height"]) / scale
        if text in ("«", "¢"):  # so liest die Texterkennung oft Aufzählungspunkte
            text = "•"
        words.append(Word(text, left, top, left + width, top + height, height, conf=conf))
        line_of.append((row["block_num"], row["par_num"], row["line_num"]))
    # Die Worthöhe schwankt je nach Buchstaben: als Schriftgröße zählt die Zeile.
    heights: dict[tuple, float] = {}
    for word, key in zip(words, line_of, strict=True):
        heights[key] = max(heights.get(key, 0), word.size)
    for word, key in zip(words, line_of, strict=True):
        word.size = round(heights[key] * 2) / 2
    return words


def ocr_graphics(image: Image.Image, words: list[Word], scale: float) -> list[Box]:
    """Findet in einem Scan, was kein erkannter Text ist: Zeichnungen, Fotos, Tabellenlinien."""
    ink = image.convert("L").point(lambda v: 255 if v < 160 else 0)
    draw = ImageDraw.Draw(ink)
    for word in words:
        if word.conf >= 60:
            pad = 0.15 * (word.bottom - word.top)
            draw.rectangle(
                [
                    (word.x0 - pad) * scale,
                    (word.top - pad) * scale,
                    (word.x1 + pad) * scale,
                    (word.bottom + pad) * scale,
                ],
                fill=0,
            )
    # Scanränder sind oft schwarz und zählen nicht.
    margin_x, margin_y = ink.width // 30, ink.height // 30
    ink = ink.crop((margin_x, margin_y, ink.width - margin_x, ink.height - margin_y))
    small = ink.resize((200, max(1, round(200 * ink.height / ink.width))), Image.Resampling.BOX)
    pixels = small.load()
    cells = []
    for y in range(small.height):
        columns = [x for x in range(small.width) if pixels[x, y] > 12]
        cells.append((columns[0], columns[-1]) if len(columns) >= 2 else None)

    boxes = []
    start = None
    for y, cell in enumerate([*cells, None]):
        if cell and start is None:
            start = y
        elif not cell and start is not None:
            rows = cells[start:y]
            if len(rows) >= 0.025 * small.height:
                factor = ink.width / small.width
                x0 = min(r[0] for r in rows) * factor + margin_x
                x1 = (max(r[1] for r in rows) + 1) * factor + margin_x
                boxes.append(
                    (
                        x0 / scale,
                        (start * factor + margin_y) / scale,
                        x1 / scale,
                        (y * factor + margin_y) / scale,
                    )
                )
            start = None
    return boxes


def positions(words: list[Word], width: float, height: float) -> list[list]:
    """Wortpositionen als Anteile der Seite, zum Markieren von Fundstellen."""
    return [
        [
            w.text,
            round(w.x0 / width, 4),
            round(w.top / height, 4),
            round(w.x1 / width, 4),
            round(w.bottom / height, 4),
        ]
        for w in words
    ]


def process_page(
    plumber: "pdfplumber.PDF",
    document: "pdfium.PdfDocument",
    index: int,
    target: Path,
) -> dict:
    """Verarbeitet eine Seite und legt die Bildausschnitte in target ab."""
    page = document[index]
    width, height = page.get_size()
    source, unsure, words_json, regions = "pdf", False, None, []

    plumber_page = plumber.pages[index]
    plumber_page = plumber_page.dedupe_chars()
    marks = margin_marks(plumber_page)
    plumber_page, turned, turned_areas = split_rotated(plumber_page)
    origin = plumber_page.cropbox[:2]
    words = visible_words(pdf_words(plumber_page), origin, width, height)
    turned = visible_words(turned, origin, width, height)
    text = "\n".join(text_of(line) for line in group_lines(words))
    if turned:
        text = f"{text}\n{text_of(turned)}"
    rotated = page.get_rotation() != 0
    size = (width, height)

    garbled = not rotated and is_garbled(words)
    if has_usable_text(text) and not rotated and not garbled:
        regions = visible_boxes(pdf_regions(plumber_page) + turned_areas, origin, width, height)
        words_json = positions(words + turned, *size)
    else:
        image = render(page, OCR_DPI)
        scale = image.width / width
        if garbled:
            draw = ImageDraw.Draw(image)
            for box in visible_boxes(marks, origin, width, height):
                draw.rectangle([v * scale for v in box], fill="white")
        found = ocr_words(image, scale)
        if not found and text:
            found_text = text
        else:
            found_text = "\n".join(text_of(line) for line in group_lines(found))
        source = "ocr"
        confidence = sum(w.conf for w in found) / len(found) if found else 0
        unsure = bool(found) and confidence < 80
        words, text = found, found_text
        if garbled:
            # Die PDF hat echten Text: Tabellen, Fotos und Zeichnungen kennt sie selbst. Was die
            # Texterkennung darin liest, sagt nichts darüber, wie gut der Fließtext ist.
            regions = turned_areas + visible_boxes(pdf_regions(plumber_page), origin, width, height)
            words = [w for w in found if not inside(w, regions) and not is_noise(w)]
            confidence = sum(w.conf for w in words) / len(words) if words else 0
            unsure = bool(words) and confidence < 80
        if not words or confidence < 50 or (garbled and is_garbled(words)):
            # Zu unsicher: die ganze Seite als Bild, der Text dient nur der Suche.
            log.info("Seite %s als Bild, Zuversicht %.0f", index + 1, confidence)
            words, regions, unsure = [], [(0, 0, width, height)], bool(found) or unsure
        elif not garbled:
            regions = ocr_graphics(image, found, scale)
        words_json = positions(found, width, height)

    blocks = build_blocks(words, regions, size[0])
    if not blocks:
        blocks = [{"type": "image", "box": (0, 0, *size)}]

    picture = None
    images = 0
    for block in blocks:
        box = block.pop("box")
        if block["type"] != "image":
            continue
        picture = picture or render(page, CROP_DPI)
        sx, sy = picture.width / size[0], picture.height / size[1]
        pad_x, pad_y = 12, 4  # seitlich großzügig: nichts darf abgeschnitten werden
        area = (
            max(0, int((box[0] - pad_x) * sx)),
            max(0, int((box[1] - pad_y) * sy)),
            min(picture.width, int((box[2] + pad_x) * sx) + 1),
            min(picture.height, int((box[3] + pad_y) * sy) + 1),
        )
        images += 1
        name = f"p{index + 1:05d}-{images:02d}.webp"
        crop = picture.crop(area)
        crop.save(target / name, "WEBP", quality=85)
        block.update(src=name, width=crop.width, height=crop.height)
        block["area"] = [
            round(area[0] / picture.width, 4),
            round(area[1] / picture.height, 4),
            round(area[2] / picture.width, 4),
            round(area[3] / picture.height, 4),
        ]

    return {
        "width": width,
        "height": height,
        "text": text,
        "source": source,
        "unsure": unsure,
        "blocks": blocks,
        "words": words_json,
    }


def picture_page(document: "pdfium.PdfDocument", index: int, target: Path) -> dict:
    """Ersatz, wenn eine Seite sich nicht auswerten lässt: die ganze Seite als Bild.

    So scheitert nicht wegen einer Seite das ganze Dokument. Der Text dient nur der Suche.
    """
    page = document[index]
    width, height = page.get_size()
    picture = render(page, CROP_DPI)
    name = f"p{index + 1:05d}-01.webp"
    picture.save(target / name, "WEBP", quality=85)
    try:
        text = page.get_textpage().get_text_bounded()
    except pdfium.PdfiumError:
        text = ""
    block = {
        "type": "image",
        "src": name,
        "width": picture.width,
        "height": picture.height,
        "area": [0, 0, 1, 1],
    }
    return {
        "width": width,
        "height": height,
        "text": text,
        "source": "pdf",
        "unsure": True,
        "blocks": [block],
        "words": None,
    }
