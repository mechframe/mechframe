"""Hears of each error a visitor's browser hit (`kernel.page_errors`, hook 20)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from error_desk import service
from kernel import page_errors


async def _hear(db: AsyncSession, error: page_errors.PageError) -> None:
    await service.add(db, error)


HEAR = _hear
