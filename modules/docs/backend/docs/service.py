"""The guides the site has, and what site search and the sitemap keep of them.

A guide's words come from the site's code, already read (`docs.options.given`),
so a visitor's page never waits on the database. `sync` tells the database what
changed: it's safe to run twice, and two at once take turns."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from docs import options
from docs.guides import Kept
from docs.models import DocsPage
from docs.schemas import DocsMenu
from kernel import clock, search

CONTENT_TYPE = "docs.page"
#: The advisory lock two runs of `sync` take turns on.
SYNC_LOCK = 84712091


def menu() -> DocsMenu:
    return options.given().menu


def find(path: str) -> Kept | None:
    return options.given().find(path)


def document(row: DocsPage, kept: Kept) -> search.Document:
    return search.Document(CONTENT_TYPE, row.id, kept.guide.title, kept.words, row.address)


async def sync(db: AsyncSession, *, every: bool = False) -> None:
    """Site search and `docs_page` as the guides are now: the new and the changed
    are indexed and dated, and what's gone is taken out. `every` indexes those
    that haven't changed too, and leaves their dates."""
    await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": SYNC_LOCK})
    guides = options.given().guides
    rows = {row.address: row for row in await db.scalars(select(DocsPage))}
    now = clock.now()
    for address, kept in guides.items():
        row = rows.get(address)
        if row is None:
            row = DocsPage(address=address, digest=kept.digest, changed_at=now)
            db.add(row)
        elif row.digest != kept.digest:
            row.digest, row.changed_at = kept.digest, now
        elif not every:
            continue
        await db.flush()
        await search.index(db, document(row, kept))
    for address, row in rows.items():
        if address not in guides:
            await search.remove(db, CONTENT_TYPE, row.id)
            await db.delete(row)


async def changes(db: AsyncSession) -> dict[str, datetime]:
    """When each guide last changed, by address: none until `sync` has seen it."""
    return {row.address: row.changed_at for row in await db.scalars(select(DocsPage))}
