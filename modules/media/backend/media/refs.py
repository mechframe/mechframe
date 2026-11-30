"""Media's videos as hook 11's item references (decision 0072; `dev plans/
contracts/video-and-players.md` §2 D): a module that points, such as
featured's Videos player, picks and shows them as `media.video` ("Videos")
without importing media. A video is always live: the site shows it wherever
it's placed. Its picture is its poster's smallest copy."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, refs
from media import videos
from media.models import MediaVideo


def _ref(video: MediaVideo, image: str | None) -> refs.Ref:
    return refs.Ref(
        id=video.id,
        title=video.title,
        line=videos.line(video),
        image=image,
        path=None,
        live=True,
    )


async def _refs(db: AsyncSession, rows: Sequence[MediaVideo]) -> list[refs.Ref]:
    pictured = await videos.posters(db, rows)
    found = []
    for video in rows:
        picked = pictured.get(video.poster_image_id) if video.poster_image_id else None
        try:
            image = videos.smallest(video, picked)
        except Problem:  # the public bucket off: the ref is still there, with no picture
            image = None
        found.append(_ref(video, image))
    return found


class Videos(refs.Source):
    type = videos.TYPE
    label = "Videos"

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        rows = await videos.find(db, list(ids))
        return {ref.id: ref for ref in await _refs(db, rows)}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        query = select(MediaVideo)
        if cursor:
            query = query.where(videos._after(cursor))
        if q and q.strip():
            like = f"%{q.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')}%"
            query = query.where(MediaVideo.title.ilike(like) | MediaVideo.filename.ilike(like))
        rows = list(
            await db.scalars(
                query.order_by(MediaVideo.created_at.desc(), MediaVideo.id.desc()).limit(limit + 1)
            )
        )
        more = len(rows) > limit
        rows = rows[:limit]
        return {
            "items": await _refs(db, rows),
            "next_cursor": videos._cursor_of(rows[-1]) if more and rows else None,
        }


REFS = (Videos(),)
