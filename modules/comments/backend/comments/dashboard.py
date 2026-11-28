"""Dashboard cards (hook 8, decision 0052): `comments.waiting`, "3 comments
are waiting for approval", while any comment waits, for those who approve
them, as the AdminDashboard board draws it."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from comments import service
from kernel import attention, clock

APPROVE = "comments.comment.approve"


def waited(days: int) -> str:
    """ "The oldest has waited 2 days."."""
    if days < 1:
        return "The oldest came in today."
    return f"The oldest has waited {days} day{'' if days == 1 else 's'}."


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    n, oldest = await service.waiting(db)
    if n == 0 or oldest is None:
        return []
    days = (clock.now() - oldest).days
    what = (
        "1 comment is waiting for approval" if n == 1 else f"{n} comments are waiting for approval"
    )
    return [
        attention.Item(
            key="comments.waiting",
            tone="warning",
            what=what,
            why=f"Guest comments stay hidden until someone approves them. {waited(days)}",
            label="Review comments",
            to="/admin/comments",
            permission=APPROVE,
        )
    ]


ATTENTION = _attention
SETUP: tuple[Any, ...] = ()
