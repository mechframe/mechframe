"""episodes: its seed data (kernel.seed, hook 4, decision 0052): two live
episodes and a draft, each with a fixed id, so a second run finds them and
changes nothing; a slug another episode has is left to it. The videos are the
Blender Foundation's open films, free for anyone to show."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from episodes.models import Episode
from kernel import lifecycle
from kernel import seed as seeding

_NAMESPACE = uuid.UUID("6d1f4a7e-20c3-4b58-8a96-c1e5f0b7d342")
#: Slug, title, video, days before the seed's clock, whether it's live, and the summary.
EPISODES = (
    (
        "a-big-rabbit",
        "A big rabbit has a bad morning",
        "aqz-KE-bpKQ",
        7,
        True,
        "Big Buck Bunny, start to finish.\n\nTen minutes, and it's fine for the whole family.",
    ),
    (
        "the-dragon-in-the-snow",
        "The dragon in the snow",
        "eRsGyueVLvQ",
        21,
        True,
        "Sintel goes looking for a friend.",
    ),
    ("next-week", "Next week's episode", "R6MlUcmOul8", 0, False, ""),
)


async def seed(db: AsyncSession, ctx: seeding.Context) -> None:
    for slug, title, video, days, live, summary in EPISODES:
        episode_id = uuid.uuid5(_NAMESPACE, slug)
        taken = await db.scalar(
            select(Episode.id).where(or_(Episode.id == episode_id, Episode.slug == slug))
        )
        if taken is not None:
            continue
        episode = Episode(
            id=episode_id,
            version=1,
            title=title,
            slug=slug,
            video_id=video,
            date=(ctx.now - timedelta(days=days)).date(),
            summary=summary,
            created_at=ctx.now,
            updated_at=ctx.now,
        )
        db.add(episode)
        await db.flush()
        if live:
            episode.published_at = ctx.now  # publish keeps it: the seed's own fixed instant
            await lifecycle.publish(db, episode)
