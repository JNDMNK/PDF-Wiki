"""Notizen an Seiten und Textstellen."""

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import accounts, db, search
from ..textfold import fold
from ..web import Connection, User, client_ip, require_user

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])

Visibility = Literal["private", "all"]


class NewNote(BaseModel):
    version_id: int
    page: int = Field(ge=1)
    quote: str = Field("", max_length=500)
    prefix: str = Field("", max_length=80)
    suffix: str = Field("", max_length=80)
    body: str = Field(min_length=1, max_length=5000)
    visibility: Visibility = "private"


class NoteChange(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    visibility: Visibility


def _common(a: str, b: str, from_end: bool) -> int:
    if from_end:
        a, b = a[::-1], b[::-1]
    count = 0
    for left, right in zip(a, b, strict=False):
        if left != right:
            break
        count += 1
    return count


def quote_boxes(words: list[list], quote: str, prefix: str, suffix: str) -> list[list[float]]:
    """Position der markierten Stelle auf der Seite; der Text davor und danach entscheidet."""
    wanted = fold(quote)
    if not wanted:
        return []
    text, owner = "", []
    for index, word in enumerate(words):
        piece = fold(word[0])
        text += piece + " "
        owner += [index] * len(piece) + [None]
    before, after = fold(prefix), fold(suffix)
    best, best_score = None, -1
    start = text.find(wanted)
    while start >= 0:
        end = start + len(wanted)
        score = _common(text[:start].rstrip(), before, True) + _common(
            text[end:].lstrip(), after, False
        )
        if score > best_score:
            best, best_score = (start, end), score
        start = text.find(wanted, start + 1)
    if best is None:
        return []
    return [words[i][1:5] for i in sorted({o for o in owner[best[0] : best[1]] if o is not None})]


@router.get("/documents/{document_id}/notes")
def notes(document_id: int, user: User, connection: Connection):
    rows = connection.execute(
        "SELECT n.*, u.username, p.words FROM notes n"
        " JOIN versions v ON v.id = n.version_id"
        " JOIN documents d ON d.id = v.document_id"
        " JOIN users u ON u.id = n.user_id"
        " LEFT JOIN pages p ON p.version_id = n.version_id AND p.number = n.page"
        " WHERE d.id = ? AND (n.visibility = 'all' OR n.user_id = ?)"
        " AND (d.deleted_at IS NULL OR ? != 'reader')"
        " ORDER BY n.version_id DESC, n.page, n.id",
        (document_id, user["id"], user["role"]),
    )
    return [
        {
            **{
                k: row[k]
                for k in (
                    "id",
                    "version_id",
                    "page",
                    "quote",
                    "prefix",
                    "suffix",
                    "body",
                    "visibility",
                    "username",
                    "updated_at",
                )
            },
            "own": row["user_id"] == user["id"],
            "boxes": quote_boxes(
                json.loads(row["words"] or "[]"), row["quote"], row["prefix"], row["suffix"]
            ),
        }
        for row in rows
    ]


@router.post("/documents/{document_id}/notes")
def add_note(document_id: int, body: NewNote, user: User, connection: Connection):
    with db.transaction(connection):
        page = connection.execute(
            "SELECT 1 FROM versions v JOIN documents d ON d.id = v.document_id"
            " WHERE v.id = ? AND d.id = ? AND d.deleted_at IS NULL AND ? <= v.pages",
            (body.version_id, document_id, body.page),
        ).fetchone()
        if page is None:
            raise HTTPException(404, "Diese Seite gibt es nicht.")
        note_id = connection.execute(
            "INSERT INTO notes (user_id, version_id, page, quote, prefix, suffix, body,"
            " visibility, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user["id"],
                body.version_id,
                body.page,
                body.quote,
                body.prefix,
                body.suffix,
                body.body,
                body.visibility,
                accounts.now(),
                accounts.now(),
            ),
        ).lastrowid
        search.index_note(connection, note_id)
    return {"id": note_id}


def _note(connection, note_id: int, user, allow_admin: bool = False):
    row = connection.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    own = row is not None and row["user_id"] == user["id"]
    # Fremde private Notizen gibt es für andere nicht, auch nicht für Admins.
    if row is None or (not own and row["visibility"] != "all"):
        raise HTTPException(404, "Diese Notiz gibt es nicht.")
    if not own and not (allow_admin and user["role"] == "admin"):
        raise HTTPException(403, "Nur eigene Notizen lassen sich ändern.")
    return row


@router.patch("/notes/{note_id}")
def change_note(note_id: int, body: NoteChange, user: User, connection: Connection):
    with db.transaction(connection):
        _note(connection, note_id, user)
        connection.execute(
            "UPDATE notes SET body = ?, visibility = ?, updated_at = ? WHERE id = ?",
            (body.body, body.visibility, accounts.now(), note_id),
        )
        search.index_note(connection, note_id)
    return {"ok": True}


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, user: User, request: Request, connection: Connection):
    with db.transaction(connection):
        note = _note(connection, note_id, user, allow_admin=True)
        if note["user_id"] != user["id"]:
            accounts.audit(
                connection,
                user["username"],
                "Fremde Notiz gelöscht",
                f"Seite {note['page']}",
                client_ip(request),
            )
        connection.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        search.index_note(connection, note_id)
    return {"ok": True}
