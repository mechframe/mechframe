"""Export and erase (hook 7, decision 0052). A request names a person by address
alone, so an account's are found by the address it had confirmed. Erasing
keeps that address on the don't-ask list, the one thing the list must remember."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import made_up, privacy
from review_requests import service

#: What a test copy makes of each column (hook 21).
MADE_UP: made_up.MadeUp = {
    "review_requests_request": {
        "name": made_up.name_by("email_normal"),
        "email": made_up.EMAIL,
        "email_normal": made_up.EMAIL,
        "about": made_up.WORDS,
        "message_id": made_up.NOTHING,
        "reminder_id": made_up.NOTHING,
        **made_up.kept("state", "problem", "source", "key"),
    },
    "review_requests_stopped": {"email_normal": made_up.EMAIL, **made_up.kept("why")},
}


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
