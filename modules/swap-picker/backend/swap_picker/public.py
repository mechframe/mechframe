"""What other modules may call (SPEC 7), when they list `swap-picker` in
`requires`, and what a site's own code may: the live picker of a place, as
`GET /api/swap-picker/pickers/{place}` answers it; the same in words, for the
server copy of the page that draws it; and `Options`, `Place`, `Color` and
`Render`, for its `app/site/options.py` (hook 12)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy
from swap_picker import service
from swap_picker.options import Color, Options, Place, Render
from swap_picker.schemas import LivePicker

__all__ = ["Color", "LivePicker", "Options", "Place", "Render", "picker", "words"]


async def picker(db: AsyncSession, place: str) -> LivePicker | None:
    """The place's picker, or None while it isn't on the site."""
    found = await service.live(db, place)
    return LivePicker.model_validate(found) if found is not None else None


async def words(db: AsyncSession, place: str) -> list[server_copy.Html]:
    """The place's picker for the server copy of the page that draws it: every
    choice with its notes and its own allergen line, so a reader without
    scripts sees them all, not only the first. Nothing while it isn't on the
    site."""
    shown = await picker(db, place)
    if shown is None:
        return []
    said: list[server_copy.Html | str] = [server_copy.h2(shown.title)]
    if shown.lead:
        said.append(server_copy.p(shown.lead))
    for choice in shown.choices:
        said.append(server_copy.h3(choice.name))
        said += [
            server_copy.p(f"{each.heading}: {each.text}" if each.heading else each.text)
            for each in (*choice.notes, choice.allergens)
        ]
    return [server_copy.section(*said)]
