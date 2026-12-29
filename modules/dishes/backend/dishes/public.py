"""What other modules may call (SPEC 7), when they list `dishes` in
`requires`, and what a site's own code may: the published dishes, for its
home page and its server copy, each as `GET /api/dishes/dishes` answers it.
A draft is never answered, nor who signed a dish off.

`Options`, `Render`, `Color` and `Place` are what the site gives dishes in
its `app/site/options.py` (hook 12). A module that only points at a dish or a
version stores `{type, id}` and asks `kernel.refs`, and needs none of this.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from dishes import server_copy, service
from dishes.options import Color, Options, Place, Render
from dishes.schemas import DishCard, DishPart, DishPicture, DishVersion, LiveDish
from kernel import server_copy as kernel_copy

__all__ = [
    "Color",
    "DishCard",
    "DishPart",
    "DishPicture",
    "DishVersion",
    "LiveDish",
    "Options",
    "Place",
    "Render",
    "dish",
    "dish_cards",
    "entries",
    "list_page",
    "page",
]


async def dish_cards(db: AsyncSession, *, home: bool = False) -> list[DishCard]:
    """The published dishes in the site's order; with `home`, the ones with a
    place on the home page."""
    dishes = await service.published(db, home=home)
    return [DishCard.model_validate(card) for card in await service.cards(db, dishes)]


async def dish(db: AsyncSession, slug: str) -> LiveDish | None:
    """The published dish at /dishes/<slug>, else None."""
    found = await service.live(db, slug)
    return None if found is None else LiveDish.model_validate(await service.shown(db, found))


async def page(db: AsyncSession, slug: str) -> kernel_copy.Page | None:
    """The published dish's whole server copy, else None: its head, picture
    and JSON-LD, whose words a site may swap for its own
    (`dataclasses.replace(page, words=...)`)."""
    return await server_copy.page(db, slug)


async def list_page(db: AsyncSession) -> kernel_copy.Page:
    """The server copy of the list of dishes, to start from in the same way."""
    return await server_copy.list_page(db)


async def entries(db: AsyncSession) -> list[kernel_copy.Entry]:
    """The sitemap's entries for the list and each published dish. A site
    whose own pages answer those addresses gives these from its own
    `sitemap`, since the kernel then leaves out the module's."""
    return await server_copy.entries(db)
