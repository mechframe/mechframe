"""nutrition-facts: its seed data (kernel.seed, hook 4, decision 0052): a live
panel for the first thing on the site that may have one, its numbers invented
and saying so. With nothing to be for, it adds nothing; a thing that has a
panel keeps it."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import lifecycle, refs
from kernel import seed as seeding
from nutrition_facts import service
from nutrition_facts.models import Panel

_NAMESPACE = uuid.UUID("0f2b6a51-7d4e-4c0a-9c1e-5b8a3f6d2e94")
AMOUNTS = {
    "calories": 230,
    "total_fat": 8,
    "saturated_fat": 1,
    "trans_fat": 0,
    "cholesterol": 0,
    "sodium": 160,
    "total_carbohydrate": 37,
    "dietary_fiber": 4,
    "total_sugars": 12,
    "added_sugars": 10,
    "protein": 3,
    "vitamin_d": 2,
    "calcium": 260,
    "iron": 8,
    "potassium": 240,
    "omega_3": 120,
}


async def _first(db: AsyncSession) -> tuple[str, refs.Ref] | None:
    for kind in await service.kinds(db):
        for ref in (await refs.pick(db, kind, None, cursor=None))["items"]:
            if ref.live:
                return kind, ref
    return None


async def seed(db: AsyncSession, ctx: seeding.Context) -> None:
    found = await _first(db)
    if found is None:
        return
    kind, ref = found
    taken = await db.scalar(
        select(Panel.id).where(Panel.about_type == kind, Panel.about_id == ref.id)
    )
    if taken is not None:
        return
    panel = Panel(
        id=uuid.uuid5(_NAMESPACE, f"{kind}:{ref.id}"),
        version=1,
        about_type=kind,
        about_id=ref.id,
        about_seen=ref.changed,
        serving="1 slice (55 g)",
        sources=[{"kind": "database", "name": "Invented for the seed", "url": None, "date": None}],
        amounts={key: {"amount": each, "estimated": True} for key, each in AMOUNTS.items()},
        created_at=ctx.now,
        updated_at=ctx.now,
    )
    db.add(panel)
    await db.flush()
    panel.published_at = ctx.now  # publish keeps it: the seed's own fixed instant
    await lifecycle.publish(db, panel)
