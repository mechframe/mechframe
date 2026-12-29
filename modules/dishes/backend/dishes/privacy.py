"""Export and erase (hook 7, decision 0052): what dishes keeps about a person
is the sign-offs they gave. Export lists them; erase takes the name off and
keeps the dish and its date, which are the site's."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from dishes import service
from dishes.models import Dish
from kernel import privacy


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    rows = await db.scalars(
        select(Dish).where(Dish.signed_off_by == subject.user_id).order_by(Dish.signed_off_at)
    )
    return {
        "sign_offs": [
            {
                "dish_id": str(row.id),
                "name": row.name,
                "address": service.path(row),
                "signed_off_at": row.signed_off_at.isoformat() if row.signed_off_at else None,
            }
            for row in rows
        ]
    }


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await db.execute(
        update(Dish).where(Dish.signed_off_by == subject.user_id).values(signed_off_by=None)
    )
