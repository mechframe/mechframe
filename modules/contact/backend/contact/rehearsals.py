"""contact's form, tried with nothing kept (`kernel.rehearsal`, hook 18, decision 0165):
a message received just as a visitor's is, so whoever watches the site hears when
one can't be."""

from __future__ import annotations

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from contact import service
from contact.schemas import NewContactMessage
from kernel import bot, rehearsal


async def _message(db: AsyncSession, request: Request) -> None:
    topic = (await service.current(db)).topics[0]
    message = await service.receive(
        db,
        request,
        NewContactMessage(
            name="Site watch",
            email="site-watch@example.com",
            topic=topic.key,
            message="Trying the form. This message is never kept.",
            wants_news=True,
            bot=bot.BotProof(website="", elapsed_ms=60_000),
        ),
        user_id=None,
    )
    # A bot check that wants a token only a browser can get (bot-shield's) holds this
    # one. What a real one sets going is tried all the same.
    await service.count_it(db, message)


REHEARSALS = (rehearsal.Rehearsal("contact.message", "The contact form", _message),)
