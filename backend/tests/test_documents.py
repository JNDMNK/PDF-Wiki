import json

import pdfs
from conftest import browser

from app import db


def upload(client, data: bytes, name="datei.pdf", document_id=None):
    params = {"filename": name}
    if document_id:
        params["document_id"] = document_id
    return client.put("/api/upload", params=params, content=data)


def process(app):
    while app.state.worker.run_next():
        pass


def read(client, document_id):
    document = client.get(f"/api/documents/{document_id}").json()
    base = f"/api/documents/{document_id}/versions/{document['version_id']}"
    return document, base, client.get(f"{base}/pages").json()


def texts(pages):
    return " ".join(b.get("text", "") for p in pages for b in p["blocks"])


def test_text_pdf_becomes_a_readable_page(app, admin):
    done = upload(admin.client, pdfs.text_pdf(), "norm.pdf")
    assert done.status_code == 200, done.text
    process(app)
    document, base, pages = read(admin.client, done.json()["document_id"])
    assert document["status"] == "done", document["error"]
    assert document["number"] == "VDE 0100-410"
    assert document["title"] == "norm"  # Name der hochgeladenen Datei
    assert document["versions"][0]["issue_date"] == "2018-10"
    assert [p["source"] for p in pages] == ["pdf", "pdf"]

    text = texts(pages)
    assert "Leitungsschutzschalter ausgewählt" in text  # Trennung aufgehoben
    assert "Ein- und Ausschalten" in text
    # Tabelle, Formel und Zeichnung erscheinen nie als Text
    for dangerous in ("0,4 s", "0,2 s", "230 V", "M 3~"):
        assert dangerous not in text
    images = [b for p in pages for b in p["blocks"] if b["type"] == "image"]
    assert len(images) >= 3
    picture = admin.client.get(f"{base}/images/{images[0]['src']}")
    assert picture.headers["content-type"] == "image/webp"
    contents = admin.client.get(f"{base}/contents").json()
    assert {"page": 1, "level": 2, "text": "4.1 Schutzmaßnahmen"} in contents


def test_table_without_lines_stays_an_image(app, admin):
    document_id = upload(admin.client, pdfs.borderless_table_pdf()).json()["document_id"]
    process(app)
    _, _, pages = read(admin.client, document_id)
    assert "ganz normaler Satz" in texts(pages)
    for value in ("1,5", "2,5", "Querschnitt"):
        assert value not in texts(pages)
    assert any(b["type"] == "image" for b in pages[0]["blocks"])


def test_two_columns_are_read_one_after_the_other(app, admin):
    document_id = upload(admin.client, pdfs.columns_pdf()).json()["document_id"]
    process(app)
    _, _, pages = read(admin.client, document_id)
    text = texts(pages)
    assert text.index("links 12") < text.index("rechts 01")


def test_scan_gets_text_recognition(app, admin):
    document_id = upload(admin.client, pdfs.scan_pdf(), "scan.pdf").json()["document_id"]
    process(app)
    document, _, pages = read(admin.client, document_id)
    assert document["status"] == "done", document["error"]
    assert pages[0]["source"] == "ocr"
    for word in ("Leitungsschutzschalter", "Schutzmaßnahme", "geprüft"):
        assert word in texts(pages)
    assert any(b["type"] == "image" for b in pages[0]["blocks"]), "Zeichnung fehlt"
    with db.connect(app.state.settings.database_path) as connection:
        words = json.loads(connection.execute("SELECT words FROM pages").fetchone()[0])
    assert all(0 <= value <= 1 for word in words for value in word[1:])


def test_original_file_is_unchanged(app, admin):
    data = pdfs.text_pdf()
    document_id = upload(admin.client, data, "norm.pdf").json()["document_id"]
    process(app)
    _, base, _ = read(admin.client, document_id)
    assert admin.client.get(f"{base}/file").content == data
    part = admin.client.get(f"{base}/file", headers={"Range": "bytes=0-7"})
    assert part.status_code == 206 and part.content == data[:8]


def test_files_are_invisible_without_login(app, admin):
    document_id = upload(admin.client, pdfs.text_pdf()).json()["document_id"]
    process(app)
    _, base, pages = read(admin.client, document_id)
    image = next(b for p in pages for b in p["blocks"] if b["type"] == "image")
    stranger = browser(app)
    for path in (f"{base}/file", f"{base}/images/thumb.webp", f"{base}/images/{image['src']}"):
        assert stranger.get(path).status_code == 401
    assert admin.client.get(f"{base}/images/..%2f..%2fdb%2fwiki.sqlite3").status_code == 404


def test_duplicates_are_reported(app, admin):
    first = upload(admin.client, pdfs.text_pdf()).json()
    again = upload(admin.client, pdfs.text_pdf(), "anderer-name.pdf")
    assert again.status_code == 409
    assert again.json()["document_id"] == first["document_id"]


