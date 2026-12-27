import pdfs
import pytest
from test_documents import process, upload

from app.compare import Token, diff, page_pairs

FIRST = [
    "Die Abschaltzeit betraegt hoechstens 0,4 Sekunden im Netz.",
    "Jeder Stromkreis braucht einen Schutzleiter.",
]
SECOND = [
    "Die Abschaltzeit betraegt hoechstens 0,2 Sekunden im Netz.",
    "Jeder Stromkreis braucht einen Schutzleiter.",
]
EXTRA = ["Diese Seite ist neu hinzugekommen und handelt von Messungen."]
LAST = ["Zum Schluss folgt der Hinweis zur Pruefung der Anlage."]


@pytest.fixture
def editions(app, admin):
    old = upload(admin.client, pdfs.edition_pdf([FIRST, LAST]), "norm.pdf").json()
    process(app)
    url = f"/api/documents/{old['document_id']}"
    new = upload(
        admin.client,
        pdfs.edition_pdf([SECOND, EXTRA, LAST], circle_on=3),
        "norm-neu.pdf",
        document_id=old["document_id"],
    ).json()
    process(app)
    return url, old["version_id"], new["version_id"]


def test_new_edition_waits_for_review(admin, make_user, editions):
    url, old, new = editions
    reader = make_user("eva")
    assert admin.client.get(url).json()["version_id"] == old
    assert [v["id"] for v in reader.client.get(url).json()["versions"]] == [old]
    assert reader.client.get(f"{url}/versions/{new}/pages").status_code == 404
    assert reader.client.get(f"{url}/compare?old={old}&new={new}").status_code == 404
    search = "/api/search?q=hinzugekommen&old=true"
    assert admin.client.get(search).json()["total"] == 0
    third = upload(admin.client, pdfs.columns_pdf(), document_id=int(url.rsplit("/", 1)[1]))
    assert third.status_code == 409
    assert admin.client.patch(url, json={"current_version_id": new}).status_code == 409


def test_compare_marks_changed_words_new_pages_and_drawings(admin, editions):
    url, old, new = editions
    pages = admin.client.get(f"{url}/compare?old={old}&new={new}").json()["pages"]
    assert [(p["old"], p["new"], p["status"]) for p in pages] == [
        (1, 1, "changed"),
        (None, 2, "added"),
        (2, 3, "changed"),
    ]
    # Nur der geänderte Wert ist markiert, auf beiden Seiten.
    assert len(pages[0]["removed"]) == 1 and len(pages[0]["added"]) == 1
    # Gleicher Text, aber neue Zeichnung
    assert pages[2]["graphic"] and not pages[2]["added"]
    # Zweiter Aufruf kommt aus dem Zwischenspeicher.
    assert admin.client.get(f"{url}/compare?old={old}&new={new}").json()["pages"] == pages


def test_replacing_keeps_history_and_takes_notes_along(admin, make_user, editions):
    url, old, new = editions
    reader = make_user("eva")
    base = {"version_id": old, "page": 1}
    for body, quote in (("bleibt", "Schutzleiter"), ("passt nicht mehr", "0,4 Sekunden")):
        note = {**base, "body": body, "quote": quote, "visibility": "private"}
        assert reader.client.post(f"{url}/notes", json=note).status_code == 200

    assert reader.client.post(f"{url}/versions/{new}/accept", json={}).status_code == 403
    assert admin.client.post(f"{url}/versions/{new}/accept", json={}).json() == {"notes": 1}

    document = reader.client.get(url).json()
    assert document["version_id"] == new and document["version_count"] == 2
    assert reader.client.get(f"{url}/versions/{old}/file").status_code == 200
    notes = reader.client.get(f"{url}/notes").json()
    assert sorted((n["version_id"], n["body"]) for n in notes) == [
        (old, "bleibt"),
        (old, "passt nicht mehr"),
        (new, "bleibt"),
    ]
    assert admin.client.delete(f"{url}/versions/{old}").status_code == 409


def test_discarding_removes_the_candidate(admin, settings, editions):
    url, old, new = editions
    assert admin.client.delete(f"{url}/versions/{new}").status_code == 200
    assert [v["id"] for v in admin.client.get(url).json()["versions"]] == [old]
    assert len(list((settings.data_dir / "files").glob("*.pdf"))) == 1
    assert not settings.derived_path(new).exists()


def test_large_documents_compare_quickly():
    words = [f"wort{i}" for i in range(400)]

    def edition(change: int):
        found = []
        for page in range(1, 301):
            for line in range(40):
                text = [words[(page * 7 + line + k) % 400] for k in range(10)]
                if line == change:
                    text[3] = "anders"
                found.append([Token(t, page, [[0, 0, 1, 1]]) for t in text])
        return found

    removed, added, same = diff(edition(-1), edition(5))
    assert len(added) == 300 and len(removed) == 300
    assert page_pairs(300, 300, same) == [(n, n) for n in range(1, 301)]
