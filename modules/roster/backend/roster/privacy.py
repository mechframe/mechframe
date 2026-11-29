"""Export and erase (hook 7, decision 0052): what roster keeps about a person
is the profile linked to their account. Export gives it; erase keeps the page
as the collective's and removes the link (decision 0076): staff delete the
page if they're asked."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import privacy
from roster import service
from roster.models import Profile, Work


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    rows = list(await db.scalars(select(Profile).where(Profile.user_id == subject.user_id)))
    held = await service.disciplines_of(db, [row.id for row in rows])
    work: dict[object, list[dict[str, str]]] = {row.id: [] for row in rows}
    if rows:
        for each in await db.scalars(
            select(Work)
            .where(Work.profile_id.in_([row.id for row in rows]))
            .order_by(Work.position)
        ):
            work[each.profile_id].append({"type": each.ref_type, "id": str(each.ref_id)})
    # The whole profile: its photo, disciplines, work and places too (cubic on #177).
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
                "disciplines": [each["label"] for each in held.get(row.id, [])],
                "photo_id": str(row.photo_id) if row.photo_id else None,
                "work": work[row.id],
                "shown": row.shown,
                "on_ring": row.on_ring,
                "position": row.position,
                "added_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    """The link to the account removed; the page stays."""
    await db.execute(update(Profile).where(Profile.user_id == subject.user_id).values(user_id=None))
