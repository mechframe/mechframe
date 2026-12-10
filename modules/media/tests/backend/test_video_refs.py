"""Hook 11's `media.video` (`refs.py`; CodeRabbit on #188): `pick` newest edit
first, as the hook asks, and `find` answering while the public bucket is off,
a picked poster too."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from media import refs as media_refs
from media import service, videos
from media.models import MediaVideo
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, refs

from ..conftest import Bucket, make_person, unique_image

pytestmark = pytest.mark.db


def _video(by: uuid.UUID, title: str, at: datetime, **given: object) -> MediaVideo:
    video_id = uuid.uuid4()
    fields: dict[str, object] = {
        "id": video_id,
        "version": 1,
        "key": f"media/videos/{video_id}/{uuid.uuid4().hex}.mp4",
        "content_type": "video/mp4",
        "byte_count": 1000,
        "duration_ms": 192_000,
        "width": 1280,
        "height": 720,
        "filename": f"{title}.mp4",
        "title": title,
        "frame_version": 1,
        "uploaded_by": by,
        "created_at": at,
        "updated_at": at,
        **given,
    }
    return MediaVideo(**fields)


async def test_pick_puts_the_newest_edit_first(db: AsyncSession, bucket: Bucket) -> None:
    person = await make_person(db)
    token = uuid.uuid4().hex
    then = datetime.now(UTC) - timedelta(days=2)
    older = _video(person, f"Older {token}", then)
    newer = _video(person, f"Newer {token}", then + timedelta(days=1))
    db.add_all([older, newer])
    await db.commit()
    older.updated_at = then + timedelta(days=1, hours=1)  # edited after the newer upload
    await db.commit()

    source = media_refs.Videos()
    first = await source.pick(db, token, cursor=None, limit=1)
    rest = await source.pick(db, token, cursor=first["next_cursor"], limit=1)

    assert [ref.title for ref in first["items"]] == [f"Older {token}"]
    assert first["next_cursor"] is not None
    assert [ref.title for ref in rest["items"]] == [f"Newer {token}"]
    assert rest["next_cursor"] is None


async def test_find_answers_with_the_bucket_off_a_picked_poster_too(
    db: AsyncSession, bucket: Bucket
) -> None:
    person = await make_person(db)
    image, _ = await service.upload(db, unique_image(), filename="poster.png", by=person)
    video = _video(person, "Live", datetime.now(UTC), poster_image_id=image.id)
    db.add(video)
    await db.commit()
    bucket.on = False

    found = await media_refs.Videos().find(db, [video.id])

    assert found[video.id].title == "Live"
    assert found[video.id].image is None
    assert found[video.id].line == "Uploaded, 3:12, no captions yet"


async def test_a_delete_holds_off_a_player_saving_the_video_until_it_ends(
    db: AsyncSession, database: Database
) -> None:
    # Decision 0092: featured's save waits for it, then finds the video gone.
    person = await make_person(db)
    video = _video(person, "Doomed", datetime.now(UTC))
    db.add(video)
    await db.commit()
    video_id = video.id  # the rollback below expires the row

    async def pinnable() -> bool:
        async with database.sessions() as other:
            got = await other.scalar(
                text("SELECT pg_try_advisory_xact_lock_shared(:kind, :key)"),
                {"kind": refs.LOCK_CLASS, "key": refs.lock_key(videos.TYPE, video_id)},
            )
            await other.rollback()
        return bool(got)

    await videos.delete(db, video_id, by=person)
    assert not await pinnable()
    await db.rollback()
    assert await pinnable()
