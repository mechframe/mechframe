"""The backend tests' own fixture: a small site, `Site`, with feeds on it, whose other
modules publish what a test says they do. The kernel's own reads of what's new and of
each thing's page have their tests in the kernel's suite; the contract suite here reads
a real blog's."""

from __future__ import annotations

import uuid
import xml.etree.ElementTree as ET
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from feeds import service
from feeds.schemas import FeedsSave, FeedsView
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, clock, lifecycle, refs, search, server_copy
from kernel.app import create_app
from kernel.config import KernelConfig
from kernel.modules import load_module

MODULE = Path(__file__).resolve().parents[2]
URL = "https://studio.example"
START = datetime(2029, 12, 1, 9, 30, tzinfo=UTC)
#: The names a feed's own tags go by.
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "media": "http://search.yahoo.com/mrss/",
}

KINDS = (
    lifecycle.Kind("blog.post", "Post", "blog", "Blog"),
    lifecycle.Kind("discography.release", "Release", "discography", "Discography"),
    lifecycle.Kind("pages.page", "Page", "pages", "Pages"),
    lifecycle.Kind("shop.product", "Product", "shop", "Shop"),
    # One no search source knows: it has no page to send anyone to.
    lifecycle.Kind("notes.note", "Note", "notes", "Notes"),
)


def preview(path: str, title: str, **more: Any) -> server_copy.Preview:
    given: dict[str, Any] = {"description": f"About {title}.", "image": None}
    return server_copy.Preview(f"{URL}{path}", title, **(given | more))


@dataclass
class Site:
    database: Database
    http: httpx.AsyncClient
    #: What's live, by its id: what kind it is, when it went live and what its page says.
    live: dict[uuid.UUID, tuple[str, datetime, server_copy.Preview | Exception | None]] = field(
        default_factory=dict
    )
    on: set[str] = field(default_factory=lambda: {kind.module for kind in KINDS})
    #: How often a page was asked what it says.
    read: int = 0

    def add(
        self, kind: str, title: str, *, hours: float = 0, says: Any = None, **more: Any
    ) -> uuid.UUID:
        made = uuid.uuid4()
        path = f"/{kind.split('.')[0]}/{title.lower().replace(' ', '-')}"
        self.live[made] = (
            kind,
            START + timedelta(hours=hours),
            preview(path, title, **more) if says is None else says,
        )
        return made

    async def get(self, path: str = "/feed", status: int = 200) -> str:
        found = await self.http.get(path)
        assert found.status_code == status, found.text
        if status == 200:
            assert found.headers["content-type"] == "application/rss+xml; charset=utf-8"
        return found.text

    async def feed(self, path: str = "/feed") -> ET.Element:
        channel = ET.fromstring(await self.get(path)).find("channel")  # noqa: S314 - our own
        assert channel is not None
        return channel

    async def titles(self, path: str = "/feed") -> list[str | None]:
        return [item.findtext("title") for item in (await self.feed(path)).iter("item")]

    async def view(self) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.view(db)
        # As the route answers it: every key named, none missing.
        assert set(FeedsView.model_validate(found).model_dump()) == set(found)
        return found

    async def choose(
        self,
        kinds: Iterable[str] = ("blog.post", "discography.release", "shop.product"),
        *,
        version: int | None = None,
        whole: bool = True,
        most: int = 20,
    ) -> None:
        async with self.database.sessions() as db:
            if version is None:
                version = (await service.view(db))["version"]
            body = FeedsSave(version=version, kinds=list(kinds), whole=whole, most=most)
            await service.save(db, body, by=None)
            await db.commit()


@pytest_asyncio.fixture(loop_scope="session")
async def site(
    database: Database, migrated_url: str, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Site]:
    config = KernelConfig(
        database_url=migrated_url,
        site_name="Example Studio",
        site_url=URL,
        secret_key="s" * 40,
        debug=True,
        jobs_in_web=False,
        modules="feeds",
    )
    app = create_app(modules=[load_module(MODULE / "module.json")], config=config)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=URL) as http:
            held = Site(database, http)

            async def kinds(db: AsyncSession) -> list[lifecycle.Kind]:
                return [kind for kind in KINDS if kind.module in held.on]

            async def newest(
                db: AsyncSession, types: Iterable[str], *, each: int
            ) -> list[lifecycle.Live]:
                live = [lifecycle.Live(kind, made, at) for made, (kind, at, _) in held.live.items()]
                live.sort(key=lambda one: one.published_at, reverse=True)
                return [
                    one
                    for at, one in enumerate(live)
                    if one.type in set(types)
                    and one.type.split(".")[0] in held.on
                    and sum(newer.type == one.type for newer in live[:at]) < each
                ]

            async def says(
                db: AsyncSession, content_type: str, content_id: uuid.UUID
            ) -> server_copy.Preview | None:
                held.read += 1
                kind, _, said = held.live[content_id]
                assert kind == content_type
                if isinstance(said, Exception):
                    raise said
                return said

            async def types(db: AsyncSession) -> dict[str, str]:
                return {
                    "blog.post": "Posts",
                    "discography.release": "Albums",
                    "media.video": "Videos",
                }

            monkeypatch.setattr(lifecycle, "kinds", kinds)
            monkeypatch.setattr(lifecycle, "newest", newest)
            monkeypatch.setattr(server_copy, "preview", says)
            monkeypatch.setattr(refs, "types", types)
            monkeypatch.setattr(
                search, "searched", lambda: [kind.type for kind in KINDS if kind.module != "notes"]
            )
            yield held
    clock.reset()
