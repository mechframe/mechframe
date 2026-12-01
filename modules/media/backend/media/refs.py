"""Media's videos as hook 11's item references (decision 0072; `dev plans/
contracts/video-and-players.md` §2 D): a module that points, such as
featured's Videos player, picks and shows them as `media.video` ("Videos")
without importing media. A video is always live: the site shows it wherever
it's placed. Its picture is its poster's smallest copy, or none while the
public bucket is off, so a lookup never fails for want of a picture."""

from __future__ import annotations

import re
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, refs
from media import public, videos
from media.models import MediaVideo

_CURSOR = re.compile(r"(\d{1,20})\.([0-9a-f]{32})")
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MICRO = timedelta(microseconds=1)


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
    # The pictures picked as posters need the public bucket too: with it off, no
    # picture, but the refs still (CodeRabbit on #188).
    try:
        pictured: dict[uuid.UUID, public.Picture] = await videos.posters(db, rows)
    except Problem:
        pictured = {}
    found = []
    for video in rows:
        picked = pictured.get(video.poster_image_id) if video.poster_image_id else None
        try:
            image = videos.smallest(video, picked)
        except Problem:  # the public bucket off: the ref is still there, with no picture
            image = None
        found.append(_ref(video, image))
    return found


def _cursor_of(video: MediaVideo) -> str:
    micros = (video.updated_at - _EPOCH) // _MICRO
    return f"{micros}.{video.id.hex}"


def _after(cursor: str) -> sa.ColumnElement[bool]:
    """The videos after `cursor` in the newest-edit order; 422 for one no page gave."""
    matched = _CURSOR.fullmatch(cursor)
    if matched is None:
        raise videos._bad_cursor()
    try:
        at = _EPOCH + timedelta(microseconds=int(matched[1]))
    except OverflowError:
        raise videos._bad_cursor() from None
    after = uuid.UUID(hex=matched[2])
    return or_(
        MediaVideo.updated_at < at, sa.and_(MediaVideo.updated_at == at, MediaVideo.id < after)
    )


class Videos(refs.Source):
    type = videos.TYPE
    label = "Videos"

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        rows = await videos.find(db, list(ids))
        return {ref.id: ref for ref in await _refs(db, rows)}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        """Newest edit first, as hook 11 asks (CodeRabbit on #188)."""
        query = select(MediaVideo)
        if cursor:
            query = query.where(_after(cursor))
        if q and q.strip():
            like = f"%{q.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')}%"
            query = query.where(MediaVideo.title.ilike(like) | MediaVideo.filename.ilike(like))
        rows = list(
            await db.scalars(
                query.order_by(MediaVideo.updated_at.desc(), MediaVideo.id.desc()).limit(limit + 1)
            )
        )
        more = len(rows) > limit
        rows = rows[:limit]
        return {
            "items": await _refs(db, rows),
            "next_cursor": _cursor_of(rows[-1]) if more and rows else None,
        }


REFS = (Videos(),)
