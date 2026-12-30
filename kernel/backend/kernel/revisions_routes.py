"""Versions and the trash over HTTP (decision 0134, hook 15;
`dev plans/contracts/revisions.md`), under `/api/kernel/admin`.

What a person may see is each type's own: the permission its editor saves with
opens its versions, and the one that deletes it opens it in the trash. The admin
gate is in front of all of it, as it is of every admin route.

Every write commits here, once: the thing, its version, the trash and the audit
entry together, or none of them.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import people, revisions
from kernel.answers import Answer, Id, When
from kernel.auth.dependencies import current_user
from kernel.auth.models import User
from kernel.db import get_db
from kernel.models import Revision

router = APIRouter(prefix="/admin", tags=["kernel"])


# --- what these routes answer (kernel.answers, decision 0042) ---------------------------


class Version(Answer):
    id: Id
    #: 1 is the thing's first.
    number: int
    #: Its last save.
    at: When
    #: Who saved it: null for what stood before versions were kept, and once
    #: that account is gone.
    by: str | None
    #: Over 1 MiB, so only this line of it was kept.
    too_big: bool
    #: The thing reads like this now.
    now: bool


class Versions(Answer):
    items: list[Version]
    #: The site shows the thing, so its newest version is what people see.
    live: bool
    next_cursor: str | None


class Difference(Answer):
    key: str
    label: str
    #: The words the version has, and the words the thing has now.
    then: str
    now: str


class VersionShown(Answer):
    id: Id
    number: int
    at: When
    by: str | None
    too_big: bool
    live: bool
    #: Every field that reads differently now, in the editor's order.
    changes: list[Difference]


class VersionBack(Answer):
    #: The thing's version now, for the editor's next save.
    version: int | None
    #: What couldn't come back, each for the middle of a sentence.
    left_out: list[str]


class Trashed(Answer):
    id: Id
    type: str
    #: What the thing is: "Post".
    label: str
    thing_id: Id
    title: str
    at: When
    #: The day it goes for good.
    until: When
    by: str | None


class TrashPage(Answer):
    items: list[Trashed]
    next_cursor: str | None


class TrashKind(Answer):
    type: str
    label: str


class TrashKinds(Answer):
    kinds: list[TrashKind]


class TrashBack(Answer):
    type: str
    label: str
    thing_id: Id
    title: str
    #: Its editor's address, or null.
    link: str | None
    version: int | None
    #: Whether the site shows it already: only what has no draft of its own, back
    #: in something that's on the site.
    live: bool
    left_out: list[str]


async def _names(db: AsyncSession, ids: Iterable[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    """Each account's name, as staff see each other: its address when it has none."""
    found = await people.by_ids(db, [each for each in ids if each is not None])
    return {each: person.display_name or person.email for each, person in found.items()}


def _version(row: Revision, names: dict[uuid.UUID, str]) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "number": row.number,
        "at": row.at.isoformat(),
        "by": names.get(row.by_id) if row.by_id is not None else None,
        "too_big": row.fields is None,
    }


# --- versions ------------------------------------------------------------------------------


@router.get("/revisions", response_model=Versions)
async def versions(
    type: str = Query(max_length=80),
    id: uuid.UUID = Query(),
    cursor: str | None = Query(default=None, max_length=20),
    limit: int = Query(default=20, ge=1, le=50),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A thing's versions, newest first."""
    page = await revisions.listed(db, user.id, type, id, cursor=cursor, limit=limit)
    names = await _names(db, (row.by_id for row in page.rows))
    return {
        "items": [{**_version(row, names), "now": row.number == page.now} for row in page.rows],
        "live": page.live,
        "next_cursor": page.next_cursor,
    }


@router.get("/revisions/{revision_id}", response_model=VersionShown)
async def version(
    revision_id: uuid.UUID,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A version, and what's different now, field by field."""
    row, changes, live = await revisions.shown(db, user.id, revision_id)
    return {
        **_version(row, await _names(db, [row.by_id])),
        "live": live,
        "changes": [
            {"key": each.key, "label": each.label, "then": each.then, "now": each.now}
            for each in changes
        ],
    }


class BringBack(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    #: The thing's version as the editor has it.
    version: int = Field(ge=1)


@router.post("/revisions/{revision_id}/restore", response_model=VersionBack)
async def bring_back(
    revision_id: uuid.UUID,
    body: BringBack,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Saves a version over the thing as it stands, which is itself a version:
    409, as the thing's own save says it, when somebody saved it meanwhile."""
    restored = await revisions.bring_back(db, user.id, revision_id, version=body.version)
    await db.commit()
    return {"version": restored.version, "left_out": list(restored.left_out)}


# --- the trash -----------------------------------------------------------------------------


@router.get("/trash/kinds", response_model=TrashKinds)
async def trash_kinds(
    user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The kinds of thing this person may delete, so whether Trash is theirs to open."""
    sources = await revisions.on(db)
    mine = await revisions.kinds(db, user.id)
    return {"kinds": [{"type": kind, "label": sources[kind].label} for kind in mine]}


@router.get("/trash", response_model=TrashPage)
async def trash(
    type: str | None = Query(default=None, max_length=80),
    thing: uuid.UUID | None = Query(default=None),
    cursor: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """What's in the trash of the kinds this person may delete, newest first:
    the one `thing` of `type`, for the Undo of the note that says it's there."""
    rows, after = await revisions.in_trash(
        db, user.id, cursor=cursor, limit=limit, type=type, thing=thing
    )
    names = await _names(db, (row.by_id for row in rows))
    sources = await revisions.on(db)
    return {
        "items": [
            {
                "id": str(row.id),
                "type": row.type,
                "label": sources[row.type].label,
                "thing_id": str(row.thing_id),
                "title": row.title,
                "at": row.at.isoformat(),
                "until": row.until.isoformat(),
                "by": names.get(row.by_id) if row.by_id is not None else None,
            }
            for row in rows
        ],
        "next_cursor": after,
    }


@router.post("/trash/{trash_id}/restore", response_model=TrashBack)
async def restore(
    trash_id: uuid.UUID,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The thing back as a draft, with its old id."""
    row, source, restored = await revisions.restore(db, user.id, trash_id)
    await db.commit()
    return {
        "type": row.type,
        "label": source.label,
        "thing_id": str(row.thing_id),
        "title": row.title,
        "link": source.link.replace("{id}", str(row.thing_id)) if source.link else None,
        "version": restored.version,
        "live": restored.live,
        "left_out": list(restored.left_out),
    }


@router.delete("/trash/{trash_id}", status_code=204)
async def delete_forever(
    trash_id: uuid.UUID,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The thing gone for good, and every version of it."""
    await revisions.delete_forever(db, user.id, trash_id)
    await db.commit()
    return Response(status_code=204)
