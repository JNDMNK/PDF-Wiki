import pdfs
import pytest
from test_documents import process, read, upload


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
