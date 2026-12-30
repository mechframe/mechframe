"""The backend tests' own fixtures: the kernel's registries hold episodes'
type and its versions, as an app with episodes on does, for tests that call the service without
an app; the media library's files have addresses; and a made-up `pantry`
module gives things for an episode to be about, dishes and jars, so these
tests need no other module."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import audit, lifecycle, options, refs, revisions, search, server_copy, storage
from kernel.modules import InstalledModule, Manifest
from kernel.settings import settings

FILES = "https://files.episodes.test"


class Shelf(refs.Source):
    """Things kept in memory, found by title, a page at a time by their place."""

    def __init__(self, type_: str, label: str) -> None:
        self.type, self.label = type_, label
        self.rows: dict[uuid.UUID, refs.Ref] = {}
        #: The ids of each `find`, for a test that counts them.
        self.asked: list[tuple[uuid.UUID, ...]] = []

    def add(self, title: str, *, live: bool = True, path: str | None = "/dishes/tart") -> uuid.UUID:
        ident = uuid.uuid4()
        self.rows[ident] = refs.Ref(ident, title, "A dish", None, path if live else None, live)
        return ident

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        self.asked.append(tuple(ids))
        return {each: self.rows[each] for each in ids if each in self.rows}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        if cursor is not None and not cursor.isdecimal():
            raise ValueError(f"{cursor!r} isn't a page.")
        start = int(cursor or 0)
        found = [each for each in self.rows.values() if (q or "").lower() in each.title.lower()]
        more = len(found) > start + limit
        return {
            "items": found[start : start + limit],
            "next_cursor": str(start + limit) if more else None,
        }


class Switches:
    """The modules on, as the registry answers."""

    def __init__(self) -> None:
        self.now = {"pantry", "episodes"}

    async def on(self, db: Any, *, fresh: bool = False) -> frozenset[str]:
        return frozenset(self.now)


class Pantry:
    """The made-up module: its two shelves, and its switch."""

    def __init__(self) -> None:
        self.dishes = Shelf("pantry.dish", "Dishes")
        self.jars = Shelf("pantry.jar", "Jars")
        self.switches = Switches()

    def off(self) -> None:
        self.switches.now.discard("pantry")


def _module(module_id: str, *sources: refs.Source) -> InstalledModule:
    manifest = Manifest.from_dict(
        {
            "id": module_id,
            "name": module_id.title(),
            "version": "0.1.0",
            "requires": {"modules": {}},
        }
    )
    return InstalledModule(manifest, referable=sources)


@pytest.fixture(autouse=True)
def pantry() -> Iterator[Pantry]:
    from episodes.refs import REFS

    before = (refs._sources, refs._switches, refs._pointers, refs._pages)
    made = Pantry()
    modules = [_module("pantry", made.dishes, made.jars), _module("episodes", *REFS)]
    refs.install(refs.build(modules), made.switches)
    yield made
    refs.install(before[0], before[1], pointers=before[2], pages=before[3])


@pytest.fixture(autouse=True)
def site_options() -> Iterator[Any]:
    """Gives episodes its options, as the site's code does; none until it's called."""
    before = dict(options._installed)

    def give(value: object | None) -> None:
        options.install({} if value is None else {"episodes": value})

    give(None)
    yield give
    options.install(before)


@pytest.fixture(autouse=True)
def episodes_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    from episodes.lifecycle import PUBLISHABLE
    from episodes.revisions import REVISIONS
    from episodes.search import SEARCH

    monkeypatch.setattr(audit, "_owners", audit._owners | {"episodes", "media"})
    monkeypatch.setattr(lifecycle, "_publishable", {"episodes.episode": PUBLISHABLE[0]})
    monkeypatch.setattr(search, "_sources", {"episodes.episode": SEARCH[0]})
    monkeypatch.setattr(revisions, "_sources", {"episodes.episode": REVISIONS[0]})
    monkeypatch.setattr(revisions, "_switches", None)
    monkeypatch.setattr(storage, "public_url", lambda key: f"{FILES}/{key}")
    monkeypatch.setitem(settings.models, server_copy.SECTION, server_copy.SiteSettings)
