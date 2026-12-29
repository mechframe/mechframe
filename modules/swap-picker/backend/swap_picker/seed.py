"""swap-picker: its seed data (kernel.seed, hook 4, decision 0052), invented: a
live picker with two choices in the first place the site's code names, while
that code gives it a render to draw them with. A place that has a picker keeps
it, and with no place there's nothing to fill in."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import lifecycle
from kernel import seed as seeding
from swap_picker import options
from swap_picker.models import Choice, Picker

_NAMESPACE = uuid.UUID("b7c1d9e4-52a0-4f6b-8d13-6e0a94c7f215")
CHOICES = (
    (
        "Oat base",
        [
            {"heading": "What changes", "text": "Oats and seeds in place of wheat flour."},
            {"heading": "What it's like", "text": "Chewier, with a nutty edge."},
        ],
        "Contains oats and sesame. Made in a kitchen that also handles wheat and nuts.",
    ),
    (
        "Wheat base",
        [{"heading": "What it's like", "text": "Light, crisp at the edge and soft in the middle."}],
        "Contains wheat. Made in a kitchen that also handles sesame and nuts.",
    ),
)


async def seed(db: AsyncSession, ctx: seeding.Context) -> None:
    site = options.given()
    if not site.places or not site.renders:
        return
    place = site.places[0].key
    if await db.scalar(select(Picker.id).where(Picker.place == place)) is not None:
        return
    picker = Picker(
        id=uuid.uuid5(_NAMESPACE, place),
        place=place,
        version=1,
        title="Pick your base",
        lead="The filling stays the same. What's under it is up to you.",
        created_at=ctx.now,
        updated_at=ctx.now,
    )
    db.add(picker)
    await db.flush()
    for number, (name, notes, allergens) in enumerate(CHOICES):
        db.add(
            Choice(
                id=uuid.uuid5(picker.id, name),
                picker_id=picker.id,
                position=number,
                name=name,
                render=site.renders[number % len(site.renders)].key,
                color=site.colors[number % len(site.colors)].key if site.colors else None,
                notes=notes,
                allergens_heading="Allergens",
                allergens=allergens,
            )
        )
    picker.published_at = ctx.now  # publish keeps it: the seed's own fixed instant
    await lifecycle.publish(db, picker)
