"""Export and erase (hook 7, decision 0052). download-codes keeps one thing about a person:
which codes their account opened, and when. An erasure takes the account off them; the
files are downloads' to export and erase."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from download_codes import service
from kernel import privacy


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    found = await service.theirs(db, subject.user_id)
    return {"codes_opened": [{"for": name, "opened_at": at.isoformat()} for name, at in found]}


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await service.forget(db, subject.user_id)
