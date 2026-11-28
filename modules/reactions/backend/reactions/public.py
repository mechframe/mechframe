"""What other modules may import from reactions (SPEC.md section 7), for those
that list it in `requires.modules`: comments 0.1.0 sorts a thread's Top by its
comments' hearts (`dev plans/contracts/comments.md` §8, 1).

`counts` answers how many people pressed one reaction on each of a type's
things, 0 left out. It reads only reactions' own rows: whether a thing is live
is the caller's to know.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from reactions.models import Reaction


async def counts(
    db: AsyncSession, type: str, ids: Sequence[uuid.UUID], key: str
) -> dict[uuid.UUID, int]:
    """Each of `ids` that has the reaction `key`, and how many people pressed it."""
    if not ids:
        return {}
    rows = await db.execute(
        select(Reaction.target_id, func.count())
        .where(Reaction.target_type == type, Reaction.target_id.in_(ids), Reaction.key == key)
        .group_by(Reaction.target_id)
    )
    return {target: int(n) for target, n in rows}
