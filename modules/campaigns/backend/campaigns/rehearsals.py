"""The newsletter's sign-up, tried with nothing kept (`kernel.rehearsal`, hook 18,
decision 0165): an address nobody has, signed up just as a visitor's is, so whoever
watches the site hears when one can't be. Its confirmation is never sent."""

from __future__ import annotations

import uuid

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from campaigns import service
from campaigns.schemas import NewSubscription
from kernel import bot, rehearsal


async def _sign_up(db: AsyncSession, request: Request) -> None:
    if not (await service.current(db)).signups_open:
        raise rehearsal.NotNow("Sign-ups are closed.")
    address = f"site-watch-{uuid.uuid4().hex}@example.com"
    await service.subscribe(
        db,
        request,
        NewSubscription(email=address, bot=bot.BotProof(website="", elapsed_ms=60_000)),
        user_id=None,
    )
    # A bot check that wants a token only a browser can get (bot-shield's) holds that
    # one before its confirmation is made. Asked again past the check, it is: one that
    # wasn't held is only found asked a moment ago.
    await service.request_news(db, address=address, name=None, source="form")


REHEARSALS = (rehearsal.Rehearsal("campaigns.sign_up", "The newsletter's sign-up", _sign_up),)
