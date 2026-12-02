"""featured: where it places other modules' things (kernel.refs, decision 0081,
hook 11's `USES`; `dev plans/contracts/video-and-players.md` §2 B and G).

featured points at items and gives no `REFS` of its own. Its one pointer
answers every placement of an item, whatever its dates (live, to come or
over), so the module that owns it can show "Used in" and hold a delete: one
`Use` per player that holds it, in the players' order, "Videos player",
linked to its tab on Players. An item whose module is off is still placed.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from featured.models import Placement, Slot
from kernel import refs


class Placements(refs.Pointer):
    async def uses(
        self, db: AsyncSession, type: str, ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, list[refs.Use]]:
        if not ids:
            return {}
        placed = await db.execute(
            select(Placement.ref_id, Slot.key, Slot.label)
            .join(Slot, Slot.key == Placement.slot_key)
            .where(Placement.ref_type == type, Placement.ref_id.in_(ids))
            .order_by(Slot.position, Slot.created_at, Slot.key)
        )
        found: dict[uuid.UUID, list[refs.Use]] = {}
        for ident, key, label in placed.all():
            use = refs.Use(f"{label} player", f"/admin/featured?slot={key}")
            # An id asked for: never None.
            uses = found.setdefault(cast(uuid.UUID, ident), [])
            if use not in uses:
                uses.append(use)
        return found


USES: tuple[refs.Pointer, ...] = (Placements(),)
