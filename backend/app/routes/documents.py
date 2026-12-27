"""PDFs hochladen, verwalten und lesen."""

import hashlib
import json
import shutil
import sqlite3
import uuid
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .. import accounts, compare, db, search
from ..processing.metadata import document_number, title_from_filename
from ..web import Admin, Connection, Editor, SettingsDep, User, client_ip, require_user
from .articles import backlinks
from .notes import carry_over

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])

Tags = Annotated[list[int], Field(max_length=100)]


class DocumentChange(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    number: str | None = Field(None, max_length=100)
    description: str | None = Field(None, max_length=5000)
    tags: list[Annotated[str, Field(min_length=1, max_length=50)]] | None = Field(
        None, max_length=50
    )
    current_version_id: int | None = None


class VersionChange(BaseModel):
    issue_date: str = Field(max_length=10, pattern=r"^$|^\d{4}-\d{2}(-\d{2})?$")


class Pin(BaseModel):
    pinned: bool


class TagChange(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=50)
    color: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")


class Merge(BaseModel):
    into: int


def _document(connection, document_id: int, include_deleted: bool = False) -> sqlite3.Row:
    row = connection.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    if row is None or (row["deleted_at"] and not include_deleted):
        raise HTTPException(404, "Dieses Dokument gibt es nicht.")
    return row


def _version(connection, document_id: int, version_id: int, user) -> sqlite3.Row:
    # Dokumente im Papierkorb sehen nur, wer sie wiederherstellen darf.
    _document(connection, document_id, include_deleted=user["role"] != "reader")
    row = connection.execute(
        "SELECT * FROM versions WHERE id = ? AND document_id = ?", (version_id, document_id)
    ).fetchone()
    if row is None or (row["pending"] and user["role"] == "reader"):
        raise HTTPException(404, "Diese Ausgabe gibt es nicht.")
    return row


def _summaries(connection, user, where: str, parameters: tuple = ()) -> list[dict]:
    rows = connection.execute(
        "SELECT d.id, d.title, d.number, d.created_at, d.updated_at, d.deleted_at,"
        " d.current_version_id AS version_id, v.status, v.error, v.pages, v.pages_done,"
        " v.issue_date,"
        " (SELECT count(*) FROM versions x WHERE x.document_id = d.id AND x.pending = 0)"
        " AS version_count,"
        " EXISTS (SELECT 1 FROM pins p WHERE p.document_id = d.id AND p.user_id = ?) AS pinned"
        f" FROM documents d JOIN versions v ON v.id = d.current_version_id WHERE {where}",
        (user["id"], *parameters),
    ).fetchall()
    tags: dict[int, list] = {}
    for tag in connection.execute(
        "SELECT dt.document_id, t.id, t.name, t.color FROM document_tags dt"
        " JOIN tags t ON t.id = dt.tag_id ORDER BY t.name"
    ):
        tags.setdefault(tag["document_id"], []).append(
            {"id": tag["id"], "name": tag["name"], "color": tag["color"]}
        )
    return [
        {**dict(row), "pinned": bool(row["pinned"]), "tags": tags.get(row["id"], [])}
        for row in rows
    ]


# --- Hochladen ---


# Die eigentliche Grenze ist MAX_UPLOAD_MB; sie wird beim Empfangen geprüft.
@router.put("/upload", max_body_size=20 * 1024**3)
async def upload(
    request: Request,
    user: Editor,
    settings: SettingsDep,
    filename: str = Query(min_length=1, max_length=200),
    document_id: int | None = None,
):
    limit = settings.max_upload_mb * 1024 * 1024
    too_big = f"Die Datei ist größer als {settings.max_upload_mb} MB."
    if int(request.headers.get("content-length") or 0) > limit:
        raise HTTPException(413, too_big)

    temporary = settings.data_dir / "tmp" / f"{uuid.uuid4().hex}.pdf"
    temporary.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    start = b""
    try:
        with temporary.open("wb") as file:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, too_big)
                if len(start) < 1024:
                    start += chunk[: 1024 - len(start)]
                digest.update(chunk)
                await run_in_threadpool(file.write, chunk)
        if b"%PDF-" not in start:
            raise HTTPException(415, "Das ist keine PDF-Datei.")
        return await run_in_threadpool(
            _store,
            request,
            user,
            settings,
            temporary,
            digest.hexdigest(),
            size,
            filename,
            document_id,
        )
    finally:
        temporary.unlink(missing_ok=True)


