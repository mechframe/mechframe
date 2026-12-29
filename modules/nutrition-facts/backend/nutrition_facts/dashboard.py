"""Dashboard cards (hook 8, decision 0052): "Needs you" says when a live
panel's dish or product has changed since someone last said its numbers are
right, to whoever may say so, and when one was deleted, to whoever may take
its panel away."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from nutrition_facts import service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    changed, gone = await service.to_look_at(db)
    items = []
    if changed:
        items.append(
            attention.Item(
                key="nutrition-facts.changed",
                tone="warning",
                what=(
                    "1 nutrition panel needs another look"
                    if changed == 1
                    else f"{changed} nutrition panels need another look"
                ),
                why=(
                    "What it's for has changed since someone last said the numbers are right."
                    if changed == 1
                    else "What they're for has changed since someone last said the numbers are right."
                ),
                label="Look at the numbers" if changed == 1 else "Look at them",
                to=service.ADMIN,
                permission=service.PUBLISH,
            )
        )
    if gone:
        items.append(
            attention.Item(
                key="nutrition-facts.gone",
                tone="info",
                what=(
                    "1 nutrition panel is for something that's been deleted"
                    if gone == 1
                    else f"{gone} nutrition panels are for things that have been deleted"
                ),
                why=(
                    "Nobody sees it. Take it down, then delete it."
                    if gone == 1
                    else "Nobody sees them. Take them down, then delete them."
                ),
                label="See the panels",
                to=service.ADMIN,
                permission=service.MANAGE,
            )
        )
    return items


ATTENTION = _attention
SETUP: tuple[Any, ...] = ()
