"""What other modules may call (SPEC 7), when they list `roster` in
`requires`, and what a site's own code may: shown members as the Collective
page shows them. Only shown members are ever answered, each as
`GET /api/roster/profiles` answers them, never with their account."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from roster import service
from roster.schemas import MemberCard

__all__ = ["MemberCard", "profile_cards"]


async def profile_cards(db: AsyncSession, ids: Sequence[uuid.UUID]) -> list[MemberCard]:
    """The shown members of `ids`, in the order given; any other is left out."""
    profiles = await service.shown_in_order(db, ids)
    return [MemberCard.model_validate(card) for card in await service.cards(db, profiles)]