def _store(request, user, settings, temporary: Path, sha256, size, filename, document_id):
    filename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    with db.connect(settings.database_path) as connection, db.transaction(connection):
        existing = connection.execute(
            "SELECT d.id, d.title, d.deleted_at FROM versions v"
            " JOIN documents d ON d.id = v.document_id WHERE v.sha256 = ?",
            (sha256,),
        ).fetchone()
        if existing:
            where = " (liegt im Papierkorb)" if existing["deleted_at"] else ""
            return JSONResponse(
                {
                    "detail": f"Diese Datei ist schon vorhanden: „{existing['title']}“{where}",
                    "document_id": existing["id"],
                },
                status_code=409,
            )
        now = accounts.now()
        replacing = document_id is not None
        if document_id is None:
            document_id = connection.execute(
                "INSERT INTO documents (title, number, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (title_from_filename(filename), document_number("", filename), now, now),
            ).lastrowid
        else:
            _document(connection, document_id)
            if connection.execute(
                "SELECT 1 FROM versions WHERE document_id = ? AND pending = 1", (document_id,)
            ).fetchone():
                return JSONResponse(
                    {
                        "detail": "Es wartet schon eine neue Ausgabe auf Prüfung. Ersetze oder"
                        " verwirf sie zuerst."
                    },
                    status_code=409,
                )
        version_id = connection.execute(
            "INSERT INTO versions (document_id, sha256, filename, size, created_at, uploaded_by,"
            " pending) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (document_id, sha256, filename, size, now, user["username"], int(replacing)),
        ).lastrowid
        # Eine neue Ausgabe wird erst nach der Prüfung zur aktuellen.
        if not replacing:
            connection.execute(
                "UPDATE documents SET current_version_id = ? WHERE id = ?",
                (version_id, document_id),
            )
        search.index_document(connection, document_id)
        target = settings.file_path(sha256)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary.replace(target)
        target.chmod(0o440)  # Das Original wird nie verändert.
    request.app.state.worker.wake()
    return {"document_id": document_id, "version_id": version_id}


# --- Bibliothek ---


@router.get("/documents")
def documents(user: User, connection: Connection, trash: bool = False):
    if trash and user["role"] == "reader":
        raise HTTPException(403, "Dafür brauchst du die Rolle Bearbeiter.")
    condition = "d.deleted_at IS NOT NULL" if trash else "d.deleted_at IS NULL"
    return _summaries(connection, user, condition)


@router.get("/home")
def home(user: User, connection: Connection):
    live = "d.deleted_at IS NULL"
    opened = _summaries(
        connection,
        user,
        f"{live} AND d.id IN (SELECT document_id FROM opened WHERE user_id = ?"
        " ORDER BY at DESC LIMIT 6)",
        (user["id"],),
    )
    times = dict(
        connection.execute("SELECT document_id, at FROM opened WHERE user_id = ?", (user["id"],))
    )
    return {
        "opened": sorted(opened, key=lambda d: times[d["id"]], reverse=True),
        "added": _summaries(
            connection, user, f"{live} ORDER BY d.created_at DESC, d.id DESC LIMIT 6"
        ),
        "pinned": _summaries(
            connection,
            user,
            f"{live} AND d.id IN (SELECT document_id FROM pins WHERE user_id = ?) ORDER BY d.title",
            (user["id"],),
        ),
    }


@router.get("/documents/{document_id}")
def document(document_id: int, user: User, connection: Connection):
    row = _document(connection, document_id, include_deleted=user["role"] != "reader")
    [summary] = _summaries(connection, user, "d.id = ?", (document_id,))
    versions = connection.execute(
        "SELECT id, filename, size, issue_date, status, error, pages, pages_done, created_at,"
        " uploaded_by, pending FROM versions WHERE document_id = ? AND (pending = 0 OR ?)"
        " ORDER BY id DESC",
        (document_id, user["role"] != "reader"),
    )
    connection.execute(
        "INSERT INTO opened (user_id, document_id, at) VALUES (?, ?, ?)"
        " ON CONFLICT DO UPDATE SET at = excluded.at",
        (user["id"], document_id, accounts.now()),
    )
    return {
        **summary,
        "description": row["description"],
        "versions": [{**dict(v), "pending": bool(v["pending"])} for v in versions],
        "backlinks": backlinks(connection, "document", document_id),
    }


