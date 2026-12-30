"""The site's mail, watched (the kernel's hook 14, decision 0128): one row for
each email, from when it's asked for until the provider's last word on it."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import email
from mail_log import service


class _Log(email.Watch):
    async def queued(self, db: AsyncSession, message: email.Message) -> None:
        await service.asked(db, message)

    async def ended(self, db: AsyncSession, message: email.Message, ended: email.Ended) -> None:
        await service.ended(db, message, ended)

    async def skipped(self, db: AsyncSession, kind: str, to: str, reason: str) -> None:
        await service.skipped(db, kind, to, reason)

    async def outcome(self, db: AsyncSession, message_id: str, state: email.Outcome) -> None:
        await service.outcome(db, message_id, state)


WATCH = _Log()
