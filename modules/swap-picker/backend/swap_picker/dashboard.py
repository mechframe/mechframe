"""Dashboard cards (hook 8, decision 0052): "Needs you" says when something a
live picker's choice is, such as a dish, has changed since the picker was last
approved, to whoever may approve it."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from swap_picker import service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    changed = await service.to_look_at(db)
    if not changed:
        return []
    return [
        attention.Item(
            key="swap-picker.changed",
            tone="warning",
            what=(
                "1 picker needs another look"
                if changed == 1
                else f"{changed} pickers need another look"
            ),
            why=(
                "Something in it has changed since someone last approved it, "
                "so read its allergen lines again."
                if changed == 1
                else "Something in them has changed since someone last approved them, "
                "so read their allergen lines again."
            ),
            label="Look at it" if changed == 1 else "Look at them",
            to=service.ADMIN,
            permission=service.PUBLISH,
        )
    ]


ATTENTION = _attention
SETUP: tuple[Any, ...] = ()