@router.patch("/documents/{document_id}")
def change_document(document_id: int, body: DocumentChange, user: Editor, connection: Connection):
    with db.transaction(connection):
        row = _document(connection, document_id)
        if body.current_version_id is not None:
            if _version(connection, document_id, body.current_version_id, user)["pending"]:
                raise HTTPException(409, "Prüfe die neue Ausgabe zuerst im Vergleich.")
        manual = body.title is not None or body.number is not None
        connection.execute(
            "UPDATE documents SET title = ?, number = ?, description = ?, auto_title = ?,"
            " current_version_id = ?, updated_at = ? WHERE id = ?",
            (
                (body.title or row["title"]).strip(),
                row["number"] if body.number is None else body.number.strip(),
                row["description"] if body.description is None else body.description,
                0 if manual else row["auto_title"],
                body.current_version_id or row["current_version_id"],
                accounts.now(),
                document_id,
            ),
        )
        if body.tags is not None:
            connection.execute("DELETE FROM document_tags WHERE document_id = ?", (document_id,))
            for name in {t.strip() for t in body.tags if t.strip()}:
                db.ensure_tag(connection, name)
                connection.execute(
                    "INSERT OR IGNORE INTO document_tags (document_id, tag_id)"
                    " SELECT ?, id FROM tags WHERE name = ?",
                    (document_id, name),
                )
        search.index_document(connection, document_id)
    return {"ok": True}


@router.put("/documents/{document_id}/pin")
def pin(document_id: int, body: Pin, user: User, connection: Connection):
    _document(connection, document_id)
    if body.pinned:
        connection.execute(
            "INSERT OR IGNORE INTO pins (user_id, document_id) VALUES (?, ?)",
            (user["id"], document_id),
        )
    else:
        connection.execute(
            "DELETE FROM pins WHERE user_id = ? AND document_id = ?", (user["id"], document_id)
        )
    return {"ok": True}


# --- Papierkorb ---


@router.delete("/documents/{document_id}")
def trash(document_id: int, user: Editor, request: Request, connection: Connection):
    row = _document(connection, document_id)
    connection.execute(
        "UPDATE documents SET deleted_at = ? WHERE id = ?", (accounts.now(), document_id)
    )
    accounts.audit(
        connection, user["username"], "In den Papierkorb", row["title"], client_ip(request)
    )
    return {"ok": True}


@router.post("/documents/{document_id}/restore")
def restore(document_id: int, user: Editor, request: Request, connection: Connection):
    row = _document(connection, document_id, include_deleted=True)
    connection.execute("UPDATE documents SET deleted_at = NULL WHERE id = ?", (document_id,))
    accounts.audit(
        connection, user["username"], "Wiederhergestellt", row["title"], client_ip(request)
    )
    return {"ok": True}


@router.delete("/documents/{document_id}/permanent")
def delete_forever(
    document_id: int,
    user: Admin,
    request: Request,
    settings: SettingsDep,
    connection: Connection,
):
    with db.transaction(connection):
        row = _document(connection, document_id, include_deleted=True)
        if not row["deleted_at"]:
            raise HTTPException(409, "Erst in den Papierkorb, dann endgültig löschen.")
        versions = connection.execute(
            "SELECT id, sha256, status FROM versions WHERE document_id = ?", (document_id,)
        ).fetchall()
        if any(v["status"] == "processing" for v in versions):
            raise HTTPException(409, "Die PDF wird gerade verarbeitet. Bitte warte kurz.")
        connection.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        accounts.audit(
            connection, user["username"], "Endgültig gelöscht", row["title"], client_ip(request)
        )
    for version in versions:
        settings.file_path(version["sha256"]).unlink(missing_ok=True)
        shutil.rmtree(settings.derived_path(version["id"]), ignore_errors=True)
    return {"ok": True}


# --- Ausgaben, Seiten und Dateien ---


def _pending(connection, document_id: int, version_id: int, user) -> sqlite3.Row:
    _document(connection, document_id)
    row = _version(connection, document_id, version_id, user)
    if not row["pending"]:
        raise HTTPException(409, "Diese Ausgabe wartet nicht auf Prüfung.")
    return row


@router.get("/documents/{document_id}/compare")
def compare_versions(
    document_id: int,
    old: int,
    new: int,
    user: User,
    settings: SettingsDep,
    connection: Connection,
):
    versions = [dict(_version(connection, document_id, v, user)) for v in (old, new)]
    if old == new:
        raise HTTPException(409, "Wähle zwei verschiedene Ausgaben.")
    if any(v["status"] != "done" for v in versions):
        raise HTTPException(409, "Die Verarbeitung ist noch nicht fertig.")
    cache = settings.derived_path(new) / f"compare-{old}.json"
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf-8"))
    result = compare.compare(
        connection, *versions, *(settings.file_path(v["sha256"]) for v in versions)
    )
    cache.parent.mkdir(parents=True, exist_ok=True)
    partial = cache.with_name(f"{uuid.uuid4().hex}.part")
    partial.write_text(json.dumps(result), encoding="utf-8")
    partial.replace(cache)
    return result


