"""The backend tests' own fixture: a small site, `Site`, whose pages are what a test
says they are, with redirects on it, asked as a browser, a search engine or a
script would."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from redirects import service
from redirects.models import Missed
from redirects.schemas import MissedList, PastedList, Redirects
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, Problem, clock, server_copy
from kernel.app import create_app
from kernel.config import KernelConfig
from kernel.modules import load_module
from kernel.server_copy import Entry, Moved, Page

MODULE = Path(__file__).resolve().parents[2]
URL = "https://studio.example"
#: What each kind of visitor says of itself.
WHO: Mapping[str, Mapping[str, str]] = {
    "person": {"Sec-Fetch-Dest": "document"},
    "search": {"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1)"},
    "script": {"User-Agent": "curl/9"},
}
STAFF = uuid.uuid4()
Held = dict[str, Page | Moved | None]


class _Pages(server_copy.Pages):
    def __init__(self, held: Held) -> None:
        self.held = held

    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> Page | Moved | None:
        return self.held.get(path)

    async def sitemap(self, db: AsyncSession) -> list[Entry]:
        return []


@dataclass
class Site:
    database: Database
    http: httpx.AsyncClient
    #: Its pages by address, which a test changes as an editor would.
    held: Held

    async def visit(self, path: str, who: str = "person") -> str | None:
        """Where a visitor at `path` is sent, or None for a page not found."""
        found = await self.http.get(path, headers=WHO[who])
        assert found.status_code in (200, 301, 404), found.text
        return {200: "here", 404: None}.get(found.status_code) or found.headers.get("location")

    async def add(self, old: str, to: str, *, under: bool = False, rest: bool = False) -> uuid.UUID:
        async with self.database.sessions() as db:
            made = await service.add(db, old=old, to=to, under=under, rest=rest, by=STAFF)
            await db.commit()
            return made.id

    async def refused(self, old: str, to: str, **more: bool) -> dict[str, list[str]]:
        """What's said of one that can't be added, by field."""
        with pytest.raises(Problem) as refused:
            await self.add(old, to, **more)
        assert (refused.value.status, refused.value.code) == (422, "redirects.not_usable")
        return dict(refused.value.errors or {})

    async def list(self, **asked: Any) -> list[dict[str, Any]]:
        async with self.database.sessions() as db:
            found = await service.page(db, **({"q": None, "cursor": None} | asked))
        # As the route answers it: every key named, none missing.
        assert set(Redirects.model_validate(found).model_dump()) == set(found)
        items: list[dict[str, Any]] = found["items"]
        return items

    async def paste(self, text: str, *, save: bool = False) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.many(db, text, save=save, by=STAFF)
            await db.commit()
        PastedList.model_validate(found)
        return found

    async def missed(self) -> dict[str, tuple[int, int]]:
        """What the page lists as asked for and not here: by people, by search engines."""
        async with self.database.sessions() as db:
            found = await service.missed(db)
        MissedList.model_validate(found)
        return {each["path"]: (each["people"], each["searches"]) for each in found["items"]}

    async def counted(self) -> dict[str, tuple[int, int]]:
        """What's written down, listed or not."""
        async with self.database.sessions() as db:
            rows = await db.scalars(select(Missed))
            return {row.path: (row.people, row.searches) for row in rows}

    async def says(self) -> list[tuple[str, str]]:
        """What the Dashboard says, and why."""
        async with self.database.sessions() as db:
            return [(each.what, each.why) for each in await service.items(db)]


@pytest_asyncio.fixture(loop_scope="session")
async def site(database: Database, migrated_url: str) -> AsyncIterator[Site]:
    held: Held = {
        path: Page(path.strip("/").title() or "Home", "What there is to know.", [])
        for path in ("/", "/about", "/blog", "/blog/spring", "/shop")
    }
    config = KernelConfig(
        database_url=migrated_url,
        site_name="Example Studio",
        site_url=URL,
        old_site_hosts="old-studio.example",
        secret_key="s" * 40,
        debug=True,
        jobs_in_web=False,
        modules="redirects",
    )
    app = create_app(
        modules=[load_module(MODULE / "module.json")],
        config=config,
        site=server_copy.SitePages(
            public=("/", "/about", "/blog", "/blog/:slug", "/shop"), pages=_Pages(held)
        ),
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=URL) as http:
            yield Site(database, http, held)
    clock.reset()
