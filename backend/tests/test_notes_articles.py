import pdfs
import pytest
from conftest import browser
from test_documents import process, upload

from app import db
from app.routes.notes import quote_boxes


@pytest.fixture
def document(app, admin):
    document_id = upload(admin.client, pdfs.search_pdf(), "suche.pdf").json()["document_id"]
    process(app)
    return admin.client.get(f"/api/documents/{document_id}").json()


def note(client, document, body="Merkzettel Sonderfall", **extra):
    data = {"version_id": document["version_id"], "page": 1, "body": body, **extra}
    return client.post(f"/api/documents/{document['id']}/notes", json=data)


def find(client, query, **params):
    return client.get("/api/search", params={"q": query, **params}).json()


def test_private_notes_stay_private_even_in_counts(app, admin, make_user, document):
    eva = make_user("eva")
    note_id = note(eva.client, document, "Geheimwort Zitronenfalter").json()["id"]
    assert find(eva.client, "zitronenfalter")["total"] == 1
    for other in (admin.client,):
        assert find(other, "zitronenfalter") == {"total": 0, "documents": [], "articles": []}
        assert other.get(f"/api/documents/{document['id']}/notes").json() == []
        change = {"body": "x", "visibility": "all"}
        assert other.patch(f"/api/notes/{note_id}", json=change).status_code == 404
        assert other.delete(f"/api/notes/{note_id}").status_code == 404


def test_shared_notes_are_visible_and_only_the_owner_edits(admin, make_user, document):
    eva = make_user("eva")
    note_id = note(admin.client, document, "Gelber Zettel", visibility="all").json()["id"]
    [hit] = find(eva.client, "gelber zettel")["documents"]
    assert hit["notes"][0]["page"] == 1
    assert len(eva.client.get(f"/api/documents/{document['id']}/notes").json()) == 1
    change = {"body": "x", "visibility": "all"}
    assert eva.client.patch(f"/api/notes/{note_id}", json=change).status_code == 403
    assert admin.client.delete(f"/api/notes/{note_id}").status_code == 200
    assert find(eva.client, "gelber zettel")["total"] == 0


def test_note_survives_reprocessing_and_is_found_again(app, admin, document):
    note(admin.client, document, quote="Schutzmaßnahme", prefix="Jede ", suffix=" ist zu")
    url = f"/api/documents/{document['id']}"
    [before] = admin.client.get(f"{url}/notes").json()
    assert before["boxes"]
    admin.client.post(f"{url}/versions/{document['version_id']}/reprocess")
    process(app)
    [after] = admin.client.get(f"{url}/notes").json()
    assert after["boxes"] == before["boxes"]
    assert after["quote"] == "Schutzmaßnahme"


def test_surrounding_text_picks_the_right_place():
    words = [
        ["der", 0, 0, 1, 1],
        ["FI", 1, 0, 2, 1],
        ["und", 2, 0, 3, 1],
        ["der", 0, 1, 1, 2],
        ["FI", 1, 1, 2, 2],
        ["löst", 2, 1, 3, 2],
    ]
    assert quote_boxes(words, "FI", "der ", " löst") == [[1, 1, 2, 2]]
    assert quote_boxes(words, "gibt es nicht", "", "") == []


def create(client, title="Mein Beitrag", parent=None):
    return client.post("/api/articles", json={"title": title, "parent_id": parent}).json()["id"]


def save(client, article_id, body, title="Mein Beitrag"):
    seq = client.get(f"/api/articles/{article_id}").json()["seq"]
    return client.put(
        f"/api/articles/{article_id}/draft", json={"title": title, "body": body, "seq": seq}
    )


def test_drafts_are_invisible_to_readers_until_published(admin, make_user):
    eva = make_user("eva")
    article_id = create(admin.client)
    save(admin.client, article_id, "Erster Kolibri")
    url = f"/api/articles/{article_id}"
    assert eva.client.get(url).status_code == 404
    assert eva.client.get("/api/articles").json() == []
    assert find(eva.client, "kolibri")["articles"] == []

    admin.client.post(f"{url}/publish")
    assert eva.client.get(url).json()["body"] == "Erster Kolibri"
    assert find(eva.client, "kolibri", kind="article")["articles"][0]["id"] == article_id

    save(admin.client, article_id, "Geheime Änderung")
    seen = eva.client.get(url).json()
    assert seen["body"] == "Erster Kolibri" and "draft_body" not in seen
    assert (
        eva.client.put(f"{url}/draft", json={"title": "x", "body": "y", "seq": 1}).status_code
        == 403
    )


def test_history_can_be_restored_and_parallel_edits_are_noticed(admin):
    article_id = create(admin.client)
    url = f"/api/articles/{article_id}"
    save(admin.client, article_id, "Version eins")
    admin.client.post(f"{url}/publish")
    save(admin.client, article_id, "Version zwei")
    stale = admin.client.put(f"{url}/draft", json={"title": "x", "body": "y", "seq": 1})
    assert stale.status_code == 409
    oldest = admin.client.get(f"{url}/revisions").json()[-1]
    admin.client.post(f"{url}/revisions/{oldest['id']}/restore")
    assert admin.client.get(url).json()["draft_body"] == "Version eins"


def test_links_show_up_at_the_target(admin, document):
    target = create(admin.client, "Ziel")
    source = create(admin.client, "Quelle")
    save(
        admin.client,
        source,
        f"[a](/dokument/{document['id']}?seite=2) [b](/beitrag/{target})",
        "Quelle",
    )
    admin.client.post(f"/api/articles/{source}/publish")
    for url in (f"/api/documents/{document['id']}", f"/api/articles/{target}"):
        assert admin.client.get(url).json()["backlinks"] == [{"id": source, "title": "Quelle"}]


def test_subpages_tags_and_no_loops(admin):
    parent = create(admin.client, "Bereich")
    child = create(admin.client, "Unterseite", parent)
    assert admin.client.get(f"/api/articles/{parent}").json()["children"][0]["id"] == child
    loop = admin.client.patch(f"/api/articles/{parent}", json={"parent_id": child, "tags": []})
    assert loop.status_code == 409
    admin.client.patch(f"/api/articles/{child}", json={"parent_id": parent, "tags": ["KNX"]})
    admin.client.post(f"/api/articles/{child}/publish")
    tag = admin.client.get("/api/tags").json()[0]
    assert tag["articles"] == 1
    assert find(admin.client, "knx", tag=tag["id"])["articles"][0]["id"] == child


def test_images_are_checked_and_private(app, admin):
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
    url = admin.client.put("/api/assets", content=png).json()["url"]
    assert admin.client.get(url).content == png
    assert browser(app).get(url).status_code == 401
    assert admin.client.put("/api/assets", content=b"<svg onload=alert(1)>").status_code == 415


def test_trashed_article_disappears_from_search(admin):
    article_id = create(admin.client)
    save(admin.client, article_id, "Eisvogel")
    admin.client.post(f"/api/articles/{article_id}/publish")
    admin.client.delete(f"/api/articles/{article_id}")
    assert find(admin.client, "eisvogel")["articles"] == []
    assert admin.client.delete(f"/api/articles/{article_id}/permanent").status_code == 200
    with db.connect(admin.client.app.state.settings.database_path) as connection:
        assert not connection.execute("SELECT 1 FROM search_entries").fetchone()