class Accept(BaseModel):
    notes: bool = True


@router.post("/documents/{document_id}/versions/{version_id}/accept")
def accept(
    document_id: int,
    version_id: int,
    body: Accept,
    user: Editor,
    request: Request,
    connection: Connection,
):
    """Die geprüfte Ausgabe ersetzt die aktuelle. Die alte bleibt lesbar."""
    with db.transaction(connection):
        version = _pending(connection, document_id, version_id, user)
        if version["status"] != "done":
            raise HTTPException(409, "Die Verarbeitung ist noch nicht fertig.")
        document = _document(connection, document_id)
        copied = (
            carry_over(connection, document["current_version_id"], version_id) if body.notes else 0
        )
        connection.execute("UPDATE versions SET pending = 0 WHERE id = ?", (version_id,))
        connection.execute(
            "UPDATE documents SET current_version_id = ?, updated_at = ? WHERE id = ?",
            (version_id, accounts.now(), document_id),
        )
        search.index_document(connection, document_id)
        accounts.audit(
            connection,
            user["username"],
            "PDF ersetzt",
            document["title"],
            client_ip(request),
        )
    return {"notes": copied}


@router.delete("/documents/{document_id}/versions/{version_id}")
def discard(
    document_id: int,
    version_id: int,
    user: Editor,
    request: Request,
    settings: SettingsDep,
    connection: Connection,
):
    """Nur ungeprüfte Ausgaben lassen sich verwerfen. Frühere bleiben als Verlauf erhalten."""
    with db.transaction(connection):
        version = _pending(connection, document_id, version_id, user)
        if version["status"] == "processing":
            raise HTTPException(409, "Die PDF wird gerade verarbeitet. Bitte warte kurz.")
        connection.execute("DELETE FROM search_entries WHERE version_id = ?", (version_id,))
        connection.execute("DELETE FROM versions WHERE id = ?", (version_id,))
        accounts.audit(
            connection,
            user["username"],
            "Neue Ausgabe verworfen",
            version["filename"],
            client_ip(request),
        )
    settings.file_path(version["sha256"]).unlink(missing_ok=True)
    shutil.rmtree(settings.derived_path(version_id), ignore_errors=True)
    return {"ok": True}


@router.patch("/documents/{document_id}/versions/{version_id}")
def change_version(
    document_id: int,
    version_id: int,
    body: VersionChange,
    user: Editor,
    connection: Connection,
):
    _version(connection, document_id, version_id, user)
    connection.execute(
        "UPDATE versions SET issue_date = ? WHERE id = ?", (body.issue_date, version_id)
    )
    return {"ok": True}


@router.post("/documents/{document_id}/versions/{version_id}/reprocess")
def reprocess(
    document_id: int,
    version_id: int,
    user: Editor,
    request: Request,
    connection: Connection,
):
    version = _version(connection, document_id, version_id, user)
    if version["status"] == "processing":
        raise HTTPException(409, "Die PDF wird gerade verarbeitet.")
    connection.execute(
        "UPDATE versions SET status = 'waiting', error = '' WHERE id = ?", (version_id,)
    )
    request.app.state.worker.wake()
    return {"ok": True}


@router.get("/documents/{document_id}/versions/{version_id}/contents")
def contents(document_id: int, version_id: int, user: User, connection: Connection):
    """Inhaltsverzeichnis aus den erkannten Überschriften."""
    _version(connection, document_id, version_id, user)
    rows = connection.execute(
        "SELECT number, blocks FROM pages WHERE version_id = ? ORDER BY number", (version_id,)
    )
    return [
        {"page": row["number"], "level": block["level"], "text": block["text"]}
        for row in rows
        for block in json.loads(row["blocks"])
        if block["type"] == "heading"
    ]


@router.get("/documents/{document_id}/versions/{version_id}/pages")
def pages(
    document_id: int,
    version_id: int,
    user: User,
    connection: Connection,
    start: int = Query(1, ge=1),
    count: int = Query(10, ge=1, le=50),
):
    _version(connection, document_id, version_id, user)
    rows = connection.execute(
        "SELECT number, source, unsure, blocks FROM pages"
        " WHERE version_id = ? AND number >= ? ORDER BY number LIMIT ?",
        (version_id, start, count),
    )
    return [
        {
            "number": row["number"],
            "source": row["source"],
            "unsure": bool(row["unsure"]),
            "blocks": json.loads(row["blocks"]),
        }
        for row in rows
    ]


