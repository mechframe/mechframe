"""What other modules may call (SPEC 7), when they list `roster` in
`requires`, and what a site's own code may: shown members as the Collective
page shows them. Only shown members are ever answered, each as
`GET /api/roster/profiles` answers them, never with their account.

`members`, `member`, `disciplines` and `page` give a site's own Collective
page, member pages and ring, and their server copy, the public API's own
answers (0.1.2), as `discography.public`'s `releases` and `release` do.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from roster import service
from roster.models import Profile
from roster.schemas import CollectivePage, Member, MemberCard, MemberDiscipline, MemberMoved

__all__ = [
    "CollectivePage",
    "Member",
    "MemberCard",
    "MemberDiscipline",
    "MemberMoved",
    "disciplines",
    "member",
    "members",
    "page",
    "profile_cards",
]


async def profile_cards(db: AsyncSession, ids: Sequence[uuid.UUID]) -> list[MemberCard]:
    """The shown members of `ids`, in the order given; any other is left out."""
    profiles = await service.shown_in_order(db, ids)
    return [MemberCard.model_validate(card) for card in await service.cards(db, profiles)]


async def members(db: AsyncSession, discipline: str | None = None) -> list[MemberCard]:
    """The shown members in staff's order, of one discipline when it's named, as
    `GET /api/roster/profiles` answers. A discipline that isn't raises the
    route's `Problem`, `roster.discipline_not_found` (404)."""
    profiles = await service.shown_profiles(db, discipline=discipline)
    return [MemberCard.model_validate(card) for card in await service.cards(db, profiles)]


async def member(db: AsyncSession, slug: str) -> Member | MemberMoved | None:
    """The shown member at /collective/<slug>, as `GET /api/roster/profiles/{slug}`
    answers; where their page is now for a slug they left; else None."""
    found = await service.shown_at(db, slug)
    if found is None:
        return None
    if isinstance(found, Profile):
        names = (await service.settings_of(db)).tab_names
        return Member.model_validate(await service.member(db, found, names))
    return MemberMoved(moved_to=await service.moved_to(db, found))


async def disciplines(db: AsyncSession) -> list[MemberDiscipline]:
    """The disciplines with a shown member, in staff's order, as
    `GET /api/roster/disciplines` answers."""
    return [MemberDiscipline.model_validate(each) for each in await service.shown_disciplines(db)]


async def page(db: AsyncSession) -> CollectivePage:
    """The Collective page's title and lead, and the members' booking link, as
    `GET /api/roster/page` answers."""
    found = await service.settings_of(db)
    return CollectivePage(title=found.title, lead=found.lead, booking_link=found.booking_link)
