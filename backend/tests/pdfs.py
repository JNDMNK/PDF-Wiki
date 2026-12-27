"""Erzeugt Test-PDFs. Keine echten Dokumente im Repository."""

import io
from pathlib import Path

import reportlab
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

WIDTH, HEIGHT = A4


def _finish(draw, **metadata) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, invariant=1)
    if metadata.get("title"):
        pdf.setTitle(metadata["title"])
    draw(pdf)
    pdf.save()
    return buffer.getvalue()


def _lines(pdf, x, y, lines, font="Helvetica", size=11, leading=15):
    pdf.setFont(font, size)
    for line in lines:
        pdf.drawString(x, y, line)
        y -= leading
    return y


def text_pdf(marker: str = "A") -> bytes:
    """Überschriften, Trennung am Zeilenende, Tabelle, Formel und Zeichnung."""

    def draw(pdf):
        y = HEIGHT - 60
        y = _lines(pdf, 60, y, ["VDE 0100-410 Testnorm"], "Helvetica-Bold", 18, 22)
        y = _lines(pdf, 60, y, ["Ausgabe 2018-10", ""], size=11)
        y = _lines(pdf, 60, y, ["4.1 Schutzmaßnahmen"], "Helvetica-Bold", 13, 22)
        y = _lines(
            pdf,
            60,
            y,
            [
                f"Dieser erfundene Text {marker} beschreibt, wie ein Leitungsschutz-",
                "schalter ausgewählt wird. Er dient nur zum Prüfen der App und",
                "enthält keine echten Vorgaben. Ein- und Ausschalten ist möglich.",
                "",
            ],
        )
        # Tabelle mit Linien
        top = y
        for row, cells in enumerate([("Netz", "Zeit"), ("TN", "0,4 s"), ("TT", "0,2 s")]):
            pdf.drawString(70, top - 14 - row * 20, cells[0])
            pdf.drawString(200, top - 14 - row * 20, cells[1])
        for row in range(4):
            pdf.line(60, top - row * 20, 300, top - row * 20)
        for x in (60, 190, 300):
            pdf.line(x, top, x, top - 60)
        y = top - 90
        y = _lines(pdf, 60, y, ["Danach folgt wieder ein gewöhnlicher Satz im Text.", ""])
        y = _lines(pdf, 60, y, ["Zs x Ia ≤ U0 = 230 V"])
        pdf.showPage()
        _lines(pdf, 60, HEIGHT - 60, ["5 Zeichnung"], "Helvetica-Bold", 14, 24)
        pdf.circle(200, HEIGHT - 250, 60)
        pdf.rect(300, HEIGHT - 310, 120, 120)
        pdf.line(260, HEIGHT - 250, 300, HEIGHT - 250)
        pdf.drawString(180, HEIGHT - 253, "M 3~")
        _lines(pdf, 60, HEIGHT - 380, ["Unter der Zeichnung steht noch eine Erklärung dazu."])
        pdf.showPage()

    return _finish(draw)


def columns_pdf() -> bytes:
    """Zweispaltiger Fließtext."""

    def draw(pdf):
        left = [f"links {i:02d} fließt der Text in der Spalte" for i in range(1, 13)]
        right = [f"rechts {i:02d} steht die zweite Spalte dazu" for i in range(1, 13)]
        _lines(pdf, 50, HEIGHT - 80, left)
        _lines(pdf, 315, HEIGHT - 80, right)
        pdf.showPage()

    return _finish(draw)


def borderless_table_pdf() -> bytes:
    def draw(pdf):
        _lines(pdf, 60, HEIGHT - 60, ["Vor der Liste steht ein ganz normaler Satz ohne Zahlen."])
        for row, cells in enumerate(
            [("Querschnitt", "Strom", "Laenge"), ("1,5", "16", "18"), ("2,5", "20", "27")]
        ):
            for x, cell in zip((60, 220, 380), cells, strict=True):
                pdf.drawString(x, HEIGHT - 100 - row * 16, cell)
        pdf.showPage()

    return _finish(draw)


def scan_pdf() -> bytes:
    """Ein "Scan": nur ein Bild, kein Text."""
    image = Image.new("L", (1654, 2339), 255)
    draw = ImageDraw.Draw(image)
    # Schrift mit Umlauten (liegt reportlab bei)
    font = str(Path(reportlab.__file__).parent / "fonts" / "Vera.ttf")
    big = ImageFont.truetype(font, 72)
    normal = ImageFont.truetype(font, 40)
    draw.text((150, 150), "Gescanntes Handbuch", font=big, fill=0)
    for i, line in enumerate(
        [
            "Die Schutzmaßnahme wird vor der Inbetriebnahme geprüft.",
            "Der Leitungsschutzschalter befindet sich im Verteiler.",
            "Dieses Dokument wurde nur für Tests erzeugt.",
        ]
    ):
        draw.text((150, 320 + i * 70), line, font=normal, fill=0)
    draw.ellipse((400, 900, 800, 1300), outline=0, width=8)
    draw.rectangle((900, 900, 1300, 1300), outline=0, width=8)
    buffer = io.BytesIO()
    image.save(buffer, "PDF", resolution=200)
    return buffer.getvalue()


def search_pdf() -> bytes:
    """Alle Suchbeispiele aus dem Auftrag."""

    def draw(pdf):
        _lines(
            pdf,
            60,
            HEIGHT - 60,
            [
                "Der Leitungsschutz-",
                "schalter schützt die Leitung.",
                "Jede Schutzmaßnahme ist zu prüfen.",
                "Ein FI schützt Personen, PE ist der Schutzleiter im TN System.",
                "Maßgeblich ist VDE 0100-410 in der jeweils gültigen Fassung.",
                "Der Filter und die Pumpe bleiben außen vor.",
            ],
        )
        pdf.showPage()
        _lines(pdf, 60, HEIGHT - 60, ["Auf der zweiten Seite steht nochmal ein Schutzschalter."])
        pdf.showPage()

    return _finish(draw)


