"""The backend tests' own fixtures: the kernel's registries know dishes as an
app with it on does, its versions with it, for tests that call the service without an app; the
site's code gives it two renders, a colour and two home page places; the
media library's files have addresses; and events said are kept for the test
to read. The contract suite, which runs the app, never has them."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import audit, events, lifecycle, refs, revisions, search, server_copy, storage
from kernel.settings import settings

from ..conftest import make_image, make_person, make_role, slug

FILES = "https://files.dishes.test"


@pytest.fixture(autouse=True)
def said(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    """Every event dishes says, by name and payload."""
    heard: list[tuple[str, Any]] = []

    async def emit(db: Any, name: str, payload: Any) -> int:
        heard.append((name, payload))
        return 1

    monkeypatch.setattr(events, "emit", emit)
    return heard


@pytest.fixture(autouse=True)
def dishes_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    from dishes import options
    from dishes.lifecycle import PUBLISHABLE
    from dishes.options import Color, Options, Place, Render
    from dishes.refs import REFS
    from dishes.revisions import REVISIONS
    from dishes.search import SEARCH

    given = Options(
        renders=(
            Render(
                "tart",
                "Tomato tart",
                "/renders/tart.webp",
                1200,
                900,
                alt="A whole tomato tart",
                blink="/renders/tart-blink.webp",
            ),
            Render("crust", "Rye crust", "/renders/crust.webp", 600, 600),
        ),
        colors=(Color("mint", "Mint", "#BFE8D0"),),
        home=(Place("wide", "Wide tile"), Place("small", "Small tile")),
    )
    monkeypatch.setattr(options, "site_options", lambda module_id: given)
    monkeypatch.setattr(audit, "_owners", audit._owners | {"dishes", "media"})
    monkeypatch.setattr(lifecycle, "_publishable", {"dishes.dish": PUBLISHABLE[0]})
    monkeypatch.setattr(search, "_sources", {"dishes.dish": SEARCH[0]})
    monkeypatch.setattr(refs, "_sources", {each.type: each for each in REFS})
    monkeypatch.setattr(refs, "_switches", None)
    monkeypatch.setattr(revisions, "_sources", {each.type: each for each in REVISIONS})
    monkeypatch.setattr(revisions, "_switches", None)
    monkeypatch.setattr(storage, "public_url", lambda key: f"{FILES}/{key}")
    monkeypatch.setitem(settings.models, server_copy.SECTION, server_copy.SiteSettings)


#: What a sign-off needs, and one of everything else.
READY: dict[str, Any] = {
    "tagline": "Late summer, on a plate.",
    "summary": "A crisp open tart.\n\nSlow-roasted tomatoes on top.",
    "allergens": "Contains wheat and milk.",
    "picture": {"render": "tart"},
    "color": "mint",
    "parts": [
        {"name": "Roasted tomatoes", "job": "Bring the sweetness", "picture": None},
        {"name": "Rye crust", "job": "Stays crisp", "picture": {"render": "crust"}},
    ],
    "versions": [
        {"name": "Dairy-free", "change": "Almond cheese instead"},
        {"name": "Small plates", "change": "Made four to a tray"},
    ],
}


async def new_dish(
    db: AsyncSession, *, live: bool = True, by: uuid.UUID | None = None, **fields: Any
) -> Any:
    """A dish of the test's own, committed: signed off unless `live` is false."""
    from dishes import service

    by = by or await make_person(db, "Sam Signer")
    name = fields.pop("name", "Tomato tart")
    dish = await service.create(db, name, fields.pop("slug", slug()), by=by)
    dish = await service.change(db, dish.id, dish.version, {**READY, **fields}, by=by, signs=True)
    if live:
        await service.sign_off(db, dish.id, dish.version, by=by)
    await db.commit()
    return dish


__all__ = ["FILES", "READY", "make_image", "make_person", "make_role", "new_dish", "slug"]
