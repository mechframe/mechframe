"""A release's and a track's versions, and the trash (kernel.revisions, hook 15,
decision 0134; `dev plans/contracts/revisions.md`).

**A release's version** is what the album editor saves: its words, its address,
its covers, its Bandcamp player, its credits and streaming links, and its tracks
by their ids, in order. What a track says is the track's own, so its versions are
its own too: title, address, Explicit, links, lyrics, credits, and its length
while no stream file gives one. A credit is a role by its id (staff may rename
it) and a name. An uploaded file is in no version, nor is a release day.

**Brought back,** a release's tracks go in the order they had, and those added
since go last: no version adds a track or takes one off. What else can't come
leaves the thing as it is now there, and is named: an address another took, a
picture or a role deleted since, a track taken off.

**Out of the trash,** a release is a draft with its id, and so are its tracks with
theirs, their files, their plays and the addresses that led to them. A credited
name is linked to its member again. **A track** has no draft of its own: it goes
back on its release where it was, so on a live one it's on the site at once. One
whose release is in the trash too waits for that to be restored first.

**Let go,** a release's covers are free, its tracks' files are deleted and their
plays forgotten, and other modules hear that they're gone.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any, ClassVar

import sqlalchemy as sa
from audio_player import public as audio_player
from media import public as media
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from discography import service
from discography.events import ReleaseDeleted, TrackDeleted
from discography.models import Move, Person, Release, Role, Track
from kernel import Problem, clock, events, lifecycle, revisions

KIND_WORDS = {"album": "Album", "ep": "EP", "single": "Single"}
#: A track's columns the trash keeps: every one but its release's.
COLUMNS = tuple(each.key for each in Track.__table__.columns if each.key != "release_id")
_TIMES = ("created_at", "updated_at")


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _some(count: int, one: str, many: str) -> list[str]:
    """The words for `count` things that couldn't come."""
    if count == 0:
        return []
    return [one if count == 1 else f"{count} {many}"]


# --- credits ---------------------------------------------------------------------------------


def _credited(credits: Iterable[Mapping[str, Any]]) -> list[dict[str, str]]:
    return [{"role_id": each["role_id"], "name": each["name"]} for each in credits]


async def _roles(db: AsyncSession, credits: Sequence[Mapping[str, str]]) -> dict[str, str]:
    """The names of these credits' roles that are still on the list, by id."""
    wanted = {uuid.UUID(each["role_id"]) for each in credits}
    rows = await db.execute(select(Role.id, Role.name).where(Role.id.in_(wanted)))
    return {str(ident): name for ident, name in rows}


async def _credits_words(db: AsyncSession, credits: Sequence[Mapping[str, str]]) -> str:
    roles = await _roles(db, credits)
    return "\n".join(
        f"{roles.get(each['role_id'], 'A deleted role')}: {each['name']}" for each in credits
    )


async def _credits_there(
    db: AsyncSession, credits: Sequence[Mapping[str, str]]
) -> tuple[list[dict[str, Any]], list[str]]:
    """The credits whose role is still on the list, and the words for the others."""
    roles = await _roles(db, credits)
    there = [dict(each) for each in credits if each["role_id"] in roles]
    return there, _some(len(credits) - len(there), "a credit", "credits")


def _links_to(credits: Iterable[Mapping[str, Any]]) -> dict[str, list[str | None]]:
    """What the Credits board says of each name: its profile, and the member it links to."""
    return {
        each["name"]: [each["profile"], str(each["member_id"]) if each["member_id"] else None]
        for each in credits
        if each["profile"] != "unlinked"
    }


async def _named(db: AsyncSession, names: Iterable[str]) -> set[str]:
    """Those of `names` that are credited somewhere now, in lower case."""
    wanted = [each.lower() for each in names]
    return set(
        await db.scalars(select(func.lower(Person.name)).where(func.lower(Person.name).in_(wanted)))
    )


async def _link_again(
    db: AsyncSession, links: Mapping[str, Sequence[str | None]], known: set[str]
) -> None:
    """What the Credits board said of a name whose last credit went with the thing,
    said again: a member only while there is one. A name credited elsewhere
    meanwhile, one of `known`, stands as staff have it."""
    again = {name.lower(): said for name, said in links.items() if name.lower() not in known}
    if not again:
        return
    linked = [uuid.UUID(each) for _, each in again.values() if each]
    members = {
        *(await service._members(db, linked) or {}),
        *await revisions.trashed(db, service.MEMBER, linked),  # who may come back too
    }
    people = await db.scalars(
        select(Person)
        .where(func.lower(Person.name).in_(list(again)), Person.profile == "unlinked")
        .with_for_update()
    )
    for person in people:
        profile, member = again[person.name.lower()]
        if member is None:
            person.profile = str(profile)
        elif uuid.UUID(member) in members:
            person.profile, person.roster_profile_id = "member", uuid.UUID(member)
    await db.flush()