@router.get("/documents/{document_id}/versions/{version_id}/hits")
def hits(
    document_id: int,
    version_id: int,
    user: User,
    connection: Connection,
    q: str = Query(max_length=200),
):
    _version(connection, document_id, version_id, user)
    return search.page_hits(connection, version_id, q)


@router.get("/documents/{document_id}/versions/{version_id}/file")
def original(
    document_id: int,
    version_id: int,
    user: User,
    settings: SettingsDep,
    connection: Connection,
    download: bool = False,
):
    version = _version(connection, document_id, version_id, user)
    return FileResponse(
        settings.file_path(version["sha256"]),
        media_type="application/pdf",
        filename=version["filename"],
        content_disposition_type="attachment" if download else "inline",
    )


@router.get("/documents/{document_id}/versions/{version_id}/images/{name}")
def image(
    document_id: int,
    version_id: int,
    name: str,
    user: User,
    settings: SettingsDep,
    connection: Connection,
):
    _version(connection, document_id, version_id, user)
    folder = settings.derived_path(version_id).resolve()
    path = (folder / name).resolve()
    if path.parent != folder or path.suffix != ".webp" or not path.is_file():
        raise HTTPException(404, "Dieses Bild gibt es nicht.")
    return FileResponse(path, media_type="image/webp")


# --- Tags ---


@router.get("/tags")
def tags(connection: Connection):
    rows = connection.execute(
        "SELECT t.id, t.name, t.color,"
        " (SELECT count(*) FROM document_tags x JOIN documents d ON d.id = x.document_id"
        "  WHERE x.tag_id = t.id AND d.deleted_at IS NULL) AS documents,"
        " (SELECT count(*) FROM article_tags x JOIN articles a ON a.id = x.article_id"
        "  WHERE x.tag_id = t.id AND a.deleted_at IS NULL) AS articles"
        " FROM tags t ORDER BY t.name"
    )
    return [dict(row) for row in rows]


def _tagged(connection, tag_id: int) -> dict[str, list[int]]:
    return {
        kind: [
            row[0]
            for row in connection.execute(
                f"SELECT {kind}_id FROM {kind}_tags WHERE tag_id = ?", (tag_id,)
            )
        ]
        for kind in ("document", "article")
    }


def _reindex(connection, tagged: dict[str, list[int]]) -> None:
    for document_id in tagged["document"]:
        search.index_document(connection, document_id)
    for article_id in tagged["article"]:
        search.index_article(connection, article_id)


def _tag(connection, tag_id: int) -> sqlite3.Row:
    row = connection.execute("SELECT * FROM tags WHERE id = ?", (tag_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Dieses Tag gibt es nicht.")
    return row


@router.patch("/tags/{tag_id}")
def change_tag(tag_id: int, body: TagChange, user: Editor, connection: Connection):
    tag = _tag(connection, tag_id)
    try:
        connection.execute(
            "UPDATE tags SET name = ?, color = ? WHERE id = ?",
            ((body.name or tag["name"]).strip(), body.color or tag["color"], tag_id),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(
            409, "Ein Tag mit diesem Namen gibt es schon. Nutze „Zusammenführen“."
        ) from None
    _reindex(connection, _tagged(connection, tag_id))
    return {"ok": True}


@router.post("/tags/{tag_id}/merge")
def merge_tag(tag_id: int, body: Merge, user: Editor, connection: Connection):
    with db.transaction(connection):
        _tag(connection, tag_id)
        _tag(connection, body.into)
        if tag_id == body.into:
            raise HTTPException(409, "Wähle zwei verschiedene Tags.")
        affected = _tagged(connection, tag_id)
        connection.execute(
            "INSERT OR IGNORE INTO document_tags (document_id, tag_id)"
            " SELECT document_id, ? FROM document_tags WHERE tag_id = ?",
            (body.into, tag_id),
        )
        connection.execute(
            "INSERT OR IGNORE INTO article_tags (article_id, tag_id)"
            " SELECT article_id, ? FROM article_tags WHERE tag_id = ?",
            (body.into, tag_id),
        )
        connection.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
        _reindex(connection, affected)
    return {"ok": True}


@router.delete("/tags/{tag_id}")
def delete_tag(
    tag_id: int, user: Editor, request: Request, connection: Connection
) -> dict[Literal["ok"], bool]:
    tag = _tag(connection, tag_id)
    affected = _tagged(connection, tag_id)
    connection.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
    _reindex(connection, affected)
    accounts.audit(connection, user["username"], "Tag gelöscht", tag["name"], client_ip(request))
    return {"ok": True}
