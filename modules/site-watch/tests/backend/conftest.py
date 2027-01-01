"""The backend tests' own fixtures: a site with site-watch on it, `Watch`, which looks at
another whose pages are what a test says they are (`harness.fake_outside`), and hears
each notice instead of sending it."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from site_watch import registry, service
from site_watch.models import Site
from site_watch.schemas import WatchedSiteOpened, WatchedSites
from sqlalchemy import select, text

from harness.fake_outside import FakeOutside, Says
from kernel import Database, clock, email, outside
from kernel.app import create_app
from kernel.config import KernelConfig
from kernel.modules import load_module

MODULE = Path(__file__).resolve().parents[2]
SHOP = "https://shop.example"
IANA = "https://data.iana.org/rdap/dns.json"
REGISTRY = "https://rdap.example-registry.net/v1"
NOBODY = uuid.UUID(int=1)


def html(title: str = "Shop", body: str = "<p>Words on it.</p>", head: str = "") -> str:
    return f"<!doctype html><title>{title}</title>{head}<body>{body}</body>"


@dataclass
class Watch:
    database: Database
    web: FakeOutside
    #: Each notice, as the template would write it.
    told: list[tuple[str, dict[str, str | int]]] = field(default_factory=list)
    site: uuid.UUID = NOBODY

    def says(self, path: str, answer: int | str | Says, *, at: str = SHOP) -> None:
        """What an address of the watched site answers: a status, a page, or `Says`'s own."""
        if isinstance(answer, int):
            answer = Says(status=answer)
        elif isinstance(answer, str):
            answer = Says(body=answer)
        self.web.answers[at + path] = answer

    def fine(self, *paths: str) -> None:
        for path in paths:
            del self.web.answers[SHOP + path]

    async def add(self, typed: str = "shop.example") -> None:
        async with self.database.sessions() as db:
            self.site = await service.add(db, typed, by=NOBODY)
            await db.commit()

    async def look(self, how: service.How = "round", *, after: float = 0) -> None:
        """A look, `after` so many seconds."""
        if after:
            clock.advance(after)
        await service.look(self.database.sessions, self.site, how)

    async def twice(self, *, after: float = 0) -> None:
        """A look, and the one that makes sure a minute later if it asked for one."""
        await self.look(after=after)
        if await self.waiting("again"):
            await self.look("again", after=61)

    async def waiting(self, how: str) -> bool:
        """Whether a look of this kind is asked for. It isn't after this."""
        async with self.database.sessions() as db:
            gone = await db.execute(
                text(
                    "DELETE FROM kernel_job WHERE name = 'site-watch.look'"
                    " AND payload::jsonb ->> 'how' = :how"
                    " AND payload::jsonb ->> 'site' = :site"
                ),
                {"how": how, "site": str(self.site)},
            )
            await db.commit()
        return bool(gone.rowcount)  # type: ignore[attr-defined]

    async def opened(self) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.one(db, self.site)
        # As the route answers it: every key named, none missing.
        assert set(WatchedSiteOpened.model_validate(found).model_dump()) == set(found)
        return found

    async def listed(self) -> list[dict[str, Any]]:
        async with self.database.sessions() as db:
            found = await service.sites(db)
        WatchedSites.model_validate(found)
        items: list[dict[str, Any]] = found["items"]
        return items

    async def stands(self) -> dict[str, tuple[str, str | None]]:
        """Each thing by its name, with how it stands and what's wrong, in words."""
        return {
            f"{each['kind']} {each['key']}".strip(): (each["state"], each["says"])
            for each in (await self.opened())["checks"]
        }

    async def troubles(self) -> list[tuple[str, bool]]:
        """What broke, and whether it still is."""
        return [
            (each["says"], each["ended_at"] is None) for each in (await self.opened())["troubles"]
        ]

    async def change(self, **changes: Any) -> None:
        async with self.database.sessions() as db:
            site = (await db.scalars(select(Site).where(Site.id == self.site))).one()
            given = {"name": site.name, "paths": site.paths, "on": site.on, "version": site.version}
            await service.change(db, self.site, **{**given, **changes}, by=NOBODY)
            await db.commit()

    def heard(self) -> list[str]:
        """The headlines since this was last asked."""
        found = [str(context["headline"]) for _, context in self.told]
        self.told.clear()
        return found


@pytest.fixture
def web() -> Iterator[FakeOutside]:
    """The rest of the internet. Its registry knows `shop.example`, good for a year."""
    found = FakeOutside()
    found.answers[IANA] = Says(body=f'{{"services": [[["example"], ["{REGISTRY}/"]]]}}')
    runs_out(found, 365)
    # A site that isn't MechFrame's, until a test says it is.
    found.answers[f"{SHOP}/api/kernel/rehearsals"] = Says(status=404)
    found.answers[f"{SHOP}/sitemap.xml"] = Says(status=404)
    before = outside.use(found.transport)
    registry.forget()
    yield found
    outside.use(before)
    clock.reset()


def runs_out(web: FakeOutside, days: int, name: str = "shop.example") -> None:
    when = (clock.now() + timedelta(days=days, minutes=1)).isoformat().replace("+00:00", "Z")
    web.answers[f"{REGISTRY}/domain/{name}"] = Says(
        body=f'{{"events": [{{"eventAction": "expiration", "eventDate": "{when}"}}]}}'
    )


@pytest_asyncio.fixture(loop_scope="session")
async def watch(
    database: Database, web: FakeOutside, migrated_url: str, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Watch]:
    config = KernelConfig(
        database_url=migrated_url,
        site_name="The watcher",
        site_url="https://watcher.example",
        secret_key="s" * 40,
        debug=True,
        jobs_in_web=False,
        modules="site-watch",
    )
    app = create_app(modules=[load_module(MODULE / "module.json")], config=config)
    found = Watch(database, web)

    async def hear(
        db: Any, permission: str, key: str, context: dict[str, str | int], *, link: str
    ) -> list[uuid.UUID]:
        assert permission == service.MANAGE
        rendered = email.render(key, {**context, "link": f"https://watcher.example{link}"})
        email.check("who@example.com", rendered.subject, rendered.text, rendered.html)
        found.told.append((key, context))
        return []

    monkeypatch.setattr(service.notifications, "notify_holders", hear)
    async with app.router.lifespan_context(app):
        yield found
