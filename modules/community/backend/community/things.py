"""The things announcements name: another module's rows, by content type and id,
found through the kernel's item references (hook 11)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import refs


async def things(
    db: AsyncSession, wanted: Iterable[tuple[str, uuid.UUID]]
) -> dict[tuple[str, uuid.UUID], refs.Ref]:
    """The things among `wanted` that are there, by type and id, a type at a time."""
    by_type: dict[str, list[uuid.UUID]] = {}
    for kind, ident in dict.fromkeys(wanted):
        by_type.setdefault(kind, []).append(ident)
    found: dict[tuple[str, uuid.UUID], refs.Ref] = {}
    for kind, ids in by_type.items():
        for start in range(0, len(ids), refs.MAX_IDS):
            try:
                there = await refs.find(db, kind, ids[start : start + refs.MAX_IDS])
            except refs.UnknownType:  # its module is off: none of them shows
                break
            found.update({(kind, each): ref for each, ref in there.items()})
    return found
