"""The sign-up's rehearsal (`campaigns.rehearsals`) goes as far as the confirmation,
past a bot check that wants a token only a browser can get."""

from __future__ import annotations

from typing import Any, cast

import pytest
from campaigns import rehearsals
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import bot

pytestmark = pytest.mark.db


@pytest.mark.parametrize("found", [bot.Pass(), bot.Held("no_token")])
async def test_a_confirmation_is_made_either_way(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch, found: bot.Pass | bot.Held
) -> None:
    async def verify(*_: Any, **__: Any) -> bot.Pass | bot.Held:
        return found

    monkeypatch.setattr(bot, "verify", verify)
    waiting = text("SELECT count(*) FROM kernel_job WHERE name = 'kernel.send_mail'")
    before = await db.scalar(waiting)
    await rehearsals._sign_up(db, cast(Any, None))
    assert await db.scalar(waiting) == (before or 0) + 1
    await db.rollback()
