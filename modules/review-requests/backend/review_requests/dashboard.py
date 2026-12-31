"""Dashboard cards (hook 8, decision 0052):

- the setup step `review-requests.switch_on`, for the owner, until it's on;
- `review-requests.stuck`, while it's on and something it needs is missing;
- `review-requests.held`, while customers wait for staff to ask them.

None of them names a person.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention, setup
from review_requests import service


async def _on(db: AsyncSession) -> bool:
    return (await service.current(db)).on


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    return await service.items(db)


SETUP: tuple[Any, ...] = (
    setup.Step(
        key="review-requests.switch_on",
        title="Ask customers for reviews",
        why=(
            "A few days after a job, each customer you add gets one email with a link to your "
            "reviews. Nothing goes out until you switch it on."
        ),
        link=service.PAGE,
        permission=service.SWITCH,
        done=_on,
    ),
)
ATTENTION = _attention
