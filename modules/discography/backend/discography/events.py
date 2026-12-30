"""discography's events (SPEC.md section 11, decision 0036).

`discography.release.published` goes out once a release, the first time it
goes live, whether at once or on its release day: discography hears the
kernel's `kernel.content.published` for its type, and `announced_at` keeps it
to once. `discography.release.changed` says a live release or one of its
tracks was saved, for a homepage's cache. The deleted events say one is gone for
good, so others let go of it: once it leaves the trash, not at the delete (0.1.12,
hook 15). `discography.track.processed` says a stream file is ready.
It hears `roster.profile.deleted` to unlink a deleted member's credited names,
on a site with roster; without it, nothing says it.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from discography.models import Release
from kernel import clock, events, jobs, lifecycle, search

CONTENT_TYPE = "discography.release"


@events.payload("discography.release.published", v=1)
class ReleasePublished(events.Payload):
    """A release went live for the first time."""

    release_id: uuid.UUID
    slug: str
    title: str
    kind: str
    #: Its page: /music/<slug>.
    path: str


@events.payload("discography.release.changed", v=1)
class ReleaseChanged(events.Payload):
    """A live release, or one of its tracks, changed on the site."""

    release_id: uuid.UUID


@events.payload("discography.release.deleted", v=1)
class ReleaseDeleted(events.Payload):
    """A release is gone for good: 30 days after its delete, or at Delete forever."""

    release_id: uuid.UUID
    #: Its tracks, gone with it.
    track_ids: list[uuid.UUID]


@events.payload("discography.track.processed", v=1)
class TrackProcessed(events.Payload):
    """A track's stream file, duration and peaks are ready."""

    track_id: uuid.UUID
    release_id: uuid.UUID
    duration_ms: int


@events.payload("discography.track.deleted", v=1)
class TrackDeleted(events.Payload):
    """A track deleted by itself is gone for good; one gone with its release is in that's."""

    track_id: uuid.UUID
    release_id: uuid.UUID


async def _announce(ctx: jobs.Context, event: events.Event) -> None:
    heard = event.parse(events.ContentPublished)
    if heard.type != CONTENT_TYPE:
        return
    async with ctx.sessions() as db:
        release = await db.scalar(select(Release).where(Release.id == heard.id).with_for_update())
        if (
            release is None
            or release.announced_at is not None
            or release.status != lifecycle.PUBLISHED
        ):
            return
        release.announced_at = clock.now()
        await events.emit(
            db,
            "discography.release.published",
            ReleasePublished(
                release_id=release.id,
                slug=release.slug,
                title=release.title,
                kind=release.kind,
                path=f"/music/{release.slug}",
            ),
        )
        await db.commit()


ANNOUNCE = events.on("kernel.content.published", "discography.announce_published")(_announce)


async def _settings_changed(ctx: jobs.Context, event: events.Event) -> None:
    """discography's settings saved: each live release indexed again, so search
    holds lyrics only while the site shows them (CodeRabbit on #145)."""
    heard = event.parse(events.SettingsChanged)
    if heard.module != "discography":
        return
    from discography.search import SEARCH  # search reads the service, which reads this

    async with ctx.sessions() as db:
        for source in SEARCH:
            async for document in source.documents(db):
                await search.index(db, document)
        await db.commit()


REINDEX = events.on("kernel.settings.changed", "discography.reindex_on_settings")(_settings_changed)


class _ProfileGone(BaseModel):
    """`roster.profile.deleted` as discography reads it: a view of its own,
    since modules don't import each other (SPEC 11)."""

    model_config = ConfigDict(frozen=True)

    id: uuid.UUID


async def _forget_member(ctx: jobs.Context, event: events.Event) -> None:
    """A member deleted: the names linked to them back to unlinked (0.1.8)."""
    gone = event.parse(_ProfileGone)
    from discography import service  # the service imports this module's events

    async with ctx.sessions() as db:
        await service.forget_member(db, gone.id)
        await db.commit()


FORGET = events.on("roster.profile.deleted", "discography.forget_member")(_forget_member)
