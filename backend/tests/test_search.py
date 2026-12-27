import pdfs
import pytest
from test_documents import process, upload

from app.search import parse


@pytest.fixture
def document(app, admin):
    document_id = upload(admin.client, pdfs.search_pdf(), "suche.pdf").json()["document_id"]
    process(app)
    admin.client.patch(f"/api/documents/{document_id}", json={"tags": ["Photovoltaik"]})
    return document_id


def find(client, query, **params):
    response = client.get("/api/search", params={"q": query, **params})
    assert response.status_code == 200, response.text
    return response.json()["documents"]


@pytest.mark.parametrize(
    "query",
    [
        "schutzschalter",  # Wortteil
        "Leitungsschutzschalter",  # am Zeilenende getrennt
        "schutzmassnahme",  # ß
        "schuetzt",  # Umlaut ausgeschrieben
        "schützt",
        "FI",  # kurze Begriffe
        "PE",
        "TN",
        "VDE 0100-410",  # Schreibweisen der Nummer
        "0100 410",
        "vde 0100-410",
        '"Schutzleiter im TN System"',  # genaue Wortgruppe
        "photovoltaik",  # Tag
        "photovoltaik schutzschalter",  # Tag und Seitentext zusammen
        "suche",  # Titel
    ],
)
def test_examples_from_the_order_are_found(admin, document, query):
    assert [d["id"] for d in find(admin.client, query)] == [document], query


@pytest.mark.parametrize(
    "query",
    ['"TN Schutzleiter"', "0100 999", "xyz", "Tn0", '"Leitung schützt die"', "", '""', "-"],
)
def test_no_false_hits(admin, document, query):
    assert find(admin.client, query) == []


def test_short_terms_match_whole_words_only(admin, document):
    [hit] = find(admin.client, "FI")
    assert hit["hits"] == 1  # nicht in "Filter"


def test_results_show_page_snippet_and_count(admin, document):
    [hit] = find(admin.client, "schutzschalter")
    assert hit["hits"] == 2 and hit["pages_with_hits"] == 2
    first = hit["results"][0]
    assert first["page"] == 1
    marked = [first["snippet"][a:b] for a, b in first["marks"]]
    assert marked == ["schutzschalter"]
    [hit] = find(admin.client, "schutzmassnahme")
    result = hit["results"][0]
    assert result["snippet"][slice(*result["marks"][0])] == "Schutzmaßnahme"


def test_positions_for_the_original_view(admin, document):
    version = admin.client.get(f"/api/documents/{document}").json()["version_id"]
    url = f"/api/documents/{document}/versions/{version}/hits"
    hits = admin.client.get(url, params={"q": "Leitungsschutzschalter"}).json()
    assert [h["page"] for h in hits] == [1]
    assert len(hits[0]["boxes"]) == 2  # beide Hälften des getrennten Worts
    hits = admin.client.get(url, params={"q": "schutzschalter"}).json()
    assert [h["page"] for h in hits] == [1, 2]
    assert all(0 <= v <= 1 for h in hits for box in h["boxes"] for v in box)


def test_tables_are_searchable_but_never_quoted_as_text(app, admin):
    upload(admin.client, pdfs.borderless_table_pdf())
    process(app)
    [hit] = find(admin.client, "Querschnitt")
    assert hit["results"][0]["snippet"] is None


def test_filters_trash_and_replaced_editions(app, admin, document):
    tag = admin.client.get("/api/tags").json()[0]["id"]
    assert find(admin.client, "schutzschalter", tag=tag)
    assert find(admin.client, "schutzschalter", tag=999) == []

    new = upload(admin.client, pdfs.columns_pdf(), document_id=document).json()
    process(app)
    admin.client.post(f"/api/documents/{document}/versions/{new['version_id']}/accept", json={})
    assert find(admin.client, "schutzschalter") == []
    [hit] = find(admin.client, "schutzschalter", old=True)
    assert hit["results"][0]["old"] is True

    admin.client.delete(f"/api/documents/{document}")
    assert find(admin.client, "schutzschalter", old=True) == []


def test_renaming_tags_updates_the_index(admin, document):
    tag = admin.client.get("/api/tags").json()[0]["id"]
    admin.client.patch(f"/api/tags/{tag}", json={"name": "KNX"})
    assert find(admin.client, "knx")
    assert find(admin.client, "photovoltaik") == []
    admin.client.delete(f"/api/tags/{tag}")
    assert find(admin.client, "knx") == []


def test_number_groups_are_one_term():
    assert [t.text for t in parse("VDE 0100 410")] == ["vde", "0100 410"]
    assert [t.text for t in parse('FI "Schutz  Maßnahme"')] == ["fi", "schutz massnahme"]
