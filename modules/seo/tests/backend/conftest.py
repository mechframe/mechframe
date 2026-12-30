"""The backend tests' own fixture: a small site, `Site`, whose pages are what a
test says they are, with seo on it, a real worker, and a bucket in memory."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from seo import service
from seo.models import SeoPicture
from seo.schemas import Colours, SeoPages, SeoSite
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, server_copy, storage
from kernel.app import create_app
from kernel.config import KernelConfig
from kernel.modules import load_module
from kernel.server_copy import Entry, Moved, Page, h1, p

MODULE = Path(__file__).resolve().parents[2]
CDN = "https://cdn.site.test"
DARK = Colours(ground="#0d0d10", ink="#f4efe6", accent="#ffb000")


def page(title: str = "About us", **more: Any) -> Page:
    """A page with nothing wrong with it, but for what a test gives."""
    given: dict[str, Any] = {
        "description": f"What there is to know: {title}.",
        "words": [h1(title), p("Some words about it.")],
        "image": "/own.png",
    }
    return Page(title, **(given | more))


@dataclass
class Bucket:
    """The public bucket, in memory."""

    files: dict[str, bytes] = field(default_factory=dict)
    on: bool = True
    fails: bool = False


class _Pages(server_copy.Pages):
    def __init__(self, held: dict[str, Page | Moved | Exception | None]) -> None:
        self.held = held

    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> Page | Moved | None:
        found = self.held.get(path)
        if isinstance(found, Exception):
            raise found
        return found

    async def sitemap(self, db: AsyncSession) -> list[Entry]:
        return [Entry(path) for path in self.held]


@dataclass
class Site:
    app: FastAPI
    database: Database
    bucket: Bucket
    #: Its pages by address, which a test changes as an editor would.
    held: dict[str, Page | Moved | Exception | None]

    async def work(self) -> None:
        await self.app.state.worker.run_due()

    async def look(self) -> None:
        """Looks at the whole site, then draws what the rule owes."""
        await service.look(self.database.sessions)
        await self.work()

    async def pages(self, **asked: Any) -> list[dict[str, Any]]:
        wanted = {"show": None, "q": None, "cursor": None} | asked
        async with self.database.sessions() as db:
            found = await service.pages(db, **wanted)
        assert SeoPages.model_validate(found).model_dump() == found  # as the route answers it
        items: list[dict[str, Any]] = found["items"]
        return items

    async def row(self, path: str) -> dict[str, Any]:
        [found] = [each for each in await self.pages() if each["path"] == path]
        return found

    async def faults(self, path: str) -> list[str]:
        found: list[str] = (await self.row(path))["faults"]
        return found

    async def site(self) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.site(db)
        assert SeoSite.model_validate(found).model_dump() == found
        return found

    async def rule(self, on: bool, colours: Colours = DARK) -> None:
        async with self.database.sessions() as db:
            await service.rule(db, on, colours, by=None)  # type: ignore[arg-type]
            await db.commit()

    async def made(self, path: str) -> SeoPicture | None:
        async with self.database.sessions() as db:
            found: SeoPicture | None = await db.scalar(
                select(SeoPicture).where(SeoPicture.path == path, SeoPicture.replaced_at.is_(None))
            )
            return found

    async def head(self, path: str) -> str:
        """The page's own head, as a visitor is sent it."""
        async with AsyncClient(
            transport=ASGITransport(self.app), base_url="http://testserver"
        ) as client:
            return (await client.get(path)).text.partition("</head>")[0]


@pytest.fixture
def bucket(monkeypatch: pytest.MonkeyPatch) -> Bucket:
    found = Bucket()

    def public_url(key: str) -> str:
        if not found.on:
            raise storage.StorageNotConfigured("Public links are off.")
        return f"{CDN}/{key}"

    async def put(key: str, data: bytes, **_: object) -> storage.StoredFile:
        if found.fails:
            raise storage.StorageError("The store said no.")
        found.files[key] = bytes(data)
        return storage.StoredFile(key=key, size=len(data), content_type="image/png", inline=True)

    async def delete(key: str, **_: object) -> None:
        if found.fails:
            raise storage.StorageError("The store said no.")
        found.files.pop(key, None)

    monkeypatch.setattr(storage, "public_url", public_url)
    monkeypatch.setattr(storage, "put", put)
    monkeypatch.setattr(storage, "delete", delete)
    return found


@pytest_asyncio.fixture(loop_scope="session")
async def site(database: Database, bucket: Bucket, migrated_url: str) -> AsyncIterator[Site]:
    held: dict[str, Page | Moved | Exception | None] = {"/": page("Home"), "/about": page()}
    config = KernelConfig(
        database_url=migrated_url,
        site_name="Example Studio",
        site_url="http://testserver",
        secret_key="s" * 40,
        debug=True,
        jobs_in_web=False,
        modules="seo",
    )
    app = create_app(
        modules=[load_module(MODULE / "module.json")],
        config=config,
        site=server_copy.SitePages(public=("/", "/about", "/more/:slug"), pages=_Pages(held)),
    )
    async with app.router.lifespan_context(app):
        yield Site(app, database, bucket, held)