def test_wrong_and_oversized_files_are_refused(app, admin):
    assert upload(admin.client, b"<html>keine PDF</html>").status_code == 415
    app.state.settings.max_upload_mb = 1
    assert upload(admin.client, b"%PDF-1.7\n" + b"x" * 2_000_000).status_code == 413
    assert not list((app.state.settings.data_dir / "tmp").glob("*"))


def test_large_requests_elsewhere_are_refused(admin):
    response = admin.client.post("/api/admin/invites", content=b"x" * 2_000_000)
    assert response.status_code == 413


def test_broken_pdf_gets_an_understandable_error_and_retry(app, admin):
    done = upload(admin.client, b"%PDF-1.7\nkaputt").json()
    process(app)
    document, base, _ = read(admin.client, done["document_id"])
    assert document["status"] == "error"
    assert "beschädigt" in document["error"]
    assert admin.client.post(f"{base}/reprocess").status_code == 200
    assert read(admin.client, done["document_id"])[0]["status"] == "waiting"


def test_interrupted_jobs_continue_after_restart(app, admin):
    document_id = upload(admin.client, pdfs.columns_pdf()).json()["document_id"]
    with db.connect(app.state.settings.database_path) as connection:
        connection.execute("UPDATE versions SET status = 'processing'")
    app.state.worker.requeue_interrupted()
    process(app)
    assert read(admin.client, document_id)[0]["status"] == "done"


def test_new_edition_replaces_the_old_one_which_stays_readable(app, admin):
    first = upload(admin.client, pdfs.text_pdf("A")).json()
    process(app)
    second = upload(admin.client, pdfs.text_pdf("B"), document_id=first["document_id"]).json()
    process(app)
    url = f"/api/documents/{first['document_id']}"
    admin.client.post(f"{url}/versions/{second['version_id']}/accept", json={})
    document = admin.client.get(url).json()
    assert document["version_id"] == second["version_id"]
    assert document["version_count"] == 2
    old = f"/api/documents/{first['document_id']}/versions/{first['version_id']}"
    assert "Text A" in texts(admin.client.get(f"{old}/pages").json())


def test_own_titles_are_not_overwritten(app, admin):
    document_id = upload(admin.client, pdfs.text_pdf()).json()["document_id"]
    admin.client.patch(f"/api/documents/{document_id}", json={"title": "Mein Titel"})
    process(app)
    assert read(admin.client, document_id)[0]["title"] == "Mein Titel"


def test_readers_may_read_but_not_change(app, admin, make_user):
    document_id = upload(admin.client, pdfs.columns_pdf()).json()["document_id"]
    process(app)
    reader = make_user("eva", "reader")
    assert read(reader.client, document_id)[0]["status"] == "done"
    base = f"/api/documents/{document_id}"
    assert upload(reader.client, pdfs.text_pdf()).status_code == 403
    assert reader.client.patch(base, json={"title": "x"}).status_code == 403
    assert reader.client.delete(base).status_code == 403
    assert reader.client.get("/api/documents?trash=true").status_code == 403
    admin.client.delete(base)
    assert reader.client.get(base).status_code == 404


def test_trash_restore_and_permanent_delete(app, admin, make_user):
    editor = make_user("edi", "editor")
    done = upload(editor.client, pdfs.columns_pdf()).json()
    process(app)
    base = f"/api/documents/{done['document_id']}"
    assert editor.client.delete(f"{base}/permanent").status_code == 403
    assert admin.client.delete(f"{base}/permanent").status_code == 409
    editor.client.delete(base)
    assert editor.client.get("/api/documents").json() == []
    assert len(editor.client.get("/api/documents?trash=true").json()) == 1
    assert editor.client.post(f"{base}/restore").status_code == 200
    editor.client.delete(base)
    assert admin.client.delete(f"{base}/permanent").status_code == 200
    assert not list((app.state.settings.data_dir / "files").glob("*"))


def test_tags_can_be_renamed_and_merged(app, admin):
    document_id = upload(admin.client, pdfs.columns_pdf()).json()["document_id"]
    base = f"/api/documents/{document_id}"
    admin.client.patch(base, json={"tags": ["KNX", "Photovoltaik", "knx"]})
    by_name = {t["name"].lower(): t for t in admin.client.get("/api/tags").json()}
    assert set(by_name) == {"knx", "photovoltaik"}
    knx, pv = by_name["knx"]["id"], by_name["photovoltaik"]["id"]
    assert admin.client.patch(f"/api/tags/{pv}", json={"name": "KNX"}).status_code == 409
    assert admin.client.post(f"/api/tags/{pv}/merge", json={"into": knx}).status_code == 200
    [tag] = admin.client.get(f"/api/documents/{document_id}").json()["tags"]
    assert tag["id"] == knx


def test_home_lists_opened_and_pinned(app, admin):
    document_id = upload(admin.client, pdfs.columns_pdf()).json()["document_id"]
    admin.client.put(f"/api/documents/{document_id}/pin", json={"pinned": True})
    admin.client.get(f"/api/documents/{document_id}")
    home = admin.client.get("/api/home").json()
    for key in ("opened", "added", "pinned"):
        assert [d["id"] for d in home[key]] == [document_id], key
