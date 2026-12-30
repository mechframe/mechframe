"""The backend tests' own fixtures: the kernel's registries hold
swap-picker's type and its versions, as an app with the module on does, for
tests that call the service without an app; the site's code gives it places, two renders and
a colour; the media library's files have addresses; and a made-up `pantry`
module gives dishes for a choice to be, each with an allergen line of its own,
so these tests need no other module (nutrition-facts')."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from swap_picker.options import Color, Options, Place, Render, given

from kernel import audit, lifecycle, options, refs, revisions, server_copy, storage
from kernel.modules import InstalledModule, Manifest
from kernel.settings import settings

from ..conftest import make_image, make_person, make_role

FILES = "https://files.swap.test"
CAUTION = "Contains wheat, milk and oats."
SIGNED = datetime(2026, 12, 1, 15, 30, tzinfo=UTC)


class Shelf(refs.Source):
    """Things kept in memory, found by title, a page at a time by their place."""

    def __init__(self, type_: str, label: str) -> None:
        self.type, self.label = type_, label
        self.rows: dict[uuid.UUID, refs.Ref] = {}

    def add(self, title: str, *, live: bool = True, changed: datetime | None = SIGNED) -> uuid.UUID:
        ident = uuid.uuid4()
        path = "/dishes/tart" if live else None
        self.rows[ident] = refs.Ref(
            ident, title, "A dish", None, path, live, caution=CAUTION, changed=changed
        )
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
        self.now = {"pantry", "swap-picker"}

    async def on(self, db: Any, *, fresh: bool = False) -> frozenset[str]:
        return frozenset(self.now)


class Pantry:
    """The made-up module: its dishes, and its switch."""

    def __init__(self) -> None:
        self.dishes = Shelf("pantry.dish", "Dishes")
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
    module = InstalledModule(manifest, referable=(made.dishes,))
    refs.install(refs.build([module]), made.switches)
    yield made
    refs.install(before[0], before[1], pointers=before[2], pages=before[3])


@pytest.fixture(autouse=True)
def site_options() -> Iterator[Any]:
    """The site's options: two renders, a colour, and places no other test
    fills. Called, it gives others, or none."""
    before = dict(options._installed)

    def give(value: Options | None) -> None:
        options.install({} if value is None else {"swap-picker": value})

    give(some_options())
    yield give
    options.install(before)


def some_options(**fields: Any) -> Options:
    given: dict[str, Any] = {
        "places": tuple(
            Place(f"{key}-{uuid.uuid4().hex[:12]}", f"the home page, under {key}")
            for key in ("base", "side")
        ),
        "colors": (Color("mint", "Mint", "#BFE8D0"),),
        "renders": (
            Render(
                "oat",
                "Oat",
                "/renders/oat.webp",
                1200,
                900,
                alt="An oat loaf",
                blink="/renders/oat-blink.webp",
            ),
            Render("rye", "Rye", "/renders/rye.webp", 600, 600),
        ),
    }
    return Options(**{**given, **fields})


@pytest.fixture
def place(site_options: Any) -> str:
    """The first of the site's places."""
    return given().places[0].key


@pytest.fixture(autouse=True)
def swap_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    from swap_picker.lifecycle import PUBLISHABLE
    from swap_picker.revisions import REVISIONS

    monkeypatch.setattr(audit, "_owners", audit._owners | {"media", "swap-picker"})
    monkeypatch.setattr(lifecycle, "_publishable", {"swap-picker.picker": PUBLISHABLE[0]})
    monkeypatch.setattr(revisions, "_sources", {"swap-picker.picker": REVISIONS[0]})
    monkeypatch.setattr(revisions, "_switches", None)
    monkeypatch.setattr(storage, "public_url", lambda key: f"{FILES}/{key}")
    monkeypatch.setitem(settings.models, server_copy.SECTION, server_copy.SiteSettings)


__all__ = [
    "CAUTION",
    "FILES",
    "SIGNED",
    "Pantry",
    "make_image",
    "make_person",
    "make_role",
    "some_options",
]
