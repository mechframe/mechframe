"""What downloads can show of a sale when its buyer's bank asks (hook 16,
decision 0153): the files it opened, and how many times each was downloaded and
when last. A download's own time and address aren't kept, so none is claimed."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from downloads import service
from kernel import proof


async def _proof(db: AsyncSession, purpose: str) -> proof.Proof | None:
    found = await service.of_source(db, purpose)
    if not found:
        return None
    return proof.Proof(
        delivered=tuple(
            proof.Fact(f"{title} was ready to download", grant.created_at) for grant, title in found
        ),
        used=tuple(
            proof.Fact(
                (
                    f"{title} was downloaded"
                    if grant.uses == 1
                    else f"{title} was downloaded {grant.uses} times, the last"
                ),
                grant.used_at,
            )
            for grant, title in found
            if grant.uses
        ),
    )


PROOF = _proof