# --- tracks ----------------------------------------------------------------------------------


def _row(track: Track) -> dict[str, Any]:
    """The track's row as the trash keeps it: its files are still in the bucket."""
    kept = {name: getattr(track, name) for name in COLUMNS}
    return {**kept, "id": str(track.id), **{name: _when(kept[name]) for name in _TIMES}}


def _again(row: Mapping[str, Any], release_id: uuid.UUID, **now: Any) -> Track:
    """The row the trash kept, as a track of the release, `now` over it: without the
    columns the table has lost since."""
    kept = {name: value for name, value in row.items() if name in COLUMNS}
    times = {name: _at(kept.get(name)) or clock.now() for name in _TIMES}
    return Track(**{**kept, **times, "id": uuid.UUID(row["id"]), **now}, release_id=release_id)


async def _lead_here_again(
    db: AsyncSession, release_id: uuid.UUID, moves: Iterable[Sequence[str | None]]
) -> None:
    """The addresses that led to the release and its tracks, but those something
    has, or left, since."""
    for old, track_id in moves:
        if old is None:
            continue
        slug, _, track = old.partition("/")
        there = (
            select(Track.id)
            .join(Release, Release.id == Track.release_id)
            .where(Release.slug == slug, Track.slug == track)
            if track
            else select(Release.id).where(Release.slug == slug)
        )
        if await db.scalar(there) is not None:
            continue
        await db.execute(
            insert(Move)
            .values(
                old_path=old,
                release_id=release_id,
                track_id=uuid.UUID(track_id) if track_id else None,
                created_at=clock.now(),
            )
            .on_conflict_do_nothing()
        )


async def _moves(db: AsyncSession, clause: Any) -> list[list[str | None]]:
    rows = await db.execute(
        select(Move.old_path, Move.track_id).where(clause).order_by(Move.created_at, Move.old_path)
    )
    return [[old, str(track_id) if track_id else None] for old, track_id in rows]


async def _forget(db: AsyncSession, rows: Sequence[Mapping[str, Any]]) -> None:
    """The tracks the trash kept, gone for good: their plays, and their files after the commit."""
    await audio_player.forget(db, service.PLAYS, [uuid.UUID(row["id"]) for row in rows])
    files = [
        {"key": row[name], "public": public}
        for row in rows
        for name, public in (("master_key", False), ("stream_key", True))
        if row.get(name)
    ]
    await service._delete_later(db, files)


# --- releases --------------------------------------------------------------------------------


