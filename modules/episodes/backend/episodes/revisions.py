"""An episode's versions, and the trash (kernel.revisions, hook 15, decision 0134;
`dev plans/contracts/revisions.md`).

**A version** is what the editor saves: the video by its watch address, the
title, the address, the day, the summary, what it's about and the picture. When
an episode went live isn't in it.

**Brought back,** what can't come leaves the episode as it is now there, and is
named: an address another episode took, a picture deleted since, or what it was
about, once that's deleted, its module is off, or the site's code no longer lets
an episode be about it.

**Out of the trash,** an episode is a draft with its id and the day it first
went live. What it was about comes with it unless it's deleted: a thing whose
module is only off is kept, as an episode that was never deleted keeps it. The
library keeps its picture meanwhile, since a delete leaves it placed: it's free
once the episode is let go.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any, ClassVar

from media import public as media
from sqlalchemy.ext.asyncio import AsyncSession

from episodes import service
from episodes.models import Episode
from kernel import clock, lifecycle, refs, revisions


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _thing(about: Mapping[str, str] | None) -> service.Thing | None:
    return (about["type"], uuid.UUID(about["id"])) if about else None


class Episodes(revisions.Source):
    type = service.CONTENT_TYPE
    label = "Episode"
    edit = service.MANAGE
    delete = service.MANAGE
    link = "/admin/episodes/{id}"
    #: As the editor's fields read (`web/editing.ts`).
    labels: ClassVar[Mapping[str, str]] = {
        "video_url": "YouTube link",
        "title": "Title",
        "date": "Date",
        "summary": "Summary",
        "about": "About",
        "image_id": "Picture",
        "slug": "Address",
    }

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        episode = await db.get(Episode, id)
        if episode is None:
            return None
        thing = service.thing_of(episode)
        return revisions.Fields(
            title=episode.title,
            live=episode.status == lifecycle.PUBLISHED,
            values={
                "video_url": service.watch(episode.video_id),
                "title": episode.title,
                "date": episode.date.isoformat(),
                "summary": episode.summary,
                "about": {"type": thing[0], "id": str(thing[1])} if thing else None,
                "image_id": str(episode.image_id) if episode.image_id else None,
                "slug": episode.slug,
            },
            aside={
                "version": episode.version,
                "created_at": _when(episode.created_at),
                "published_at": _when(episode.published_at),
            },
            saved_at=episode.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        found = {"slug": f"{service.PREFIX}{values['slug']}"} if values.get("slug") else {}
        if values.get("date"):
            found["date"] = service.day_words(date.fromisoformat(values["date"]))
        if values.get("image_id"):
            image = uuid.UUID(values["image_id"])
            found["image_id"] = (await media.names(db, [image])).get(image, "A deleted picture")
        thing = _thing(values.get("about"))
        if thing is not None:
            there = (await service.found_things(db, [thing]))[thing]
            if isinstance(there, refs.Ref):
                found["about"] = there.title
            else:  # as the editor says it (`web/editing.ts`)
                found["about"] = (
                    "Something that's been deleted"
                    if there is None
                    else "Something from a feature that's off"
                )
        return found

    async def put_back(
        self,
        db: AsyncSession,
        id: uuid.UUID,
        values: Mapping[str, Any],
        *,
        version: int,
        by: uuid.UUID,
    ) -> revisions.Restored:
        episode = await service.get(db, id, lock=True)
        kept, left = dict(values), []
        if kept["slug"] != episode.slug and await service.taken_by(db, kept["slug"], id):
            left.append(f"the address {service.PREFIX}{kept.pop('slug')}")
        thing = _thing(kept["about"])
        if thing is not None and thing != service.thing_of(episode):
            there = (await service.found_things(db, [thing]))[thing]
            if thing[0] not in await service.kinds(db) or not isinstance(there, refs.Ref):
                left.append("what it's about")
                del kept["about"]
        image = uuid.UUID(kept["image_id"]) if kept["image_id"] else None
        if image not in (None, episode.image_id) and await media.picture(db, image) is None:
            left.append("the picture")
            del kept["image_id"]
        saved = await service.change(db, id, version, kept, by=by)
        return revisions.Restored(saved.version, left)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside, left = fields.values, fields.aside, []
        slug = await service.unique_slug(db, values["slug"])
        if slug != values["slug"]:
            left.append(f"the address {service.PREFIX}{values['slug']}")
        thing = _thing(values.get("about"))
        if thing is not None and (await service.found_things(db, [thing]))[thing] is None:
            left.append("what it's about")
            thing = None
        image = uuid.UUID(values["image_id"]) if values.get("image_id") else None
        if image is not None and await media.picture(db, image) is None:
            left.append("the picture")
            image = None
        episode = Episode(
            id=id,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            title=values["title"],
            slug=slug,
            video_id=service.checked_video(values["video_url"]),
            date=date.fromisoformat(values["date"]),
            summary=values.get("summary", ""),
            about_type=thing[0] if thing else None,
            about_id=thing[1] if thing else None,
            image_id=image,
            published_at=_at(aside.get("published_at")),
            created_at=_at(aside.get("created_at")) or clock.now(),
            updated_at=clock.now(),
        )
        db.add(episode)
        await db.flush()
        await service.place_picture(db, episode)
        return revisions.Restored(episode.version, left)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        await media.release(db, owner=service.owner(id))


REVISIONS: tuple[revisions.Source, ...] = (Episodes(),)
