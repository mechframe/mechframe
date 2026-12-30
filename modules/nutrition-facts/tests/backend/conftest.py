"""The backend tests' own fixtures: the kernel's registries hold
nutrition-facts' type and its versions, as an app with the module on does, for
tests that call the service without an app; and a made-up `pantry` module gives things for a
panel to be for, dishes and jars, so these tests need no other module
(episodes')."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import audit, lifecycle, options, refs, revisions, server_copy
from kernel.modules import InstalledModule, Manifest
from kernel.settings import settings

SIGNED = datetime(2026, 12, 1, 15, 30, tzinfo=UTC)


class Shelf(refs.Source):
    """Things kept in memory, found by title, a page at a time by their place."""

    def __init__(self, type_: str, label: str) -> None:
        self.type, self.label = type_, label
        self.rows: dict[uuid.UUID, refs.Ref] = {}

    def add(self, title: str, *, live: bool = True, changed: datetime | None = SIGNED) -> uuid.UUID:
        ident = uuid.uuid4()
        path = "/dishes/tart" if live else None
        self.rows[ident] = refs.Ref(ident, title, "A dish", None, path, live, changed=changed)
        return ident

    def touch(self, ident: uuid.UUID, changed: datetime | None) -> None:
        """Its people put it right again, at `changed`."""
        self.rows[ident] = replace(self.rows[ident], changed=changed)

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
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
        self.now = {"pantry", "nutrition-facts"}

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


@pytest.fixture(autouse=True)
def pantry() -> Iterator[Pantry]:
    before = (refs._sources, refs._switches, refs._pointers, refs._pages)
    made = Pantry()
    manifest = Manifest.from_dict(
        {"id": "pantry", "name": "Pantry", "version": "0.1.0", "requires": {"modules": {}}}
    )
    module = InstalledModule(manifest, referable=(made.dishes, made.jars))
    refs.install(refs.build([module]), made.switches)
    yield made
    refs.install(before[0], before[1], pointers=before[2], pages=before[3])


@pytest.fixture(autouse=True)
def site_options() -> Iterator[Any]:
    """Gives nutrition-facts its options, as the site's code does; none until it's called."""
    before = dict(options._installed)

    def give(value: object | None) -> None:
        options.install({} if value is None else {"nutrition-facts": value})

    give(None)
    yield give
    options.install(before)


@pytest.fixture(autouse=True)
def nutrition_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    from nutrition_facts.lifecycle import PUBLISHABLE
    from nutrition_facts.revisions import REVISIONS

    monkeypatch.setattr(audit, "_owners", audit._owners | {"nutrition-facts"})
    monkeypatch.setattr(lifecycle, "_publishable", {"nutrition-facts.panel": PUBLISHABLE[0]})
    monkeypatch.setattr(revisions, "_sources", {"nutrition-facts.panel": REVISIONS[0]})
    monkeypatch.setattr(revisions, "_switches", None)
    monkeypatch.setitem(settings.models, server_copy.SECTION, server_copy.SiteSettings)