def watermark_pdf(sideways: bool = False, tilt: float = 0, diagonal: bool = False) -> bytes:
    """Verzeichnisseite mit senkrechtem Download-Vermerk am Rand, wie bei gekauften Normen."""

    def draw(pdf):
        pdf.setFont("Helvetica-Oblique", 8)
        pdf.saveState()
        # tilt: manche Programme speichern die Drehung nicht exakt als 90 Grad.
        pdf.transform(tilt, 1, -1, tilt, 30, 100)
        pdf.drawString(0, 0, "Muster-Download-Vermerk Beispiel GmbH Kundennummer 0000000")
        pdf.restoreState()
        _lines(pdf, 70, HEIGHT - 60, ["Inhalt"], size=14)
        entries = ["12.2.1  Allgemeines", "12.2.2  Anzeige", "12.2.5  Feuerwehr-Bedienfeld"]
        for index, title in enumerate(entries):
            y = HEIGHT - 90 - index * 18
            pdf.setFont("Helvetica", 11)
            pdf.drawString(120, y, title)
            end = 120 + pdf.stringWidth(title, "Helvetica", 11)
            pdf.drawString(end, y, "." * int((505 - end) / pdf.stringWidth(".", "Helvetica", 11)))
            pdf.drawString(515, y, str(33 + index))
        pdf.drawString(515, 40, "3")
        if diagonal:
            pdf.saveState()
            pdf.translate(150, 500)
            pdf.rotate(45)
            pdf.setFont("Helvetica", 40)
            pdf.drawString(0, 0, "Probeabzug")
            pdf.restoreState()
        if sideways:
            pdf.saveState()
            pdf.translate(300, 150)
            pdf.rotate(90)
            pdf.setFont("Helvetica", 11)
            pdf.drawString(0, 0, "Querformat Messwerte Schleifenimpedanz")
            pdf.restoreState()
        pdf.showPage()

    return _finish(draw)


def edition_pdf(pages: list[list[str]], circle_on: int | None = None) -> bytes:
    """Zum Vergleichen: je Seite ein paar Zeilen, wahlweise mit einer Zeichnung."""

    def draw(pdf):
        for number, lines in enumerate(pages, 1):
            _lines(pdf, 60, HEIGHT - 60, lines)
            if number == circle_on:
                pdf.circle(200, 300, 60)
            pdf.showPage()

    return _finish(draw)


def numbered_pdf(descent: int = -200, media: str = "0 0 595 842", crop: str = "") -> bytes:
    """Nummerierte Absätze von Hand geschrieben: Fließtext mit frei wählbarer Unterlänge.

    Die Nummern haben eine eigene Schrift mit richtigen Angaben, wie in manchen Normen.
    """
    lines = [
        (
            700,
            "4.2.1",
            "Die Zustaendigkeit ist vor Beginn festzulegen und schriftlich",
            "dafuer ist der",
        ),
        (674, "", "Betreiber.", ""),
        (652, "4.2.2", "Werden Leistungen geteilt, sind die Schnittstellen fuer die", ""),
        (639, "", "Arbeit eindeutig festzulegen.", ""),
    ]
    content = []
    for y, number, text, more in lines:
        if number:
            content.append(f"BT /F2 11 Tf 70 {y} Td ({number}) Tj ET")
        content.append(f"BT /F1 11 Tf {105 if number else 70} {y} Td ({text}) Tj ET")
        if more:
            content.append(f"BT /F1 11 Tf 70 {y - 13} Td ({more}) Tj ET")
    stream = "\n".join(content)
    widths = " ".join(["500"] * 95)

    def font(name: str, below: int) -> str:
        return (
            f"<< /Type /Font /Subtype /Type1 /BaseFont /{name} /FirstChar 32 /LastChar 126 "
            f"/Widths [{widths}] /FontDescriptor << /Type /FontDescriptor /FontName /{name} "
            f"/Flags 32 /FontBBox [0 {below} 1000 900] /Ascent 900 /Descent {below} "
            "/CapHeight 700 /ItalicAngle 0 /StemV 80 >> >>"
        )

    boxes = f"/MediaBox [{media}]" + (f" /CropBox [{crop}]" if crop else "")
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R {boxes} "
        "/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
        font("Fliesstext", descent),
        font("Nummern-Bold", -200),
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    trailer = f"<< /Size {len(objects) + 1} /Root 1 0 R >>"
    return out + f"trailer\n{trailer}\nstartxref\n{xref}\n%%EOF".encode()


def pages_without_free_text_pdf() -> bytes:
    """Eine leere Seite, eine nur mit Tabelle und eine mit normalem Text."""

    def draw(pdf):
        pdf.showPage()
        rows = [["Stromkreis", "Nennstrom", "Querschnitt"], ["Herd", "16 A", "2,5 mm2"]]
        for index, row in enumerate(rows):
            for column, cell in enumerate(row):
                pdf.rect(60 + column * 150, 700 - index * 24, 150, 24)
                pdf.drawString(66 + column * 150, 708 - index * 24, cell)
        pdf.showPage()
        _lines(pdf, 60, HEIGHT - 60, ["Ein ganz normaler Absatz mit genug Text zum Lesen."])
        pdf.showPage()

    return _finish(draw)
