"""Eigene Beiträge: Entwürfe, Veröffentlichen, Verlauf, Verweise und Bilder."""

import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import accounts, db, search
from ..web import Admin, Connection, Editor, SettingsDep, User, client_ip, require_user

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])

REVISION_EVERY = 600
MAX_IMAGE = 10 * 1024 * 1024
IMAGE_TYPES = {
    b"\x89PNG\r\n\x1a\n": "png",
    b"\xff\xd8\xff": "jpg",
    b"GIF87a": "gif",
    b"GIF89a": "gif",
}
MEDIA = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
LINK = re.compile(r"\]\(/(dokument|beitrag)/(\d+)")


class NewArticle(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    parent_id: int | None = None


class Draft(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(max_length=500_000)
    seq: int


class Placement(BaseModel):
    parent_id: int | None = None
    tags: list[Annotated[str, Field(min_length=1, max_length=50)]] = Field(max_length=50)


def _article(connection, article_id: int, user, include_deleted: bool = False):
    row = connection.execute("SELECT * FROM articles WHERE id = ?", (article_id,)).fetchone()
    reader = user["role"] == "reader"
    if (
        row is None
        or (reader and (row["published_at"] is None or row["deleted_at"]))
        or (row["deleted_at"] and not include_deleted)
    ):
        raise HTTPException(404, "Diesen Beitrag gibt es nicht.")
    return row


def _tags(connection, article_id: int) -> list[dict]:
    rows = connection.execute(
        "SELECT t.id, t.name, t.color FROM article_tags a JOIN tags t ON t.id = a.tag_id"
        " WHERE a.article_id = ? ORDER BY t.name",
        (article_id,),
    )
    return [dict(row) for row in rows]


def backlinks(connection, kind: str, target_id: int) -> list[dict]:
    rows = connection.execute(
        "SELECT a.id, a.title FROM article_links l JOIN articles a ON a.id = l.article_id"
        " WHERE l.target_kind = ? AND l.target_id = ? AND a.deleted_at IS NULL ORDER BY a.title",
        (kind, target_id),
    )
    return [dict(row) for row in rows]


@router.get("/articles")
def articles(user: User, connection: Connection, trash: bool = False):
    reader = user["role"] == "reader"
    if trash and reader:
        raise HTTPException(403, "Dafür brauchst du die Rolle Bearbeiter.")
    where = "deleted_at IS NOT NULL" if trash else "deleted_at IS NULL"
    if reader:
        where += " AND published_at IS NOT NULL"
    title = "title" if reader else "draft_title"
    rows = connection.execute(
        f"SELECT id, parent_id, {title} AS title, published_at IS NOT NULL AS published,"
        f" updated_at, deleted_at FROM articles WHERE {where} ORDER BY {title} COLLATE NOCASE"
    )
    return [{**dict(row), "published": bool(row["published"])} for row in rows]


@router.post("/articles")
def create(body: NewArticle, user: Editor, connection: Connection):
    if body.parent_id is not None:
        _article(connection, body.parent_id, user)
    article_id = connection.execute(
        "INSERT INTO articles (parent_id, draft_title, created_at, updated_at, updated_by)"
        " VALUES (?, ?, ?, ?, ?)",
        (body.parent_id, body.title.strip(), accounts.now(), accounts.now(), user["username"]),
    ).lastrowid
    return {"id": article_id}


@router.get("/articles/{article_id}")
def article(article_id: int, user: User, connection: Connection):
    row = _article(connection, article_id, user, include_deleted=user["role"] != "reader")
    result = {
        "id": row["id"],
        "parent_id": row["parent_id"],
        "title": row["title"],
        "body": row["body"],
        "published_at": row["published_at"],
        "updated_at": row["updated_at"],
        "updated_by": row["updated_by"],
        "deleted_at": row["deleted_at"],
        "tags": _tags(connection, article_id),
        "backlinks": backlinks(connection, "article", article_id),
        "children": [
            dict(child)
            for child in connection.execute(
                "SELECT id, CASE WHEN published_at IS NULL THEN draft_title ELSE title END AS title"
                " FROM articles WHERE parent_id = ? AND deleted_at IS NULL"
                " AND (published_at IS NOT NULL OR ? != 'reader') ORDER BY title",
                (article_id, user["role"]),
            )
        ],
    }
    if user["role"] != "reader":
        result.update(
            draft_title=row["draft_title"],
            draft_body=row["draft_body"],
            seq=row["seq"],
            changed=row["published_at"] is None
            or (row["draft_title"], row["draft_body"]) != (row["title"], row["body"]),
        )
    return result


def _revision(connection, article_id: int, title: str, body: str, published: bool, who: str):
    connection.execute(
        "INSERT INTO article_revisions (article_id, title, body, published, created_at,"
        " created_by) VALUES (?, ?, ?, ?, ?, ?)",
        (article_id, title, body, int(published), accounts.now(), who),
    )


@router.put("/articles/{article_id}/draft")
def save_draft(article_id: int, body: Draft, user: Editor, connection: Connection):
    with db.transaction(connection):
        row = _article(connection, article_id, user)
        if body.seq != row["seq"]:
            raise HTTPException(
                409,
                "Der Beitrag wurde an anderer Stelle geändert. Bitte lade die Seite neu.",
            )
        last = connection.execute(
            "SELECT created_at, created_by FROM article_revisions WHERE article_id = ?"
            " ORDER BY id DESC LIMIT 1",
            (article_id,),
        ).fetchone()
        # Vor größeren Pausen und beim Wechsel der Person den alten Stand aufheben.
        if row["draft_body"] and (
            last is None
            or last["created_at"] < accounts.now() - REVISION_EVERY
            or row["updated_by"] != user["username"]
        ):
            _revision(
                connection,
                article_id,
                row["draft_title"],
                row["draft_body"],
                False,
                row["updated_by"],
            )
        connection.execute(
            "UPDATE articles SET draft_title = ?, draft_body = ?, seq = seq + 1, updated_at = ?,"
            " updated_by = ? WHERE id = ?",
            (body.title.strip(), body.body, accounts.now(), user["username"], article_id),
        )
    return {"seq": body.seq + 1}


@router.post("/articles/{article_id}/publish")
def publish(article_id: int, user: Editor, connection: Connection):
    with db.transaction(connection):
        row = _article(connection, article_id, user)
        connection.execute(
            "UPDATE articles SET title = draft_title, body = draft_body, published_at = ?"
            " WHERE id = ?",
            (accounts.now(), article_id),
        )
        _revision(
            connection, article_id, row["draft_title"], row["draft_body"], True, user["username"]
        )
        connection.execute("DELETE FROM article_links WHERE article_id = ?", (article_id,))
        for kind, target in set(LINK.findall(row["draft_body"])):
            connection.execute(
                "INSERT INTO article_links (article_id, target_kind, target_id) VALUES (?, ?, ?)",
                (article_id, "document" if kind == "dokument" else "article", int(target)),
            )
        search.index_article(connection, article_id)
    return {"ok": True}


@router.patch("/articles/{article_id}")
def change(article_id: int, body: Placement, user: Editor, connection: Connection):
    with db.transaction(connection):
        _article(connection, article_id, user)
        parent = body.parent_id
        while parent is not None:
            if parent == article_id:
                raise HTTPException(409, "Ein Beitrag kann nicht unter sich selbst liegen.")
            parent = _article(connection, parent, user)["parent_id"]
        connection.execute(
            "UPDATE articles SET parent_id = ? WHERE id = ?", (body.parent_id, article_id)
        )
        connection.execute("DELETE FROM article_tags WHERE article_id = ?", (article_id,))
        for name in {t.strip() for t in body.tags if t.strip()}:
            db.ensure_tag(connection, name)
            connection.execute(
                "INSERT OR IGNORE INTO article_tags (article_id, tag_id)"
                " SELECT ?, id FROM tags WHERE name = ?",
                (article_id, name),
            )
        search.index_article(connection, article_id)
    return {"ok": True}


@router.get("/articles/{article_id}/revisions")
def revisions(article_id: int, user: Editor, connection: Connection):
    _article(connection, article_id, user)
    rows = connection.execute(
        "SELECT id, title, published, created_at, created_by FROM article_revisions"
        " WHERE article_id = ? ORDER BY id DESC",
        (article_id,),
    )
    return [dict(row) for row in rows]


@router.post("/articles/{article_id}/revisions/{revision_id}/restore")
def restore_revision(article_id: int, revision_id: int, user: Editor, connection: Connection):
    with db.transaction(connection):
        row = _article(connection, article_id, user)
        old = connection.execute(
            "SELECT * FROM article_revisions WHERE id = ? AND article_id = ?",
            (revision_id, article_id),
        ).fetchone()
        if old is None:
            raise HTTPException(404, "Diese Version gibt es nicht.")
        _revision(
            connection, article_id, row["draft_title"], row["draft_body"], False, row["updated_by"]
        )
        connection.execute(
            "UPDATE articles SET draft_title = ?, draft_body = ?, seq = seq + 1, updated_at = ?,"
            " updated_by = ? WHERE id = ?",
            (old["title"], old["body"], accounts.now(), user["username"], article_id),
        )
    return {"ok": True}


@router.delete("/articles/{article_id}")
def trash(article_id: int, user: Editor, request: Request, connection: Connection):
    row = _article(connection, article_id, user)
    connection.execute(
        "UPDATE articles SET deleted_at = ? WHERE id = ?", (accounts.now(), article_id)
    )
    accounts.audit(
        connection,
        user["username"],
        "Beitrag in den Papierkorb",
        row["draft_title"],
        client_ip(request),
    )
    return {"ok": True}


@router.post("/articles/{article_id}/restore")
def restore(article_id: int, user: Editor, connection: Connection):
    _article(connection, article_id, user, include_deleted=True)
    connection.execute("UPDATE articles SET deleted_at = NULL WHERE id = ?", (article_id,))
    return {"ok": True}


@router.delete("/articles/{article_id}/permanent")
def delete_forever(article_id: int, user: Admin, request: Request, connection: Connection):
    with db.transaction(connection):
        row = _article(connection, article_id, user, include_deleted=True)
        if not row["deleted_at"]:
            raise HTTPException(409, "Erst in den Papierkorb, dann endgültig löschen.")
        connection.execute("DELETE FROM articles WHERE id = ?", (article_id,))
        search.index_article(connection, article_id)
        accounts.audit(
            connection,
            user["username"],
            "Beitrag endgültig gelöscht",
            row["draft_title"],
            client_ip(request),
        )
    return {"ok": True}


# --- Bilder in Beiträgen ---


def _image_type(data: bytes) -> str | None:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return next((kind for magic, kind in IMAGE_TYPES.items() if data.startswith(magic)), None)


# SVG ist absichtlich nicht dabei: es kann Skripte enthalten.
@router.put("/assets", max_body_size=MAX_IMAGE)
async def upload_image(request: Request, user: Editor, settings: SettingsDep):
    data = await request.body()
    kind = _image_type(data)
    if kind is None:
        raise HTTPException(415, "Erlaubt sind Bilder als PNG, JPG, GIF oder WebP.")
    name = f"{uuid.uuid4().hex}.{kind}"
    folder = settings.data_dir / "assets"
    folder.mkdir(parents=True, exist_ok=True)
    await run_in_threadpool((folder / name).write_bytes, data)
    return {"url": f"/api/assets/{name}"}


@router.get("/assets/{name}")
def asset(name: str, settings: SettingsDep):
    folder = (settings.data_dir / "assets").resolve()
    path = (folder / name).resolve()
    if path.parent != folder or path.suffix[1:] not in MEDIA or not path.is_file():
        raise HTTPException(404, "Dieses Bild gibt es nicht.")
    return FileResponse(path, media_type=MEDIA[path.suffix[1:]])
