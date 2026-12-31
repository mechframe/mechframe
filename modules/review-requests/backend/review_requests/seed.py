"""review-requests: its seed data (kernel.seed, hook 4, decision 0052): a few
customers to ask and asked, and one on the don't-ask list, at addresses no mail
can reach (example.com). Sending stays off, as on every new site. Each row has
a fixed id, so a second run changes nothing."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import seed as seeding
from review_requests.models import ReviewRequest, Stopped

_NAMESPACE = uuid.UUID("0c0f7be2-7d0f-4a53-9d0e-5a1c0e1b7a52")

#: Name, what was done, days since the work, state, days since they were asked.
CUSTOMERS = (
    ("Dana Whitfield", "Kitchen repaint", 1, "waiting", None),
    ("Marcus Bell", "Front door and trim", 2, "waiting", None),
    ("Priya Natarajan", "Fence stain", 9, "asked", 6),
    ("Tom Okafor", "Nursery, two coats", 21, "reviewed", 18),
)


async def seed(db: AsyncSession, ctx: seeding.Context) -> None:
    for name, about, worked, state, asked in CUSTOMERS:
        address = f"{name.split()[0].lower()}@example.com"
        done_on = (ctx.now - timedelta(days=worked)).date()
        await db.execute(
            insert(ReviewRequest)
            .values(
                id=uuid.uuid5(_NAMESPACE, name),
                name=name,
                email=address,
                email_normal=address,
                about=about,
                done_on=done_on,
                due_on=done_on + timedelta(days=3),
                state=state,
                asked_at=None if asked is None else ctx.now - timedelta(days=asked),
                created_at=ctx.now,
                updated_at=ctx.now,
            )
            .on_conflict_do_nothing()
        )
    await db.execute(
        insert(Stopped)
        .values(
            id=uuid.uuid5(_NAMESPACE, "stopped"),
            email_normal="no-thanks@example.com",
            why="asked",
            since=ctx.now - timedelta(days=30),
        )
        .on_conflict_do_nothing()
    )
