"""A piece's versions, and the trash (kernel.revisions, hook 15, decision 0134;
`dev plans/contracts/revisions.md`).

**A version** is what the editor saves: the title, the address, who it's by,
the year, the words, the picture, the video, and the discipline by its term's id
(staff may rename it). When a piece went live isn't in it.

**Brought back,** what can't come leaves the piece as it is now there, and is
named: an address another piece took, a picture or a discipline deleted since,
an artist who may not add pieces any more. A piece always has a picture and a
discipline, so a version from before staff deleted its discipline keeps today's.
An artist brings back versions of their own pieces, never who one is by: that's
for staff holding `portfolio.piece.manage`, as in a save.

**Out of the trash,** a piece is a draft with its id and the day it first went
live. The library keeps its picture meanwhile, since a delete leaves it placed:
it's free, and `portfolio.piece.deleted` said, once the piece is let go.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Any, ClassVar

from media import public as media
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, events, lifecycle, revisions, taxonomy
from kernel import people as kernel_people
from portfolio import service
from portfolio.events import PieceDeleted
from portfolio.models import Piece


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


async def _discipline(db: AsyncSession, term_id: str | None) -> str | None:
    """The slug the discipline has now, or None: there's none, or it was deleted."""
    if term_id is None:
        return None
    ident = uuid.UUID(term_id)
    term = (await taxonomy.by_ids(db, [ident])).get(ident)
    return term.slug if term is not None and term.vocabulary == service.VOCABULARY else None


async def _filed(db: AsyncSession, piece_id: uuid.UUID) -> str | None:
    """The id of the discipline the piece has now."""
    terms = (await taxonomy.terms_for(db, service.CONTENT_TYPE, [piece_id]))[piece_id]
    found = next((each for each in terms if each.vocabulary == service.VOCABULARY), None)
    return str(found.id) if found else None


class Pieces(revisions.Source):
    type = service.CONTENT_TYPE
    label = "Piece"
    edit = service.MANAGE
    delete = service.MANAGE
    edit_own = service.ADD
    delete_own = service.ADD
    link = "/admin/portfolio/{id}"
    labels: ClassVar[Mapping[str, str]] = {
        "title": "Title",
        "slug": "Address",
        "discipline": "Discipline",
        "artist_id": "By",
        "year": "Year",
        "about": "About the piece",
        "image_id": "Picture",
        "video_url": "Video",
    }
    people = ("artist_id",)

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        piece = await db.get(Piece, id)
        if piece is None:
            return None
        return revisions.Fields(
            title=piece.title,
            live=piece.status == lifecycle.PUBLISHED,
            values={
                "title": piece.title,
                "slug": piece.slug,
                "discipline": await _filed(db, id),
                "artist_id": str(piece.artist_id) if piece.artist_id else None,
                "year": piece.year,
                "about": piece.about,
                "image_id": str(piece.image_id),
                "video_url": piece.video_url,
            },
            aside={
                "version": piece.version,
                "created_at": _when(piece.created_at),
                "published_at": _when(piece.published_at),
            },
            owner=piece.artist_id,
            saved_at=piece.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        found = {"slug": f"{service.PREFIX}{values['slug']}"} if values.get("slug") else {}
        if values.get("image_id"):
            image = uuid.UUID(values["image_id"])
            found["image_id"] = (await media.names(db, [image])).get(image, "A deleted picture")
        if values.get("discipline"):
            term_id = uuid.UUID(values["discipline"])
            term = (await taxonomy.by_ids(db, [term_id])).get(term_id)
            found["discipline"] = term.label if term else "A deleted discipline"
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
        piece = await service.get(db, id, lock=True)
        manages = await kernel_people.can(db, by, service.MANAGE)
        kept, left = dict(values), []
        if kept["slug"] != piece.slug and await service.taken_by(db, kept["slug"], id):
            left.append(f"the address {service.PREFIX}{kept.pop('slug')}")
        term_id = kept.pop("discipline")
        if term_id != await _filed(db, id):
            discipline = await _discipline(db, term_id)
            if discipline is None:
                left.append("the discipline")
            else:
                kept["discipline"] = discipline
        artist = kept["artist_id"]
        if artist != (str(piece.artist_id) if piece.artist_id else None) and not (
            manages
            and (
                artist is None or await kernel_people.holding(db, service.ADD, [uuid.UUID(artist)])
            )
        ):
            left.append("who it's by")
            del kept["artist_id"]
        image = uuid.UUID(kept["image_id"])
        if image != piece.image_id and await media.picture(db, image) is None:
            left.append("the picture")
            del kept["image_id"]
        saved = await service.change(
            db,
            id,
            version,
            kept,
            by=by,
            manages=manages,
            adds=await kernel_people.can(db, by, service.ADD),
        )
        return revisions.Restored(saved.version, left)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside, left = fields.values, fields.aside, []
        image = uuid.UUID(values["image_id"])
        if await media.picture(db, image) is None:
            raise Problem(
                "portfolio.image_not_found",
                409,
                "The media library no longer has this piece's picture, so it can't come back.",
            )
        slug = await service.unique_slug(db, values["slug"])
        if slug != values["slug"]:
            left.append(f"the address {service.PREFIX}{values['slug']}")
        artist = uuid.UUID(values["artist_id"]) if values.get("artist_id") else None
        if artist is not None and not await kernel_people.by_ids(db, [artist]):
            left.append("who it's by")
            artist = None
        discipline = await _discipline(db, values.get("discipline"))
        if values.get("discipline") and discipline is None:
            left.append("the discipline")
        video = values.get("video_url")
        piece = Piece(
            id=id,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            title=values["title"],
            slug=slug,
            artist_id=artist,
            year=values.get("year"),
            about=values.get("about", ""),
            image_id=image,
            video_url=video,
            video_id=service.video_id(video) if video else None,
            published_at=_at(aside.get("published_at")),
            created_at=_at(aside.get("created_at")) or clock.now(),
            updated_at=clock.now(),
        )
        db.add(piece)
        await db.flush()
        if discipline is not None:
            await taxonomy.tag(db, service.CONTENT_TYPE, id, service.VOCABULARY, [discipline])
        await service.place_picture(db, piece)
        return revisions.Restored(piece.version, left)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        await media.release(db, owner=service.owner(id))
        await events.emit(db, "portfolio.piece.deleted", PieceDeleted(id=id))


REVISIONS: tuple[revisions.Source, ...] = (Pieces(),)
