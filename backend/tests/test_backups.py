import tarfile
import time

import pdfs
from conftest import browser, login
from fastapi.routing import APIRoute
from test_documents import process, upload

from app import backups, cli
from app.main import create_app


def test_backup_can_be_restored_into_an_empty_installation(app, admin, settings, tmp_path):
    document_id = upload(admin.client, pdfs.search_pdf(), "suche.pdf").json()["document_id"]
    process(app)
    name = admin.client.post("/api/admin/backups").json()["name"]
    content = admin.client.get(f"/api/admin/backups/{name}").content

    empty = settings.model_copy(update={"data_dir": tmp_path / "neu"})
    empty.backup_dir.mkdir(parents=True)
    (empty.backup_dir / name).write_bytes(content)
    with browser(create_app(empty)):  # leere Installation starten
        pass
    backups.request_restore(empty, name)
    restored = create_app(empty)
    with browser(restored) as client:
        # Alte Sitzungen gelten nicht mehr, die Zugangsdaten schon.
        login(client, admin)
        assert client.get(f"/api/documents/{document_id}").json()["title"]
        assert client.get("/api/search?q=schutzschalter").json()["total"] == 1
        file = client.get(f"/api/documents/{document_id}").json()["version_id"]
        url = f"/api/documents/{document_id}/versions/{file}"
        assert client.get(f"{url}/file").content.startswith(b"%PDF")
    assert not backups.pending_marker(empty).exists()
    assert list((tmp_path / "neu").glob("vor-wiederherstellung-*"))


def test_broken_or_foreign_files_are_refused(admin, settings):
    settings.backup_dir.mkdir(parents=True, exist_ok=True)
    name = "sicherung-20260101-000000.tar"
    (settings.backup_dir / name).write_bytes(b"kein tar")
    assert admin.client.post(f"/api/admin/backups/{name}/restore").status_code == 409
    with tarfile.open(settings.backup_dir / name, "w"):
        pass
    assert admin.client.post(f"/api/admin/backups/{name}/restore").status_code == 409
    assert admin.client.get("/api/admin/backups/..%2Fdb%2Fwiki.sqlite3").status_code == 404
    assert not backups.pending_marker(settings).exists()


def test_schedule_keeps_only_the_newest_automatic_backups(admin, settings):
    assert backups.due(settings, time.time())
    plan = {"interval": "daily", "keep": 2}
    assert admin.client.put("/api/admin/backups/plan", json=plan).status_code == 200
    manual = backups.create(settings)
    for _ in range(3):
        backups.create(settings, automatic=True)
    names = [item["name"] for item in backups.listing(settings)]
    assert len([n for n in names if n.startswith("auto-")]) == 2
    assert manual.name in names
    assert not backups.due(settings, time.time())
    assert backups.due(settings, time.time() + 90000)
    admin.client.put("/api/admin/backups/plan", json={"interval": "off", "keep": 2})
    assert not backups.due(settings, time.time() + 10**7)


def test_console_commands(admin, settings, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(settings.data_dir))
    monkeypatch.setattr(cli, "drop_root", lambda: None)
    assert cli.main(["backup"]) == 0
    [item] = backups.listing(settings)
    assert cli.main(["restore"]) == 0
    assert item["name"] in capsys.readouterr().out
    assert cli.main(["restore", item["name"]]) == 0
    assert backups.pending_marker(settings).read_text() == item["name"]


def test_status_overview(app, admin, make_user):
    status = admin.client.get("/api/admin/status").json()
    assert status["counts"]["users"] == 1
    assert status["storage"]["free"] > 0
    assert "deu" in status["ocr_languages"]
    assert make_user("eva").client.get("/api/admin/status").status_code == 403


def test_readers_cannot_change_anything(app, make_user):
    """Prüft jede Adresse, die etwas ändert, damit keine neue die Prüfung vergisst."""
    reader = make_user("eva")
    own = (
        "/api/auth/",
        "/api/account",
        "/api/notes",
        "/api/documents/{document_id}/notes",
        "/api/documents/{document_id}/pin",
    )
    checked = 0
    for path, methods in _routes(app):
        if path.startswith(own):
            continue
        for method in set(methods) - {"GET", "HEAD", "OPTIONS"}:
            url = path
            for part in (
                "{document_id}",
                "{version_id}",
                "{article_id}",
                "{revision_id}",
                "{tag_id}",
                "{user_id}",
                "{link_id}",
                "{name}",
            ):
                url = url.replace(part, "1")
            response = reader.client.request(method, url)
            assert response.status_code == 403, (method, path, response.status_code)
            checked += 1
    assert checked > 20


def _routes(app):
    found: dict[str, set] = {}

    def walk(routes):
        for route in routes:
            if isinstance(route, APIRoute):
                found.setdefault(route.path, set()).update(route.methods)
            elif hasattr(route, "original_router"):
                walk(route.original_router.routes)

    walk(app.routes)
    return found.items()


def test_a_failed_restore_keeps_the_current_data(admin, settings):
    path = backups.create(settings)
    backups.request_restore(settings, path.name)
    path.write_bytes(b"inzwischen kaputt")
    backups.apply_pending(settings)
    assert not backups.pending_marker(settings).exists()
    assert admin.client.get("/api/admin/users").json()[0]["username"]
