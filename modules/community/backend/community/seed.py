"""community: its seed data (kernel.seed, hook 4, decision 0052): the board's
five channels. `#announcements` everyone reads, only artists post in, and it
posts a card when a release or a blog post goes live; `#rap-battles` has slow
mode on. Each has a fixed id, so a second run finds them and changes nothing;
a slug another channel already has is left to it."""

from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from community.models import Channel
from kernel import seed as seeding

_NAMESPACE = uuid.UUID("5b9e0c2a-7d41-4f3e-8a26-c1d7e94b0f63")
#: Slug, topic, who posts (and the roles), slow mode and what it announces.
CHANNELS: tuple[tuple[str, str, str, tuple[str, ...], int, tuple[str, ...]], ...] = (
    (
        "announcements",
        "New releases and posts from the collective.",
        "roles",
        ("artist",),
        0,
        ("discography.release", "blog.post"),
    ),
    ("general", "Talk about anything.", "members", (), 0, ()),
    ("new-music", "Share what you're listening to.", "members", (), 0, ()),
    ("rap-battles", "Bars, rounds and who took it.", "members", (), 30, ()),
    ("art", "Covers, sketches and what you're making.", "members", (), 0, ()),
)


async def seed(db: AsyncSession, ctx: seeding.Context) -> None:
    last = await db.scalar(select(func.max(Channel.position)))
    position = (last + 1) if last is not None else 0
    for slug, topic, post, roles, slow, announces in CHANNELS:
        ident = uuid.uuid5(_NAMESPACE, slug)
        there = await db.scalar(
            select(Channel.id).where(or_(Channel.id == ident, Channel.slug == slug))
        )
        if there is not None:
            continue
        db.add(
            Channel(
                id=ident,
                slug=slug,
                topic=topic,
                position=position,
                read="everyone",
                post=post,
                read_roles=[],
                post_roles=list(roles),
                slow_seconds=slow,
                announces=list(announces),
                created_at=ctx.now,
            )
        )
        position += 1
    await db.flush()
