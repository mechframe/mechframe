"""Export and erase (hook 7, decision 0052): the emails the site sent an address,
or chose not to. A row names a person by address alone, so an account's are
found by the address it had confirmed. Erasing keeps only the day's count, and
wipes the words held for one that failed, so nobody can send it to them later.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import made_up, privacy
from mail_log import service

#: What a test copy makes of each table (hook 21): the days' counts stay, and no email.
MADE_UP: made_up.MadeUp = {
    "mail_log_mail": made_up.EMPTIED,
    "mail_log_day": made_up.kept("kind", "state"),
}


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    return {"emails": await service.sent_to(db, subject.email)}


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await service.forget(db, subject.email)
