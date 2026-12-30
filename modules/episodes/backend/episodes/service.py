"""episodes' logic (`dev plans/contracts/episodes.md` §2): add, save, publish,
unpublish and delete an episode; read a live one; list them by page and by
what they're about.

**A save of a live episode changes the site at once:** there is no working
copy. Its search document is written again in the same transaction;
publishing and unpublishing are the kernel's to index.

**Its video** is one YouTube video or Short, read by `embeds.public.recognise`
and kept as its id. Nothing is asked of YouTube here.

**What it's about** is another module's thing, `{type, id}`, read through
`kernel.refs` each time: its title and page are never copied. A thing that's a
draft, deleted, or whose module is off is shown to no visitor; the admin says
which. It's no use of the thing (`refs.Pointer`), so it never holds a delete:
the link goes and the episode stays.

**Its picture** is media's image: placing it records the episode as the
image's use (`media.public.use`), and any other image it placed is let go.

**Every save keeps the version before it, and a delete goes to the trash**
(hook 15, `episodes.revisions`): `kernel.revisions` is told in each one's own
transaction, once it holds the episode's row.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from embeds.public import recognise
from media import public as media
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from episodes import options
from episodes.models import MAX_SLUG, SLUG_PATTERN, Episode
from kernel import Problem, audit, clock, lifecycle, refs, revisions, search

CONTENT_TYPE = "episodes.episode"
#: The list, and a live episode's page: /episodes/<slug>.
EPISODES = "/episodes"
PREFIX = "/episodes/"
MANAGE = "episodes.episode.manage"
#: A page of the public list, and the admin's.
PER_PAGE = 24
ADMIN_PER_PAGE = 50
_SLUG = re.compile(SLUG_PATTERN)

WATCH = "https://www.youtube.com/watch?v="
_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}", re.ASCII)
_PLAYER = re.compile(r"/embed/([A-Za-z0-9_-]{11})(?:\?|$)", re.ASCII)
#: The kinds of embeds' YouTube that are one video.
_VIDEOS = frozenset({"video", "short"})

#: A thing, as an episode keeps it.
Thing = tuple[str, uuid.UUID]


class Off:
    """What a thing is while no module on gives its type."""


OFF = Off()
Found = refs.Ref | Off | None


def _not_found() -> Problem:
    return Problem("episodes.episode_not_found", 404, "There's no such episode.")


def invalid(field: str, code: str, message: str) -> Problem:
    return Problem(code, 422, message, errors={field: [message]})


def uuid_of(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise invalid(field, "kernel.invalid_request", "That isn't an id.") from None


async def get(db: AsyncSession, episode_id: uuid.UUID, *, lock: bool = False) -> Episode:
    statement = select(Episode).where(Episode.id == episode_id)
    found = await db.scalar(statement.with_for_update() if lock else statement)
    if found is None:
        raise _not_found()
    return found


def path(episode: Episode) -> str:
    return f"{PREFIX}{episode.slug}"


def day_words(day: date) -> str:
    """A day in US order, as the web writes it: "December 14, 2026"."""
    return f"{day:%B} {day.day}, {day.year}"


def owner(episode_id: uuid.UUID) -> str:
    """The episode as the media library names a place an image is used."""
    return f"{CONTENT_TYPE}:{episode_id}"


# --- slugs -----------------------------------------------------------------------------------


def slug_for(text: str) -> str:
    """The slug a title spells: "Don't stop" is `dont-stop`. Empty when it has
    no letters or digits to spell one with (blog's)."""
    folded = unicodedata.normalize("NFKD", text.replace("'", "").replace(chr(0x2019), ""))
    kept = "".join(each for each in folded.lower() if not unicodedata.combining(each))
    return re.sub(r"[^a-z0-9]+", "-", kept).strip("-")[:MAX_SLUG].rstrip("-")


async def unique_slug(db: AsyncSession, base: str) -> str:
    """`base`, or `base-2`, `base-3` and on, the first no other episode has."""
    base = base or "episode"
    slug, number = base, 2
    while await db.scalar(select(Episode.id).where(Episode.slug == slug)) is not None:
        suffix = f"-{number}"
        slug = f"{base[: MAX_SLUG - len(suffix)].rstrip('-')}{suffix}"
        number += 1
    return slug


def _taken(slug: str) -> Problem:
    said = f"Another episode is at {PREFIX}{slug}."
    return Problem(
        "episodes.slug_taken", 409, f"{said} Choose another address.", errors={"slug": [said]}
    )


async def taken_by(db: AsyncSession, slug: str, episode_id: uuid.UUID | None) -> uuid.UUID | None:
    """The other episode at `slug`, if there is one."""
    other = select(Episode.id).where(Episode.slug == slug)
    if episode_id is not None:
        other = other.where(Episode.id != episode_id)
    found: uuid.UUID | None = await db.scalar(other)
    return found


async def _free(db: AsyncSession, slug: str, episode_id: uuid.UUID | None) -> None:
    if await taken_by(db, slug, episode_id) is not None:
        raise _taken(slug)


#: The slug's own unique constraint: the one failure a flush answers 409 `episodes.slug_taken` for.
SLUG_CONSTRAINT = "uq_episodes_episode_slug"


async def _flushed(db: AsyncSession, slug: str) -> None:
    """Flushes; a slug another episode took meanwhile is 409, and any other
    failure goes up as it is."""
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError as error:
        if SLUG_CONSTRAINT in str(error.orig):
            raise _taken(slug) from None
        raise


# --- the video -------------------------------------------------------------------------------


def video_id(url: str) -> str | None:
    """The id of the one YouTube video `url` is, or None for any other link (featured's)."""
    found = recognise(url)
    if found is None or found.provider != "youtube" or found.kind not in _VIDEOS:
        return None
    match = _PLAYER.search(found.player)
    return match.group(1) if match else None


def watch(ident: str) -> str:
    if not _VIDEO_ID.fullmatch(ident):
        raise ValueError(f"{ident!r} isn't a YouTube video's id.")
    return WATCH + ident


def checked_video(url: str) -> str:
    """The id of the YouTube video `url` is, or 422."""
    ident = video_id(url)
    if ident is None:
        raise invalid(
            "video_url",
            "episodes.not_youtube",
            "An episode's video is one YouTube video's address, not a playlist's or another "
            "site's.",
        )
    return ident


def _video_of(episode: Episode) -> dict[str, str]:
    return {"url": watch(episode.video_id), "video_id": episode.video_id}


# --- the picture -----------------------------------------------------------------------------


def picture_of(picture: media.Picture | None) -> dict[str, Any] | None:
    if picture is None:
        return None
    return {
        "id": str(picture.id),
        "url": picture.url,
        "srcset": picture.srcset,
        "width": picture.width,
        "height": picture.height,
        "alt": picture.alt,
        "decorative": picture.decorative,
    }


async def pictures_of(
    db: AsyncSession, episodes: Sequence[Episode]
) -> dict[uuid.UUID, media.Picture]:
    ids = [episode.image_id for episode in episodes if episode.image_id is not None]
    return await media.pictures(db, ids) if ids else {}


async def _checked_image(db: AsyncSession, value: str) -> uuid.UUID:
    image_id = uuid_of(value, "image_id")
    if await media.picture(db, image_id) is None:
        raise invalid(
            "image_id", "episodes.image_not_found", "The media library has no such image."
        )
    return image_id


async def place_picture(db: AsyncSession, episode: Episode) -> None:
    """The episode's picture recorded as its use, and any other image it placed let go."""
    keep = []
    if episode.image_id is not None:
        keep = [episode.image_id]
        await media.use(
            db,
            episode.image_id,
            owner=owner(episode.id),
            label=episode.title,
            link=f"/admin/episodes/{episode.id}",
        )
    await media.release(db, owner=owner(episode.id), keep=keep)


# --- what it's about -------------------------------------------------------------------------


async def kinds(db: AsyncSession) -> dict[str, str]:
    """The types an episode may be about, by type: its label. The ones the
    site's code names, else every type the modules on offer but episodes' own."""
    offered = await refs.types(db)
    named = options.given().about
    if named is None:
        return {kind: label for kind, label in offered.items() if kind != CONTENT_TYPE}
    return {kind: offered[kind] for kind in named if kind in offered}


async def choices(
    db: AsyncSession, kind: str | None, q: str | None, cursor: str | None
) -> dict[str, Any]:
    """The types an episode may be about, and a page of `kind`'s things to choose from."""
    offered = await kinds(db)
    listed = [{"type": each, "label": label} for each, label in offered.items()]
    if kind is None:
        return {"types": listed, "items": [], "next_cursor": None}
    if kind not in offered:
        raise _not_allowed("type", kind)
    try:
        page = await refs.pick(db, kind, q, cursor=cursor)
    except refs.UnknownType:
        raise _not_allowed("type", kind) from None
    except ValueError:
        raise invalid("cursor", "kernel.invalid_request", "Not a page of these things.") from None
    return {
        "types": listed,
        "items": [
            {
                "type": kind,
                "id": str(ref.id),
                "title": ref.title,
                "line": ref.line,
                "image": ref.image,
                "live": ref.live,
            }
            for ref in page["items"]
        ],
        "next_cursor": page["next_cursor"],
    }


def _not_allowed(field: str, kind: str) -> Problem:
    return invalid(field, "episodes.about_not_allowed", f"An episode here isn't about {kind}.")


async def _checked_about(db: AsyncSession, about: Mapping[str, str]) -> Thing:
    """The thing `about` names, there now and of a type an episode may be about, or 422."""
    kind, ident = about["type"], uuid_of(about["id"], "about")
    if kind not in await kinds(db):
        raise _not_allowed("about", kind)
    try:
        found = await refs.find(db, kind, [ident])
    except refs.UnknownType:
        raise _not_allowed("about", kind) from None
    if ident not in found:
        raise invalid("about", "episodes.about_not_found", "That isn't there any more.")
    return kind, ident


def thing_of(episode: Episode) -> Thing | None:
    if episode.about_type is None or episode.about_id is None:
        return None
    return episode.about_type, episode.about_id


async def found_things(db: AsyncSession, things: Iterable[Thing]) -> dict[Thing, Found]:
    """The things as they are now, one read a type: each one's Ref, OFF while
    no module on gives its type, or None once it's gone."""
    wanted: dict[str, list[uuid.UUID]] = {}
    for kind, ident in things:
        wanted.setdefault(kind, []).append(ident)
    out: dict[Thing, Found] = {}
    for kind, ids in wanted.items():
        for start in range(0, len(ids), refs.MAX_IDS):
            some = ids[start : start + refs.MAX_IDS]
            try:
                found = await refs.find(db, kind, some)
            except refs.UnknownType:
                out.update({(kind, each): OFF for each in some})
                continue
            out.update({(kind, each): found.get(each) for each in some})
    return out


async def things_of(db: AsyncSession, episodes: Iterable[Episode]) -> dict[Thing, Found]:
    """What the episodes are about, as each thing is now."""
    about = (thing_of(episode) for episode in episodes)
    return await found_things(db, [thing for thing in about if thing is not None])


def _about_of(episode: Episode, things: Mapping[Thing, Found]) -> dict[str, Any] | None:
    """What a visitor sees: the thing while its own module shows it, else None."""
    thing = thing_of(episode)
    found = things.get(thing) if thing is not None else None
    if thing is None or not isinstance(found, refs.Ref) or not found.live:
        return None
    return {"type": thing[0], "id": str(thing[1]), "title": found.title, "path": found.path}


def _admin_about(episode: Episode, things: Mapping[Thing, Found]) -> dict[str, Any] | None:
    thing = thing_of(episode)
    if thing is None:
        return None
    found = things.get(thing)
    shown = found if isinstance(found, refs.Ref) else None
    if shown is not None:
        state = "live" if shown.live else "hidden"
    else:
        state = "hidden" if isinstance(found, Off) else "gone"
    return {
        "type": thing[0],
        "id": str(thing[1]),
        "title": shown.title if shown else None,
        "line": shown.line if shown else "",
        "state": state,
        "path": shown.path if shown and shown.live else None,
    }


# --- what the site shows ---------------------------------------------------------------------


def document(episode: Episode) -> search.Document:
    """The episode as site search finds it: its title and its summary."""
    return search.Document(CONTENT_TYPE, episode.id, episode.title, episode.summary, path(episode))


async def live(db: AsyncSession, slug: str) -> Episode | None:
    """The live episode at `slug`, else None."""
    if len(slug) > MAX_SLUG or _SLUG.fullmatch(slug) is None:
        return None
    found: Episode | None = await db.scalar(
        select(Episode).where(Episode.slug == slug, lifecycle.visible(Episode))
    )
    return found


async def shown(db: AsyncSession, episodes: Sequence[Episode]) -> list[dict[str, Any]]:
    """Live episodes as the site shows them, in the order given."""
    pictures = await pictures_of(db, episodes)
    things = await things_of(db, episodes)
    return [
        {
            "id": str(episode.id),
            "slug": episode.slug,
            "title": episode.title,
            "date": episode.date.isoformat(),
            "summary": episode.summary,
            "video": _video_of(episode),
            "picture": (picture_of(pictures.get(episode.image_id)) if episode.image_id else None),
            "about": _about_of(episode, things),
            "path": path(episode),
        }
        for episode in episodes
    ]


def _cursor_of(episode: Episode) -> str:
    return f"{episode.date.isoformat()}~{episode.id}"


def _after(cursor: str) -> Any:
    """A page's cursor, `<date>~<id>`, as a row is compared with it, or 422."""
    at, mark, ident = cursor.partition("~")
    try:
        day, found = date.fromisoformat(at), uuid.UUID(ident)
    except ValueError:
        mark = ""
    if not mark:
        raise invalid("cursor", "kernel.invalid_request", "Not a page of these episodes.")
    return sa.tuple_(Episode.date, Episode.id) < sa.tuple_(
        sa.literal(day, Episode.date.type), sa.literal(found, Episode.id.type)
    )


async def _page(
    db: AsyncSession, statement: Any, *, cursor: str | None, limit: int
) -> tuple[list[Episode], str | None]:
    """A page of the episodes `statement` picks, newest date first, and the next page's cursor."""
    if cursor is not None:
        statement = statement.where(_after(cursor))
    rows = list(
        await db.scalars(
            statement.order_by(Episode.date.desc(), Episode.id.desc()).limit(limit + 1)
        )
    )
    return rows[:limit], _cursor_of(rows[limit - 1]) if len(rows) > limit else None


def _live(about: Thing | None) -> Any:
    statement = select(Episode).where(lifecycle.visible(Episode))
    if about is not None:
        statement = statement.where(Episode.about_type == about[0], Episode.about_id == about[1])
    return statement


async def newest(
    db: AsyncSession, *, about: Thing | None = None, limit: int = PER_PAGE
) -> list[Episode]:
    """The live episodes with the newest dates, those about one thing when it's named."""
    rows, _ = await _page(db, _live(about), cursor=None, limit=limit)
    return rows


async def page_of(
    db: AsyncSession,
    *,
    about: Thing | None = None,
    cursor: str | None = None,
    limit: int = PER_PAGE,
) -> dict[str, Any]:
    """A page of live episodes, newest date first, those about one thing when it's named."""
    rows, after = await _page(db, _live(about), cursor=cursor, limit=limit)
    return {"items": await shown(db, rows), "next_cursor": after}


# --- the admin's reads -----------------------------------------------------------------------


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


async def full(db: AsyncSession, episodes: Sequence[Episode]) -> list[dict[str, Any]]:
    """Episodes as the admin's list and editor show them, in the order given."""
    pictures = await pictures_of(db, episodes)
    things = await things_of(db, episodes)
    return [
        {
            "id": str(episode.id),
            "slug": episode.slug,
            "title": episode.title,
            "date": episode.date.isoformat(),
            "summary": episode.summary,
            "video": _video_of(episode),
            "image_id": str(episode.image_id) if episode.image_id else None,
            "picture": (picture_of(pictures.get(episode.image_id)) if episode.image_id else None),
            "about": _admin_about(episode, things),
            "status": episode.status,
            "publish_at": _when(episode.publish_at),
            "published_at": _when(episode.published_at),
            "version": episode.version,
            "updated_at": episode.updated_at.isoformat(),
            "path": path(episode) if episode.status == lifecycle.PUBLISHED else None,
        }
        for episode in episodes
    ]


async def one(db: AsyncSession, episode: Episode) -> dict[str, Any]:
    (found,) = await full(db, [episode])
    return found


def like(words: str) -> str:
    """`words` as typed for an ILIKE, `%` and `_` meaning themselves (escape \\)."""
    escaped = words.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def every(
    db: AsyncSession, *, q: str | None, cursor: str | None, limit: int = ADMIN_PER_PAGE
) -> dict[str, Any]:
    """A page of every episode, newest date first, matching `q` in the title."""
    statement = select(Episode)
    if q and q.strip():
        statement = statement.where(Episode.title.ilike(like(q.strip()), escape="\\"))
    rows, after = await _page(db, statement, cursor=cursor, limit=limit)
    return {"items": await full(db, rows), "next_cursor": after}


# --- changing --------------------------------------------------------------------------------


async def create(db: AsyncSession, fields: Mapping[str, Any], *, by: uuid.UUID) -> Episode:
    """A new episode, a draft. Its slug, left out, is made from its title; its
    day, left out, is today's (UTC: the editor sends the person's own)."""
    title: str = fields["title"]
    video = checked_video(fields["video_url"])
    if fields.get("slug"):
        slug = fields["slug"]
        await _free(db, slug, None)
    else:
        slug = await unique_slug(db, slug_for(title))
    about = await _checked_about(db, fields["about"]) if fields.get("about") else (None, None)
    image = await _checked_image(db, fields["image_id"]) if fields.get("image_id") else None
    now = clock.now()
    episode = Episode(
        id=uuid.uuid4(),
        version=1,
        title=title,
        slug=slug,
        video_id=video,
        date=date.fromisoformat(fields["date"]) if fields.get("date") else now.date(),
        summary=fields.get("summary") or "",
        about_type=about[0],
        about_id=about[1],
        image_id=image,
        created_at=now,
        updated_at=now,
    )
    db.add(episode)
    await _flushed(db, slug)
    if image is not None:
        await place_picture(db, episode)
    await revisions.keep(db, CONTENT_TYPE, episode.id, by=by)
    audit.record(db, "episodes.episode.created", actor=by, target=(CONTENT_TYPE, episode.id))
    return episode


async def _values(
    db: AsyncSession, episode: Episode, fields: Mapping[str, Any]
) -> dict[str, dict[str, Any]]:
    """What a save's fields put in the row, by field: each checked only where it's new."""
    out: dict[str, dict[str, Any]] = {}
    for name in ("title", "summary"):
        if fields.get(name) is not None:
            out[name] = {name: fields[name]}
    if fields.get("video_url") is not None:
        out["video_url"] = {"video_id": checked_video(fields["video_url"])}
    if fields.get("date") is not None:
        out["date"] = {"date": date.fromisoformat(fields["date"])}
    if fields.get("slug") and fields["slug"] != episode.slug:
        await _free(db, fields["slug"], episode.id)
        out["slug"] = {"slug": fields["slug"]}
    if "about" in fields:
        thing = thing_of(episode)
        sent = fields["about"]
        if sent is None:
            thing = None
        elif thing != (sent["type"], uuid_of(sent["id"], "about")):
            thing = await _checked_about(db, sent)
        kind, ident = thing if thing is not None else (None, None)
        out["about"] = {"about_type": kind, "about_id": ident}
    if "image_id" in fields:
        image = fields["image_id"]
        if image is not None and uuid_of(image, "image_id") != episode.image_id:
            out["image_id"] = {"image_id": await _checked_image(db, image)}
        elif image is None:
            out["image_id"] = {"image_id": None}
    return out


async def change(
    db: AsyncSession,
    episode_id: uuid.UUID,
    version: int,
    fields: Mapping[str, Any],
    *,
    by: uuid.UUID,
) -> Episode:
    """Saves the fields sent; 409 `episodes.changed` on a stale `version`, with
    the episode now. A thing it's already about is kept though it's gone since,
    so saving a title never fails on it."""
    episode = await get(db, episode_id, lock=True)
    if version != episode.version:
        raise Problem(
            "episodes.changed",
            409,
            "Someone saved this episode since you opened it. Here is how it reads now.",
            extra={"episode": await one(db, episode)},
        )
    await revisions.before(db, CONTENT_TYPE, episode.id)
    changed: list[str] = []
    for name, row in (await _values(db, episode, fields)).items():
        if any(getattr(episode, column) != value for column, value in row.items()):
            changed.append(name)
            for column, value in row.items():
                setattr(episode, column, value)
    episode.version += 1
    episode.updated_at = clock.now()
    await _flushed(db, episode.slug)
    if "image_id" in changed or ("title" in changed and episode.image_id is not None):
        await place_picture(db, episode)
    if episode.status == lifecycle.PUBLISHED:
        await search.index(db, document(episode))
    await revisions.keep(db, CONTENT_TYPE, episode.id, by=by)
    audit.record(
        db,
        "episodes.episode.changed",
        actor=by,
        target=(CONTENT_TYPE, episode.id),
        details={"fields": sorted(changed)},
    )
    return episode


def _at(text: str) -> datetime:
    try:
        at = datetime.fromisoformat(text)
    except ValueError:
        at = None
    if at is None or at.utcoffset() is None:
        raise invalid(
            "at",
            "kernel.invalid_request",
            "A time with its zone, such as 2026-12-01T09:00:00+00:00.",
        )
    return at


async def publish(
    db: AsyncSession, episode_id: uuid.UUID, at: str | None, *, by: uuid.UUID
) -> Episode:
    """Live now, or at `at` (the kernel's `publish_due` shows it within a minute)."""
    episode = await get(db, episode_id, lock=True)
    target = (CONTENT_TYPE, episode.id)
    if at is None:
        await lifecycle.publish(db, episode)
        audit.record(db, "episodes.episode.published", actor=by, target=target)
    else:
        when = _at(at)
        await lifecycle.schedule(db, episode, when)
        audit.record(
            db,
            "episodes.episode.scheduled",
            actor=by,
            target=target,
            details={"at": when.isoformat()},
        )
    return episode


async def unpublish(db: AsyncSession, episode_id: uuid.UUID, *, by: uuid.UUID) -> Episode:
    """Back to a draft: its address answers 404."""
    episode = await get(db, episode_id, lock=True)
    await lifecycle.unpublish(db, episode)
    audit.record(db, "episodes.episode.unpublished", actor=by, target=(CONTENT_TYPE, episode.id))
    return episode


async def remove(db: AsyncSession, episode_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """The episode off the site and into the trash for 30 days, with its search
    document. Its picture stays placed until it's let go (`episodes.revisions`)."""
    episode = await get(db, episode_id, lock=True)
    slug = episode.slug
    await revisions.trash(db, CONTENT_TYPE, episode_id, by=by)
    await db.delete(episode)
    await db.flush()
    await search.remove(db, CONTENT_TYPE, episode_id)
    audit.record(
        db,
        "episodes.episode.deleted",
        actor=by,
        target=(CONTENT_TYPE, episode_id),
        details={"slug": slug},
    )
