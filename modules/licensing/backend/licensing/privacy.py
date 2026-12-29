"""Export and erase (hook 7, decision 0052). Export lists a person's licenses,
checkouts and requests. Erase deletes their requests, and takes their names,
address, agreement and its PDF off what they bought: the beat, the license, its
price, its date and the agreement's hash stay, so the site's accounts add up,
an exclusive stays sold, and the copy the buyer kept can still be checked."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import privacy
from licensing import sales


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    return await sales.export(db, subject.user_id, subject.email)


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await sales.forget(db, subject.user_id, subject.email)
