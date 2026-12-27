import io

import pdfplumber
import pdfs
import pypdfium2 as pdfium
import pytest
from test_documents import process, read, upload

from app.processing import __main__ as processing
from app.processing import extract


def page_of(app, admin, data: bytes):
    document_id = upload(admin.client, data).json()["document_id"]
    process(app)
    pages = read(admin.client, document_id)[2]
    return pages[0]["blocks"]


def test_margin_notice_is_left_out_and_contents_stay_text(app, admin):
    blocks = page_of(app, admin, pdfs.watermark_pdf())
    assert [b["type"] for b in blocks] == ["heading", "item", "item", "item", "paragraph"]
    assert blocks[3]["text"] == "12.2.5 Feuerwehr-Bedienfeld … 35"
    assert blocks[4]["text"] == "3"
    # Die Buchstaben des Vermerks tauchen nirgends auf.
    assert admin.client.get("/api/search?q=Kundennummer").json()["total"] == 0


@pytest.mark.parametrize("options", [{"tilt": 0.000001}, {"diagonal": True}])
def test_slightly_tilted_and_diagonal_marks_stay_out_of_the_text(app, admin, options):
    blocks = page_of(app, admin, pdfs.watermark_pdf(**options))
    assert [b["type"] for b in blocks if b["type"] == "image"] == []
    texts = " ".join(b.get("text", "") for b in blocks)
    assert "Allgemeines" in texts
    assert all(len(b.get("text", "")) != 1 or b["text"] == "3" for b in blocks)
    assert admin.client.get("/api/search?q=Kundennummer").json()["total"] == 0


def test_sideways_content_becomes_a_picture_and_stays_searchable(app, admin):
    blocks = page_of(app, admin, pdfs.watermark_pdf(sideways=True))
    assert "image" in [b["type"] for b in blocks]
    assert not any("Querformat" in b.get("text", "") for b in blocks)
    assert admin.client.get("/api/search?q=Schleifenimpedanz").json()["total"] == 1


@pytest.mark.parametrize(
    "options",
    [
        {"descent": -1200},
        {"descent": 0},
        {"media": "0 0 700 900", "crop": "50 40 645 882"},
        {"media": "20 30 615 872"},
    ],
)
def test_section_numbers_stay_with_their_paragraph(app, admin, options):
    blocks = page_of(app, admin, pdfs.numbered_pdf(**options))
    assert [b["type"] for b in blocks if b["type"] == "image"] == []
    texts = [b["text"] for b in blocks]
    assert len(texts) == 2
    assert texts[0].startswith("4.2.1 Die Zustaendigkeit")
    assert texts[0].endswith("dafuer ist der Betreiber.")
    assert texts[1].startswith("4.2.2 Werden Leistungen")
    assert texts[1].endswith("die Arbeit eindeutig festzulegen.")


@pytest.mark.parametrize(
    "options",
    [
        {"descent": -1200},
        {"media": "0 0 700 900", "crop": "50 40 645 882"},
        {"media": "20 30 615 872"},
    ],
)
def test_word_positions_match_the_rendered_page(tmp_path, options):
    """Aus diesen Positionen entstehen Bildausschnitte und Markierungen der Suche."""
    data = pdfs.numbered_pdf(**options)
    document = pdfium.PdfDocument(data)
    with pdfplumber.open(io.BytesIO(data)) as plumber:
        words = extract.process_page(plumber, document, 0, tmp_path)["words"]
    ink = document[0].render(scale=4).to_pil().convert("L").point(lambda v: 255 * (v < 128))
    assert len(words) > 20
    for text, x0, top, x1, bottom in words:
        box = (x0 * ink.width, top * ink.height, x1 * ink.width, bottom * ink.height)
        cell = ink.crop(tuple(round(v) for v in box))
        found = cell.getbbox()
        # Die Schrift muss die Mitte des Wortfelds treffen, nicht nur seinen Rand.
        assert found and found[1] < 0.6 * cell.height and found[3] > 0.4 * cell.height, text


def test_pages_without_free_text_do_not_stop_processing(app, admin):
    data = pdfs.pages_without_free_text_pdf()
    document_id = upload(admin.client, data).json()["document_id"]
    process(app)
    document, _, pages = read(admin.client, document_id)
    assert document["status"] == "done", document["error"]
    assert [b["type"] for b in pages[0]["blocks"]] == ["image"]
    assert [b["type"] for b in pages[1]["blocks"]] == ["image"]
    assert pages[2]["blocks"][0]["type"] == "paragraph"


def test_a_broken_page_appears_as_picture(app, admin, monkeypatch):
    original = extract.build_blocks

    def broken(words, regions, width):
        if any(w.text == "Absatz" for w in words):
            raise ValueError("Testfehler")
        return original(words, regions, width)

    monkeypatch.setattr(extract, "build_blocks", broken)
    document_id = upload(admin.client, pdfs.pages_without_free_text_pdf()).json()["document_id"]
    version_id = admin.client.get(f"/api/documents/{document_id}").json()["version_id"]
    processing.run(app.state.worker.settings, version_id)  # im Testprozess, nicht im eigenen
    document, _, pages = read(admin.client, document_id)
    assert document["status"] == "done", document["error"]
    assert [b["type"] for b in pages[2]["blocks"]] == ["image"]
    assert admin.client.get("/api/search?q=Absatz").json()["total"] == 1
