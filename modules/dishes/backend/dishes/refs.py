"""dishes' things another module may point at (kernel.refs, hook 11, decision
0072), drafts too: its dishes, `dishes.dish` ("Dishes"), and each one's
versions, `dishes.version` ("Dish versions"), so a video, a swap or a
nutrition panel can belong to one without importing dishes.

- **A dish** is live while it's published; its line is its tagline.
- **A version** is live while its dish is. Its title reads alone in a picker,
  "Banana bread: Dairy-free"; its line is what it changes, and its picture
  and page are its dish's.
- **Both carry the dish's own allergen line** (`caution`) and when it was last
  signed off (`changed`, None for a draft), so a module that offers one can show
  the line with it, and ask for another look once the dish is signed off anew
  (decision 0125).
- **The pickers** find by name (a version by its dish's too), newest edit
  first, a page at a time from a cursor of their own (`<updated_at>~<id>`);
  a cursor that isn't one is a ValueError, which `kernel.refs`' callers
  answer 422.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from dishes import service
from dishes.models import Dish, Version
from kernel import lifecycle, refs


def _thumb(card: dict[str, Any]) -> str | None:
    """A picture's smallest copy: the first of a photo's srcset, or a render's one file."""
    picture = card["picture"]
    if picture is None:
        return None
    first = picture["srcset"].split(",", 1)[0].strip().rsplit(" ", 1)[0]
    return str(first or picture["url"])


def _after(cursor: str) -> tuple[datetime, uuid.UUID]:
    """A page's cursor, `<updated_at>~<id>`; ValueError for anything else."""
    at, mark, ident = cursor.partition("~")
    when = datetime.fromisoformat(at) if mark else None
    if when is None or when.utcoffset() is None:
        raise ValueError(f"{cursor!r} isn't a page of dishes.")
    return when, uuid.UUID(ident)


def _matching(column: Any, q: str) -> Any:
    """`column` holding `q`'s words as typed, `%` and `_` meaning themselves."""
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.ilike(f"%{escaped}%", escape="\\")


def _page(statement: Any, ident: Any, cursor: str | None, limit: int) -> Any:
    """`statement` newest edit first, from `cursor`, one row past the page to
    know there's more."""
    if cursor is not None:
        at, last = _after(cursor)
        statement = statement.where(
            sa.tuple_(Dish.updated_at, ident)
            < sa.tuple_(sa.literal(at, Dish.updated_at.type), sa.literal(last, ident.type))
        )
    return statement.order_by(Dish.updated_at.desc(), ident.desc()).limit(limit + 1)


def _next(at: datetime, ident: uuid.UUID) -> str:
    return f"{at.isoformat()}~{ident}"


class Dishes(refs.Source):
    type = service.CONTENT_TYPE
    label = "Dishes"

    async def _refs(self, db: AsyncSession, dishes: Sequence[Dish]) -> list[refs.Ref]:
        found: list[refs.Ref] = []
        for dish, card in zip(dishes, await service.cards(db, dishes), strict=True):
            live = dish.status == lifecycle.PUBLISHED
            found.append(
                refs.Ref(
                    id=dish.id,
                    title=dish.name,
                    line=dish.tagline,
                    image=_thumb(card),
                    path=service.path(dish) if live else None,
                    live=live,
                    caution=dish.allergens or None,
                    changed=dish.signed_off_at,
                )
            )
        return found

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        dishes = list(await db.scalars(select(Dish).where(Dish.id.in_(list(ids)))))
        return {ref.id: ref for ref in await self._refs(db, dishes)}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        statement = select(Dish)
        if q:
            statement = statement.where(_matching(Dish.name, q))
        rows = list(await db.scalars(_page(statement, Dish.id, cursor, limit)))
        last = rows[limit - 1] if len(rows) > limit else None
        return {
            "items": await self._refs(db, rows[:limit]),
            "next_cursor": None if last is None else _next(last.updated_at, last.id),
        }


class Versions(refs.Source):
    type = "dishes.version"
    label = "Dish versions"

    async def _refs(self, db: AsyncSession, rows: Sequence[tuple[Version, Dish]]) -> list[refs.Ref]:
        dishes = list({dish.id: dish for _version, dish in rows}.values())
        cards = {
            dish.id: card
            for dish, card in zip(dishes, await service.cards(db, dishes), strict=True)
        }
        found: list[refs.Ref] = []
        for version, dish in rows:
            live = dish.status == lifecycle.PUBLISHED
            found.append(
                refs.Ref(
                    id=version.id,
                    title=f"{dish.name}: {version.name}",
                    line=version.change,
                    image=_thumb(cards[dish.id]),
                    path=service.path(dish) if live else None,
                    live=live,
                    caution=dish.allergens or None,
                    changed=dish.signed_off_at,
                )
            )
        return found

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        rows = await db.execute(
            select(Version, Dish)
            .join(Dish, Dish.id == Version.dish_id)
            .where(Version.id.in_(list(ids)))
        )
        return {ref.id: ref for ref in await self._refs(db, [(v, d) for v, d in rows])}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        statement = select(Version, Dish).join(Dish, Dish.id == Version.dish_id)
        if q:
            # As its title reads, so "bread: dairy" finds it as "dairy" does.
            statement = statement.where(_matching(Dish.name + ": " + Version.name, q))
        found = await db.execute(_page(statement, Version.id, cursor, limit))
        rows = [(version, dish) for version, dish in found]
        last = rows[limit - 1] if len(rows) > limit else None
        return {
            "items": await self._refs(db, rows[:limit]),
            "next_cursor": None if last is None else _next(last[1].updated_at, last[0].id),
        }


REFS: tuple[refs.Source, ...] = (Dishes(), Versions())
