"""Export and erase (hook 7, decision 0052): what roster keeps about a person
is the profile linked to their account. Export gives it; erase keeps the page
as the collective's and removes the link (decision 0076): staff delete the
page if they're asked."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import privacy
from roster import service
from roster.models import Profile


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    rows = await db.scalars(select(Profile).where(Profile.user_id == subject.user_id))
    return {
        "profiles": [
            {
                "id": str(row.id),
                "name": row.name,
                "address": service.path(row),
                "line": row.line,
                "bio": row.bio,
                "badge": row.badge,
                "links": list(row.links or []),
                "shown": row.shown,
                "added_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    """The link to the account removed; the page stays."""
    await db.execute(update(Profile).where(Profile.user_id == subject.user_id).values(user_id=None))
