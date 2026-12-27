"""Suche."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from .. import search
from ..web import Connection, User, require_user

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])


@router.get("/search")
def run_search(
    user: User,
    connection: Connection,
    q: str = Query(max_length=200),
    tag: Annotated[list[int], Query()] = [],  # noqa: B006
    old: bool = False,
    offset: int = Query(0, ge=0),
    kind: Literal["", "pdf", "article", "note"] = "",
):
    return search.search(connection, q, tag, old, offset, user["id"], kind)
