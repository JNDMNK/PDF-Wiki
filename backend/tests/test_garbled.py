import io

import pdfplumber
import pdfs
import pypdfium2 as pdfium
import pytest

from app.processing import extract
from app.processing.layout import Word


def words(text: str) -> list[Word]:
    return [Word(t, 0, 0, 1, 1, 10) for t in text.split()]


@pytest.mark.parametrize(
    "text, expected",
    [
        (
            "Be rechnun g de s Que rs c hnitt s für d en U n terve rt eiler a uf di e Be isp ie l",
            True,
        ),
        (
            "Es ist zu prüfen, ob der Schutz an jeder Stelle so wirkt, um im Fehlerfall"
            " nach 5 s bei 16 A und 30 mA ab zu schalten. Die Leiter L und N und PE bleiben.",
            False,
        ),
        ("Dabei ist l die Länge und s der Querschnitt.", False),
    ],
)
def test_torn_words_are_recognised(text, expected):
    assert extract.is_garbled(words(text)) is expected


def torn_words(found: list[Word]) -> list[Word]:
    pieces = []
    for word in found:
        step = (word.x1 - word.x0) / len(word.text)
        for index, char in enumerate(word.text):
            x = word.x0 + index * step
            pieces.append(Word(char, x, word.top, x + step * 0.5, word.bottom, word.size))
    return pieces


def test_torn_page_is_read_from_the_picture(tmp_path, monkeypatch):
    original = extract.pdf_words
    monkeypatch.setattr(extract, "pdf_words", lambda page: torn_words(original(page)))
    data = pdfs.text_pdf()
    with pdfplumber.open(io.BytesIO(data)) as plumber:
        page = extract.process_page(plumber, pdfium.PdfDocument(data), 0, tmp_path)
    assert page["source"] == "ocr"
    assert not extract.is_garbled(words(page["text"]))
    assert len(max(page["text"].split(), key=len)) > 8


def test_bad_graphics_search_does_not_turn_a_torn_page_into_a_picture(tmp_path, monkeypatch):
    original = extract.pdf_words
    monkeypatch.setattr(extract, "pdf_words", lambda page: torn_words(original(page)))
    monkeypatch.setattr(extract, "ocr_graphics", lambda image, words, scale: [(0, 0, 999, 999)])
    data = pdfs.text_pdf()
    with pdfplumber.open(io.BytesIO(data)) as plumber:
        page = extract.process_page(plumber, pdfium.PdfDocument(data), 0, tmp_path)
    assert page["source"] == "ocr"
    assert any(b["type"] == "paragraph" for b in page["blocks"])
