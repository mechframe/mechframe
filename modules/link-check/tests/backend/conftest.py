"""The backend tests' own fixture: a small site, `Site`, whose pages are what a test
says they are, with link-check on it, and the rest of the internet in memory
(`harness.fake_outside`)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from link_check import asking, service
from link_check.schemas import LinkOpened, Links, Summary
from sqlalchemy.ext.asyncio import AsyncSession

from harness.fake_outside import FakeOutside, Says
from kernel import Database, clock, outside, server_copy
from kernel.app import create_app
from kernel.config import KernelConfig
from kernel.modules import load_module
from kernel.server_copy import Entry, Html, Moved, Page, cleaned

MODULE = Path(__file__).resolve().parents[2]
DAY = 24 * 60 * 60.0
Held = dict[str, Page | Moved | Exception | None]


def page(*words: Any, title: str = "About us", **more: Any) -> Page:
    return Page(title, "What there is to know.", [*words], **more)


def a(address: str, says: str = "a link") -> Html:
    """A link as a post's Markdown has it: the kernel's own `link` takes fewer."""
    return cleaned(f'<p><a href="{address}">{says}</a></p>')


def img(address: str, alt: str = "a picture") -> Html:
    return cleaned(f'<p><img src="{address}" alt="{alt}"></p>')


class _Pages(server_copy.Pages):
    def __init__(self, held: Held, unlisted: set[str]) -> None:
        self.held, self.unlisted = held, unlisted

    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> Page | Moved | None:
        found = self.held.get(path)
        if isinstance(found, Exception):
            raise found
        return found

    async def sitemap(self, db: AsyncSession) -> list[Entry]:
        return [Entry(path) for path in self.held if path not in self.unlisted]


@dataclass
class Site:
    database: Database
    web: FakeOutside
    #: Its pages by address, which a test changes as an editor would, and the ones
    #: the sitemap leaves out.
    held: Held
    unlisted: set[str]

    def says(self, **answers: Any) -> None:
        """What `https://<name>.example/` answers: a status, or `Says`'s own."""
        for name, given in answers.items():
            self.web.answers[at(name)] = given if isinstance(given, Says) else Says(status=given)

    async def look(self) -> None:
        await service.look(self.database.sessions)

    async def ask(self) -> None:
        await service.ask(self.database.sessions)

    async def checked(self) -> None:
        """A look, then every ask it calls for: those that wait a minute included."""
        await self.look()
        await self.ask()
        clock.advance(61)
        await self.ask()

    async def links(self, **asked: Any) -> list[dict[str, Any]]:
        wanted = {"show": None, "q": None, "cursor": None} | asked
        async with self.database.sessions() as db:
            found = await service.links(db, **wanted)
        # As the route answers it: every key named, none missing.
        assert set(Links.model_validate(found).model_dump()) == set(found)
        items: list[dict[str, Any]] = found["items"]
        return items

    async def stands(self) -> dict[str, tuple[str, str | None]]:
        """Each address with how it stands and why."""
        return {each["address"]: (each["state"], each["why"]) for each in await self.links()}

    async def one(self, address: str) -> dict[str, Any]:
        [found] = [each for each in await self.links() if each["address"] == address]
        async with self.database.sessions() as db:
            opened = await service.one(db, uuid.UUID(found["id"]))
        LinkOpened.model_validate(opened)
        return opened

    async def check(self, address: str) -> dict[str, Any] | None:
        ident = uuid.UUID((await self.one(address))["id"])
        async with self.database.sessions() as db:
            return await service.check(db, ident)

    async def fine(self, address: str, fine: bool = True) -> None:
        ident = uuid.UUID((await self.one(address))["id"])
        async with self.database.sessions() as db:
            await service.say_fine(db, ident, fine, by=uuid.uuid4())
            await db.commit()

    async def summary(self) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.summary(db)
        Summary.model_validate(found)
        return found


def at(name: str) -> str:
    return f"https://{name.replace('_', '-')}.example/"


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeOutside]:
    """The rest of the internet, which nobody waits a second for between two asks."""
    found = FakeOutside()
    monkeypatch.setattr(asking, "GAP_SECONDS", 0.0)
    before = outside.use(found.transport)
    yield found
    outside.use(before)


@pytest_asyncio.fixture(loop_scope="session")
async def site(database: Database, web: FakeOutside, migrated_url: str) -> AsyncIterator[Site]:
    held: Held = {"/": page(title="Home"), "/about": page()}
    unlisted: set[str] = set()
    config = KernelConfig(
        database_url=migrated_url,
        site_name="Example Studio",
        site_url="https://studio.example",
        secret_key="s" * 40,
        debug=True,
        jobs_in_web=False,
        modules="link-check",
    )
    app = create_app(
        modules=[load_module(MODULE / "module.json")],
        config=config,
        site=server_copy.SitePages(
            public=("/", "/about", "/more/:slug"), pages=_Pages(held, unlisted)
        ),
    )
    async with app.router.lifespan_context(app):
        yield Site(database, web, held, unlisted)
    clock.reset()
