"""roster: what site search finds of it (kernel.search, hook 3, decision
0052): each shown member, by their name, what they do, their disciplines and
their bio. A profile has no lifecycle, so roster indexes it itself: a save of
a shown profile indexes it again, hiding or deleting one takes it out
(`service.change`, `service.remove`)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import search
from roster import service
from roster.models import Profile

#: The profiles a reindex reads at a time.
PAGE = 200


class Members(search.Source):
    content_type = service.CONTENT_TYPE

    async def document(self, db: AsyncSession, content_id: uuid.UUID) -> search.Document | None:
        profile = await db.scalar(
            select(Profile).where(Profile.id == content_id, Profile.shown.is_(True))
        )
        return None if profile is None else await service.document(db, profile)

    async def documents(self, db: AsyncSession) -> AsyncIterator[search.Document]:
        """Every shown profile, a page at a time by id."""
        after: uuid.UUID | None = None
        while True:
            statement = (
                select(Profile).where(Profile.shown.is_(True)).order_by(Profile.id).limit(PAGE)
            )
            if after is not None:
                statement = statement.where(Profile.id > after)
            found = list(await db.scalars(statement))
            for document in await service.documents(db, found):
                yield document
            if len(found) < PAGE:
                return
            after = found[-1].id


SEARCH: tuple[search.Source, ...] = (Members(),)
