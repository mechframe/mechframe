"""A page's versions, and the trash (kernel.revisions, hook 15, decision 0134;
`dev plans/contracts/revisions.md`).

**A version** is what the editor saves: the words, the address and the page's
places in the menus.

**Brought back,** the page keeps the address it has now when another page, or
the site itself, has the one it had then.

**Out of the trash,** a page is a draft with its id, at the next free address if
its own was taken, and the addresses that led to it lead to it again where no
page has them since. A delete puts nothing off, so there's nothing to let go of.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, lifecycle, revisions, server_copy
from pages import service
from pages.models import Move, Page


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


class Pages(revisions.Source):
    type = service.CONTENT_TYPE
    label = "Page"
    edit = "pages.page.write"
    delete = "pages.page.publish"
    link = "/admin/pages/{id}"
    labels: ClassVar[Mapping[str, str]] = {
        "title": "Title",
        "body": "Page",
        "address": "Address",
        "in_header": "In the header",
        "in_footer": "In the footer",
        "menu_order": "Place",
        "search_title": "Search title",
        "search_description": "Search description",
    }

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        page = await db.get(Page, id)
        if page is None:
            return None
        return revisions.Fields(
            title=page.title,
            live=page.status == lifecycle.PUBLISHED,
            values={name: getattr(page, name) for name in service.FIELDS},
            aside={
                "version": page.version,
                "created_at": _when(page.created_at),
                "published_at": _when(page.published_at),
                "moves": await service.moves_of(db, id),
            },
            saved_at=page.updated_at,
        )

    async def put_back(
        self,
        db: AsyncSession,
        id: uuid.UUID,
        values: Mapping[str, Any],
        *,
        version: int,
        by: uuid.UUID,
    ) -> revisions.Restored:
        page = await service.get(db, id, lock=True)
        routes = server_copy.routes()
        kept, left = dict(values), []
        if kept["address"] != page.address and not await service.free(
            db, kept["address"], routes, id
        ):
            left.append(f"the address {kept.pop('address')}")
        saved = await service.change(db, id, version, kept, by=by, routes=routes)
        return revisions.Restored(saved.version, left)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside, left = fields.values, fields.aside, []
        address = await service.next_free(db, values["address"], server_copy.routes())
        if address != values["address"]:
            left.append(f"the address {values['address']}")
        page = Page(
            id=id,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            title=values["title"],
            address=address,
            body=values.get("body", ""),
            search_title=values.get("search_title"),
            search_description=values.get("search_description"),
            in_header=values.get("in_header", False),
            in_footer=values.get("in_footer", False),
            menu_order=values.get("menu_order", 0),
            updated_by=by,
            published_at=_at(aside.get("published_at")),
            created_at=_at(aside.get("created_at")) or clock.now(),
            updated_at=clock.now(),
        )
        db.add(page)
        await db.flush()
        moves = aside.get("moves") or []
        taken = set(await db.scalars(select(Page.address).where(Page.address.in_(moves))))
        for old in moves:
            if old not in taken:
                await db.execute(
                    insert(Move)
                    .values(address=old, page_id=id, created_at=clock.now())
                    .on_conflict_do_nothing()
                )
        return revisions.Restored(page.version, left)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        """Nothing outlives a page's own rows."""


REVISIONS: tuple[revisions.Source, ...] = (Pages(),)
