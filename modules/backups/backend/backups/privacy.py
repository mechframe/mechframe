"""Erase (hook 7, decision 0052). backups keeps nothing about a person but the
fact that an account was erased: its id, never its address, here and in the
second store, so that a copy made before the erasure erases it again when it's
restored (`dev plans/contracts/backups.md` §3). The note goes once no copy is
older than the erasure. Until then the person is still in the copies made
before it, sealed, for as long as those are kept."""

from __future__ import annotations

import os

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backups import service, store
from backups.models import Copy, Erased
from kernel import clock, jobs, made_up, privacy

#: What a test copy makes of each table (hook 21): the live site's copies aren't its own.
MADE_UP: made_up.MadeUp = {
    "backups_copy": made_up.EMPTIED,
    "backups_file": made_up.EMPTIED,
    "backups_erased": made_up.EMPTIED,
    "backups_health": made_up.EMPTIED,
}


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    begun = not store.missing(os.environ)
    if not begun and await db.scalar(select(Copy.id).limit(1)) is None:
        return  # there has never been a copy, so there's none to erase them from
    await db.execute(
        insert(Erased)
        .values(user_id=subject.user_id, erased_at=clock.now())
        .on_conflict_do_nothing(index_elements=[Erased.user_id])
    )
    if begun:
        await jobs.enqueue(db, service.ERASED_JOB)
