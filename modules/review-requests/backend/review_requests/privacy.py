"""Export and erase (hook 7, decision 0052). A request names a person by address
alone, so an account's are found by the address it had confirmed. Erasing
keeps that address on the don't-ask list, the one thing the list must remember."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import privacy
from review_requests import service


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    rows = await service.theirs(db, subject.email)
    return {
        "review_requests": [
            {
                "name": row.name,
                "email": row.email,
                "about": row.about,
                "done_on": row.done_on.isoformat(),
                "state": row.state,
                "added_at": row.created_at.isoformat(),
                "asked_at": None if row.asked_at is None else row.asked_at.isoformat(),
                "reminded_at": None if row.reminded_at is None else row.reminded_at.isoformat(),
            }
            for row in rows
        ],
        "review_requests_dont_ask": (
            [{"email": subject.email}] if await service.is_stopped(db, subject.email) else []
        ),
    }


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await service.forget(db, subject.email)