class Releases(revisions.Source):
    type = service.CONTENT_TYPE
    label = "Release"
    edit = service.MANAGE
    delete = service.MANAGE
    link = "/admin/music/{id}"
    labels: ClassVar[Mapping[str, str]] = {
        "cover_id": "Front cover",
        "back_cover_id": "Back cover",
        "title": "Title",
        "kind": "Kind",
        "year": "Year",
        "artist_line": "Artist line",
        "credit_line": "Credit",
        "summary": "Summary",
        "bandcamp_url": "Bandcamp player",
        "slug": "Address",
        "tracklist_to_come": "Tracklist to come",
        "track_ids": "Tracks",
        "credits": "Credits",
        "links": "Streaming links",
    }

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        release = await db.get(Release, id)
        if release is None:
            return None
        tracks = (await service.tracks_of(db, [id]))[id]
        credited = await service.credits_of(
            db, release_ids=[id], track_ids=[track.id for track in tracks]
        )
        return revisions.Fields(
            title=release.title,
            live=release.status == lifecycle.PUBLISHED,
            values={
                "title": release.title,
                "slug": release.slug,
                "kind": release.kind,
                "year": release.year,
                "artist_line": release.artist_line,
                "credit_line": release.credit_line,
                "summary": release.summary,
                "cover_id": str(release.cover_id) if release.cover_id else None,
                "back_cover_id": str(release.back_cover_id) if release.back_cover_id else None,
                "bandcamp_url": release.bandcamp_url,
                "tracklist_to_come": release.tracklist_to_come,
                "track_ids": [str(track.id) for track in tracks],
                "credits": _credited(credited[id]),
                "links": [each["url"] for each in (await service.links_of(db, [id]))[id]],
            },
            aside={
                "version": release.version,
                "created_at": _when(release.created_at),
                "published_at": _when(release.published_at),
                "announced_at": _when(release.announced_at),
                "tracks": [
                    {**_row(track), "credits": _credited(credited[track.id])} for track in tracks
                ],
                "moves": await _moves(db, Move.release_id == id),
                "people": _links_to(each for every in credited.values() for each in every),
            },
            holds=tuple((service.TRACK_TYPE, track.id) for track in tracks),
            saved_at=release.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        found = {"kind": KIND_WORDS.get(values.get("kind", ""), "")}
        if values.get("slug"):
            found["slug"] = f"{service.PREFIX}{values['slug']}"
        covers = [name for name in ("cover_id", "back_cover_id") if values.get(name)]
        names = await media.names(db, [uuid.UUID(values[name]) for name in covers])
        for name in covers:
            found[name] = names.get(uuid.UUID(values[name]), "A deleted picture")
        if values.get("track_ids"):
            ids = [uuid.UUID(each) for each in values["track_ids"]]
            rows = await db.execute(select(Track.id, Track.title).where(Track.id.in_(ids)))
            titles = {row.id: row.title for row in rows}
            found["track_ids"] = "\n".join(titles.get(each, "A deleted track") for each in ids)
        if values.get("credits"):
            found["credits"] = await _credits_words(db, values["credits"])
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
        release = await service.get_release(db, id, lock=True)
        kept, left = dict(values), []
        if kept["slug"] != release.slug and await service.taken_by(db, kept["slug"], id):
            left.append(f"the address {service.PREFIX}{kept.pop('slug')}")
        for name, cover in (("cover_id", "the front cover"), ("back_cover_id", "the back cover")):
            if kept[name] and await media.picture(db, uuid.UUID(kept[name])) is None:
                left.append(cover)
                del kept[name]
        now = [str(track.id) for track in (await service.tracks_of(db, [id]))[id]]
        wanted = [each for each in kept.pop("track_ids") if each in now]
        kept["track_ids"] = [*wanted, *(each for each in now if each not in wanted)]
        left += _some(len(values["track_ids"]) - len(wanted), "a track", "tracks")
        kept["credits"], gone = await _credits_there(db, kept["credits"])
        saved = await service.change_release(db, id, version, kept, by=by)
        return revisions.Restored(saved.version, left + gone)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside, left = fields.values, fields.aside, []
        slug = await service.unique_release_slug(db, values["slug"], None)
        if slug != values["slug"]:
            left.append(f"the address {service.PREFIX}{values['slug']}")
        covers: dict[str, uuid.UUID | None] = {}
        for name, cover in (("cover_id", "the front cover"), ("back_cover_id", "the back cover")):
            covers[name] = uuid.UUID(values[name]) if values.get(name) else None
            image = covers[name]
            if image is not None and await media.picture(db, image) is None:
                left.append(cover)
                covers[name] = None
        release = Release(
            id=id,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            title=values["title"],
            slug=slug,
            kind=values.get("kind", "album"),
            year=values.get("year"),
            artist_line=values.get("artist_line", ""),
            credit_line=values.get("credit_line", ""),
            summary=values.get("summary", ""),
            **covers,
            bandcamp_url=values.get("bandcamp_url"),
            tracklist_to_come=values.get("tracklist_to_come", False),
            published_at=_at(aside.get("published_at")),
            announced_at=_at(aside.get("announced_at")),
            created_at=_at(aside.get("created_at")) or clock.now(),
            updated_at=clock.now(),
        )
        db.add(release)
        await db.flush()
        await db.execute(delete(Move).where(Move.old_path == slug))
        rows = aside.get("tracks") or []
        tracks = [_again(row, id) for row in rows]
        db.add_all(tracks)
        await db.flush()
        known = await _named(db, aside.get("people") or {})
        gone = 0
        for credits, at in [
            (values.get("credits") or [], {"release_id": id}),
            *((row["credits"], {"track_id": uuid.UUID(row["id"])}) for row in rows),
        ]:
            there, _ = await _credits_there(db, credits)
            gone += len(credits) - len(there)
            await service._replace_credits(db, there, **at)
        left += _some(gone, "a credit", "credits")
        await _link_again(db, aside.get("people") or {}, known)
        await service._replace_links(db, id, values.get("links") or [])
        await _lead_here_again(db, id, aside.get("moves") or [])
        await service._place_covers(db, release)
        await _made_again(db, tracks)
        return revisions.Restored(release.version, left)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        rows = fields.aside.get("tracks") or []
        tracks = [uuid.UUID(row["id"]) for row in rows]
        await media.release(db, owner=service.owner(id))
        await _forget(db, rows)
        for track_id in tracks:  # each one's own versions: they went with the release
            await revisions.forget(db, service.TRACK_TYPE, track_id)
        await events.emit(
            db, "discography.release.deleted", ReleaseDeleted(release_id=id, track_ids=tracks)
        )


async def _made_again(db: AsyncSession, tracks: Iterable[Track]) -> None:
    """A stream file still being made as a track was deleted is made now: the job that
    was at it found no track."""
    for track in tracks:
        if track.audio_state == "processing":
            track.processing_percent = 0
            await service._queue_process(db, track)
    await db.flush()


class Tracks(revisions.Source):
    type = service.TRACK_TYPE
    label = "Track"
    edit = service.MANAGE
    delete = service.MANAGE
    link = "/admin/music/tracks?track={id}"
    labels: ClassVar[Mapping[str, str]] = {
        "title": "Title",
        "slug": "Address",
        "explicit": "Explicit",
        "soundcloud_url": "SoundCloud link",
        "bandcamp_url": "Bandcamp player",
        "duration_ms": "Length",
        "lyrics": "Lyrics",
        "credits": "Credits",
    }

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        track = await db.get(Track, id)
        if track is None:
            return None
        release = await service.get_release(db, track.release_id)
        credited = (await service.credits_of(db, track_ids=[id]))[id]
        values = {
            "title": track.title,
            "slug": track.slug,
            "explicit": track.explicit,
            "soundcloud_url": track.soundcloud_url,
            "bandcamp_url": track.bandcamp_url,
            "lyrics": track.lyrics,
            "credits": _credited(credited),
        }
        if not track.stream_key:  # typed for a link; a stream file has its own
            values["duration_ms"] = track.duration_ms
        return revisions.Fields(
            title=track.title,
            live=release.status == lifecycle.PUBLISHED
            and service.plays_from(track, release) is not None,
            values=values,
            aside={
                "release_id": str(release.id),
                "release": release.title,
                "row": _row(track),
                "moves": await _moves(db, Move.track_id == id),
                "people": _links_to(credited),
            },
            saved_at=track.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        found: dict[str, str] = {}
        length = values.get("duration_ms")
        if length is not None:
            minutes, seconds = divmod(round(length / 1000), 60)
            found["duration_ms"] = f"{minutes}:{seconds:02}"
        if values.get("credits"):
            found["credits"] = await _credits_words(db, values["credits"])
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
        release, track = await service._release_then_track(db, id)
        kept, left = dict(values), []
        if kept["slug"] != track.slug and await service.track_taken_by(
            db, release.id, kept["slug"], id
        ):
            left.append(f"the address {service.release_path(release)}/{kept.pop('slug')}")
        kept["credits"], gone = await _credits_there(db, kept["credits"])
        saved = await service.change_track(db, id, version, kept, by=by)
        return revisions.Restored(saved.version, left + gone)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside = fields.values, fields.aside
        release = await self._its_release(db, uuid.UUID(aside["release_id"]), aside["release"])
        await service._room_for_one(db, release.id)
        await revisions.before(db, service.CONTENT_TYPE, release.id)
        row, left = aside["row"], []
        slug = await service.unique_track_slug(db, release.id, row["slug"], None)
        if slug != row["slug"]:
            left.append(f"the address {service.release_path(release)}/{row['slug']}")
        others = (await service.tracks_of(db, [release.id]))[release.id]
        position = min(row["position"], len(others))
        await db.execute(sa.text("SET CONSTRAINTS uq_discography_track_position DEFERRED"))
        for at, each in enumerate(others):
            each.position = at if at < position else at + 1
        # One more than an editor left open on it holds: its save is asked about, not taken.
        track = _again(
            row,
            release.id,
            version=row["version"] + 1,
            slug=slug,
            position=position,
            updated_at=clock.now(),
        )
        db.add(track)
        await db.flush()
        await db.execute(delete(Move).where(Move.old_path == f"{release.slug}/{slug}"))
        known = await _named(db, aside.get("people") or {})
        credits, gone = await _credits_there(db, values.get("credits") or [])
        await service._replace_credits(db, credits, track_id=id)
        await _link_again(db, aside.get("people") or {}, known)
        await _lead_here_again(db, release.id, aside.get("moves") or [])
        await _made_again(db, [track])
        await service._touched(db, release)
        await revisions.keep(db, service.CONTENT_TYPE, release.id, by=by)
        return revisions.Restored(track.version, left + gone)

    async def _its_release(self, db: AsyncSession, id: uuid.UUID, title: str) -> Release:
        """The release a track goes back on, held; 409 when there's none to put it on."""
        release = await db.scalar(select(Release).where(Release.id == id).with_for_update())
        if release is not None:
            return release
        waits = bool(await revisions.trashed(db, service.CONTENT_TYPE, [id]))
        raise Problem(
            "discography.release_trashed" if waits else "discography.release_gone",
            409,
            (
                f"It was on {title}, which is in the trash too. Restore that first."
                if waits
                else f"It was on {title}, which is gone for good, so there's nothing to put it on."
            ),
        )

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        await _forget(db, [fields.aside["row"]])
        await events.emit(
            db,
            "discography.track.deleted",
            TrackDeleted(track_id=id, release_id=uuid.UUID(fields.aside["release_id"])),
        )


REVISIONS: tuple[revisions.Source, ...] = (Releases(), Tracks())
