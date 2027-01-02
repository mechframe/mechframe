"""Export and erase (hook 7, decision 0052): what the library keeps about a
person is which images and videos they uploaded. Export lists them; erase
keeps them as the site's and forgets who uploaded them."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, made_up, privacy
from media import service, videos
from media.models import MediaImage, MediaVideo

#: What a test copy makes of each column (hook 21): the library is the site's.
MADE_UP: made_up.MadeUp = {
    "media_image": made_up.kept("content_type", "sha256", "filename", "alt"),
    "media_use": made_up.kept("owner", "label", "link"),
    "media_video": made_up.kept(
        "key", "content_type", "filename", "title", "captions_key", "youtube_url", "youtube_id"
    ),
}


def _address(row: MediaImage) -> str | None:
    """The image's address, or None while the public bucket is off: the copy
    of a person's data never waits on it (CodeRabbit on #116)."""
    try:
        return service.url(row)
    except Problem:
        return None


def _video_address(row: MediaVideo) -> str | None:
    """The video's address, or None while the public bucket is off."""
    try:
        return videos.public_url(row.key)
    except Problem:
        return None


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    rows = await db.scalars(
        select(MediaImage)
        .where(MediaImage.uploaded_by == subject.user_id)
        .order_by(MediaImage.created_at)
    )
    uploaded = await db.scalars(
        select(MediaVideo)
        .where(MediaVideo.uploaded_by == subject.user_id)
        .order_by(MediaVideo.created_at)
    )
    return {
        "videos": [
            {
                "id": str(row.id),
                "url": _video_address(row),
                "filename": row.filename,
                "title": row.title,
                "uploaded_at": row.created_at.isoformat(),
            }
            for row in uploaded
        ],
        "images": [
            {
                "id": str(row.id),
                "url": _address(row),
                "filename": row.filename,
                "alt": row.alt,
                "uploaded_at": row.created_at.isoformat(),
            }
            for row in rows
        ],
    }


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await db.execute(
        update(MediaImage).where(MediaImage.uploaded_by == subject.user_id).values(uploaded_by=None)
    )
    await db.execute(
        update(MediaVideo).where(MediaVideo.uploaded_by == subject.user_id).values(uploaded_by=None)
    )
