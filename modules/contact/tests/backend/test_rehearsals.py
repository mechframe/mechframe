"""The form's rehearsal (`contact.rehearsals`) goes as far as telling the Inbox's
readers, past a bot check that wants a token only a browser can get."""

from __future__ import annotations

from typing import Any, cast

import pytest
from contact import rehearsals, service
from contact.models import Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import bot

pytestmark = pytest.mark.db


@pytest.mark.parametrize("found", [bot.Pass(), bot.Held("no_token")])
async def test_its_readers_are_told_either_way(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch, found: bot.Pass | bot.Held
) -> None:
    async def verify(*_: Any, **__: Any) -> bot.Pass | bot.Held:
        return found

    told: list[str] = []

    async def told_of(db: AsyncSession, permission: str, *_: Any, **__: Any) -> None:
        told.append(permission)

    async def emitted(*_: Any, **__: Any) -> None:
        told.append("news")

    monkeypatch.setattr(bot, "verify", verify)
    monkeypatch.setattr(service.notifications, "notify_holders", told_of)
    monkeypatch.setattr(service.events, "emit", emitted)
    await rehearsals._message(db, cast(Any, None))
    made = (await db.scalars(select(Message).where(Message.name == "Site watch"))).all()
    await db.rollback()
    assert len(made) == 1
    assert told == [service.PERMISSION, "news"]
