"""roster's things another module may point at (kernel.refs, hook 11,
decision 0072): its members, `roster.profile` ("Members"), hidden ones too,
so discography's credits can link a name to a member and featured can
feature one, without importing roster.

- **A member** is live while they're shown; their line is what they do, and
  their photo's smallest copy is their image.
- **The picker** finds by name, hidden ones included, newest edit first, a
  page at a time from a cursor of its own (`<updated_at>~<id>`); a cursor
  that isn't one is a ValueError, which `kernel.refs`' callers answer 422.
- **An account's page** (`PAGES`, decision 0090) is its profile's while it's
  shown, so community can link an Artist's name to their page without
  importing roster. Roster's own routes still never answer an account.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from media import public as media
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import refs
from roster import service
from roster.models import Profile


def _thumb(picture: media.Picture | None) -> str | None:
    """A picture's smallest copy: the first of its srcset, smallest first."""
    if picture is None:
        return None
    first = picture.srcset.split(",", 1)[0].strip().rsplit(" ", 1)[0]
    return first or picture.url


def _after(cursor: str | None) -> tuple[datetime, uuid.UUID] | None:
    """A page's cursor, `<updated_at>~<id>`; ValueError for anything else."""
    if cursor is None:
        return None
    at, mark, ident = cursor.partition("~")
    when = datetime.fromisoformat(at) if mark else None
    if when is None or when.utcoffset() is None:
        raise ValueError(f"{cursor!r} isn't a page of roster's members.")
    return when, uuid.UUID(ident)


def _matching(column: Any, q: str | None) -> Any:
    """`column` holding `q`'s words as typed, `%` and `_` meaning themselves."""
    if not q:
        return sa.true()
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.ilike(f"%{escaped}%", escape="\\")


async def _refs(db: AsyncSession, profiles: Sequence[Profile]) -> list[refs.Ref]:
    pictures = await service.pictures_of(db, profiles)
    return [
        refs.Ref(
            id=profile.id,
            title=profile.name,
            line=profile.line,
            image=_thumb(pictures.get(profile.photo_id) if profile.photo_id else None),
            path=service.path(profile) if profile.shown else None,
            live=profile.shown,
        )
        for profile in profiles
    ]


class Members(refs.Source):
    type = "roster.profile"
    label = "Members"

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        profiles = list(await db.scalars(select(Profile).where(Profile.id.in_(list(ids)))))
        return {ref.id: ref for ref in await _refs(db, profiles)}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        statement = select(Profile).where(_matching(Profile.name, q))
        after = _after(cursor)
        if after is not None:
            statement = statement.where(
                sa.tuple_(Profile.updated_at, Profile.id)
                < sa.tuple_(
                    sa.literal(after[0], Profile.updated_at.type),
                    sa.literal(after[1], Profile.id.type),
                )
            )
        rows = list(
            await db.scalars(
                statement.order_by(Profile.updated_at.desc(), Profile.id.desc()).limit(limit + 1)
            )
        )
        last = rows[limit - 1] if len(rows) > limit else None
        return {
            "items": await _refs(db, rows[:limit]),
            "next_cursor": None if last is None else f"{last.updated_at.isoformat()}~{last.id}",
        }


class MemberPages(refs.Pages):
    """Each account's page: its profile's while it's shown (one profile an
    account, `user_id` being unique), a member as `Members` answers one."""

    async def pages(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        profiles = list(
            await db.scalars(
                select(Profile).where(Profile.user_id.in_(list(ids)), Profile.shown.is_(True))
            )
        )
        made = await _refs(db, profiles)
        return {
            profile.user_id: ref
            for profile, ref in zip(profiles, made, strict=True)
            if profile.user_id is not None
        }


REFS: tuple[refs.Source, ...] = (Members(),)
PAGES: tuple[refs.Pages, ...] = (MemberPages(),)
