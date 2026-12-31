"""Where download-codes places another module's things (hook 11's `USES`, decision 0081): a
batch gives `downloads` files, so a file codes still give can't be deleted, and Downloads
says which codes give it."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from downloads import public as downloads
from sqlalchemy import String, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from download_codes.models import Batch
from download_codes.service import PAGE
from kernel import refs


class Batches(refs.Pointer):
    async def uses(
        self, db: AsyncSession, type: str, ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, list[refs.Use]]:
        if type != downloads.FILE or not ids:
            return {}
        given = func.jsonb_array_elements_text(Batch.files).table_valued("value").alias("given")
        rows = await db.execute(
            select(given.c.value.cast(String), Batch.name)
            .select_from(Batch)
            .join(given, given.c.value.in_([str(each) for each in ids]))
            .order_by(Batch.created_at, Batch.id)
        )
        found: dict[uuid.UUID, list[refs.Use]] = {}
        for ident, name in rows:
            use = refs.Use(f"Given by the codes for {name}", PAGE)
            listed = found.setdefault(uuid.UUID(ident), [])
            if use not in listed:
                listed.append(use)
        return found


USES: tuple[refs.Pointer, ...] = (Batches(),)
