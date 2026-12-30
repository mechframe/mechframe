"""discography's logic (`dev plans/contracts/discography.md` §2).

**A release** is drafted, scheduled and published through the kernel's
lifecycle; its tracks go live with it. A save of a live release, or of one of
its tracks, changes the site at once, writes its search document again and
says `discography.release.changed`.

**A track plays from** its stream file once the job has made it, else from
its SoundCloud link, else in Bandcamp's own player (its own, else its
release's; 0.1.5, `dev plans/contracts/bandcamp-player.md`), else not at all;
a track that can't play is in no public answer. A master goes from the browser
straight to the private bucket on a ticket (`kernel.uploads`, decision 0117), is
judged by its first bytes as it lands, and is queued for
`discography.process_track`, which reads the rest; files a change leaves behind
go after its commit (`discography.delete_files`). A single from a file (0.1.6) is
a draft release with that one upload, published by the job once its stream
file is made (`publish_when_ready`), unless someone decides first.

**A move** follows the release or track, not an address: an old address
names what left it, so none chains. Only a live release leaves one.

**Credits** name a person in a role. A name is one person however often it's
credited (matched without case); one whose last credit goes is removed in the
same save. Covers are media's images, recorded as the release's uses.

**A name may link to a member** (0.1.8, `dev plans/contracts/
discography-link-it.md`): one of the site's `roster.profile` things, read
through item references (hook 11), so discography never imports roster. While
the member is shown, the name in a page's credits links to the member's page.
A deleted member sends their names back to unlinked.

**Plays** are audio-player's (0.1.1, `dev plans/contracts/audio-player.md` §2):
a live track that plays counts through `audio_player.public.count`, a deleted
track's plays are forgotten once it's gone for good, and the Dashboard's card
reads its two weeks through `plays`.

**Every save is kept, and a delete goes to the trash** for 30 days (0.1.12, hook
15, `discography.revisions`), a release with its tracks and a track on its own.
What a delete can't take back waits until then: its files, its covers' uses, its
plays, and the word to other modules that it's gone (`discography.*.deleted`).
"""

from __future__ import annotations

import re
import secrets
import unicodedata
import uuid
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta
from typing import Any, cast
from urllib.parse import urlsplit

import sqlalchemy as sa
from audio_player import public as audio_player
from embeds import public as embeds
from fastapi import Request
from media import public as media
from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from discography import audio
from discography.models import (
    MAX_SLUG,
    MAX_TITLE,
    MAX_TRACKS,
    MAX_URL,
    PLATFORMS,
    SLUG_PATTERN,
    Credit,
    Link,
    Move,
    Person,
    Release,
    Role,
    Track,
)
from discography.schemas import Settings
from kernel import (
    Problem,
    audit,
    clock,
    events,
    jobs,
    lifecycle,
    refs,
    revisions,
    search,
    storage,
    uploads,
)
from kernel import settings as module_settings

MODULE = "discography"
CONTENT_TYPE = "discography.release"
TRACK_TYPE = "discography.track"
MANAGE = "discography.release.manage"
PREFIX = "/music/"
PER_PAGE = 12
ADMIN_PER_PAGE = 50
#: An upload's largest master: about 30 minutes of WAV at 24 bits and 48 kHz (decision 0117).
MAX_MASTER_BYTES = 500 * 1024 * 1024
#: What a master's name may end in, with the extension and type it's stored under.
#: Its bytes are judged for themselves: these say only that it's worth sending.
MASTER_TYPES: dict[str, tuple[str, str]] = {
    "wav": (".wav", "audio/wav"),
    "wave": (".wav", "audio/wav"),
    "aif": (".aiff", "audio/aiff"),
    "aiff": (".aiff", "audio/aiff"),
    "aifc": (".aiff", "audio/aiff"),
    "flac": (".flac", "audio/flac"),
    "ogg": (".ogg", "audio/ogg"),
    "oga": (".ogg", "audio/ogg"),
    "opus": (".ogg", "audio/ogg"),
    "mp3": (".mp3", "audio/mpeg"),
}
PROCESS = "discography.process_track"
DELETE_FILES = "discography.delete_files"
#: A track's plays, as audio-player keeps them.
PLAYS = TRACK_TYPE
#: What a credited name may link to (0.1.8): a member, as item references name it.
MEMBER = "roster.profile"
#: "Plays this week": today and the six days before.
WEEK = 7
_SLUG = re.compile(SLUG_PATTERN)

#: Each platform's hosts, and its name on a page.
PLATFORM_HOSTS: dict[str, tuple[str, ...]] = {
    "spotify": ("open.spotify.com", "spotify.link"),
    "apple-music": ("music.apple.com",),
    "youtube": ("www.youtube.com", "youtube.com", "m.youtube.com", "youtu.be"),
    "youtube-music": ("music.youtube.com",),
    "amazon-music": ("music.amazon.com", "music.amazon.co.uk", "amazon.com", "www.amazon.com"),
    "soundcloud": ("soundcloud.com", "www.soundcloud.com", "m.soundcloud.com", "on.soundcloud.com"),
    "bandcamp": ("bandcamp.com",),
    "tidal": ("tidal.com", "listen.tidal.com"),
    "deezer": ("www.deezer.com", "deezer.com", "deezer.page.link"),
}
PLATFORM_LABELS = {
    "spotify": "Spotify",
    "apple-music": "Apple Music",
    "youtube": "YouTube",
    "youtube-music": "YouTube Music",
    "amazon-music": "Amazon Music",
    "soundcloud": "SoundCloud",
    "bandcamp": "Bandcamp",
    "tidal": "Tidal",
    "deezer": "Deezer",
}
#: A failed upload's code, in words for the board.
ERROR_WORDS = {
    "discography.not_audio": "The file couldn't be read as audio. Export it again as WAV or FLAC.",
    "discography.too_long": "The file runs over 60 minutes.",
    "discography.unsupported_rate": (
        "Its sample rate can't be streamed: export it at 44.1 or 48 kHz."
    ),
    "discography.master_missing": "The uploaded file is gone from storage. Upload it again.",
    "discography.process_failed": "The stream file couldn't be made this time. Try again.",
}
#: The roles a new site starts with, in order (the Credits board's).
STARTER_ROLES = ("Artist", "Featuring", "Produced by", "Written by", "Mastered by")


def _not_found(what: str = "release") -> Problem:
    return Problem(f"discography.{what}_not_found", 404, f"There's no such {what}.")


def _invalid(field: str, code: str, message: str) -> Problem:
    return Problem(code, 422, message, errors={field: [message]})


def _uuid(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise _invalid(field, "kernel.invalid_request", "That isn't an id.") from None


async def settings_of(db: AsyncSession) -> Settings:
    return cast(Settings, await module_settings.for_module(db, MODULE))


def owner(release_id: uuid.UUID) -> str:
    """The release as the media library names a place an image is used."""
    return f"{CONTENT_TYPE}:{release_id}"


def release_path(release: Release) -> str:
    return f"{PREFIX}{release.slug}"


def track_path(release: Release, track: Track) -> str:
    return f"{PREFIX}{release.slug}/{track.slug}"


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at else None


# --- slugs -----------------------------------------------------------------------------------


def slug_for(text: str) -> str:
    """The slug a title spells: "Don't stop" is `dont-stop` (blog's rule)."""
    folded = unicodedata.normalize("NFKD", text.replace("'", "").replace(chr(0x2019), ""))
    words: list[str] = []
    word = ""
    for each in folded.lower():
        if unicodedata.combining(each):
            continue
        if each.isascii() and each.isalnum():
            word += each
        elif word:
            words.append(word)
            word = ""
    if word:
        words.append(word)
    return "-".join(words)[:MAX_SLUG].strip("-")


def _numbered(base: str, number: int) -> str:
    suffix = f"-{number}"
    return f"{base[: MAX_SLUG - len(suffix)].rstrip('-')}{suffix}"


async def _unique(db: AsyncSession, taken: Any, base: str, fallback: str) -> str:
    base = base or fallback
    slug, number = base, 2
    while await db.scalar(taken(slug)) is not None:
        slug = _numbered(base, number)
        number += 1
    return slug


async def unique_release_slug(
    db: AsyncSession, base: str, exclude: uuid.UUID | None, *, moved: bool = False
) -> str:
    """The first no other release has; with `moved`, none that sends visitors on
    to another either."""

    def taken(slug: str) -> Any:
        found = select(Release.id).where(Release.slug == slug)
        if exclude is not None:
            found = found.where(Release.id != exclude)
        return found.union_all(_leaving(slug)) if moved else found

    return await _unique(db, taken, base, "release")


async def unique_track_slug(
    db: AsyncSession, release: Release, base: str, exclude: uuid.UUID | None, *, moved: bool = False
) -> str:
    """The first no other track of the release has; with `moved`, none that sends
    visitors on to another either."""

    def taken(slug: str) -> Any:
        found = select(Track.id).where(Track.release_id == release.id, Track.slug == slug)
        if exclude is not None:
            found = found.where(Track.id != exclude)
        return found.union_all(_leaving(f"{release.slug}/{slug}")) if moved else found

    return await _unique(db, taken, base, "track")


def _leaving(path: str) -> Any:
    """What an address that something left leads to now."""
    return select(Move.release_id).where(Move.old_path == path)


def _taken(slug: str, title: str | None, what: str = "release") -> Problem:
    said = (
        f"Another {what}, {title}, is at {slug}."
        if title
        else f"Another {what} took {slug} just now."
    )
    return Problem(
        "discography.slug_taken", 409, f"{said} Choose another address.", errors={"slug": [said]}
    )


async def _flushed(db: AsyncSession, slug: str, what: str = "release") -> None:
    """Flushes; 409 `discography.slug_taken` when the slug's unique key refuses it.
    Any other integrity error is its own (CodeRabbit on #145)."""
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError as error:
        if "_slug" not in str(error.orig):
            raise
        raise _taken(slug, None, what) from None


# --- reading rows ----------------------------------------------------------------------------


async def get_release(db: AsyncSession, release_id: uuid.UUID, *, lock: bool = False) -> Release:
    statement = select(Release).where(Release.id == release_id)
    found = await db.scalar(statement.with_for_update() if lock else statement)
    if found is None:
        raise _not_found()
    return found


async def get_track(db: AsyncSession, track_id: uuid.UUID, *, lock: bool = False) -> Track:
    statement = select(Track).where(Track.id == track_id)
    found = await db.scalar(statement.with_for_update() if lock else statement)
    if found is None:
        raise _not_found("track")
    return found


async def _release_then_track(db: AsyncSession, track_id: uuid.UUID) -> tuple[Release, Track]:
    """The track's release held, then the track, as a reorder holds them: a save
    or a delete that took the track first could deadlock with it (CodeRabbit on
    #145). The track is read again once held."""
    release = await get_release(db, (await get_track(db, track_id)).release_id, lock=True)
    track = await db.scalar(
        select(Track)
        .where(Track.id == track_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if track is None:
        raise _not_found("track")
    return release, track


async def tracks_of(
    db: AsyncSession, release_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[Track]]:
    wanted = list(set(release_ids))
    found: dict[uuid.UUID, list[Track]] = {each: [] for each in wanted}
    if wanted:
        rows = await db.scalars(
            select(Track).where(Track.release_id.in_(wanted)).order_by(Track.position)
        )
        for track in rows:
            found[track.release_id].append(track)
    return found


# --- what plays ------------------------------------------------------------------------------


def plays_from(track: Track, release: Release) -> str | None:
    """The stream file once one is made, else the SoundCloud link, else
    Bandcamp's player (the track's own, else its release's), else nothing.
    A replaced master leaves its track's stream in place while the new one is
    made, and if that fails, so a replace never takes a track off the site
    (Codex on #145): `stream_key` is set only by a finished job."""
    if track.stream_key:
        return "upload"
    if track.soundcloud_url:
        return "soundcloud"
    if track.bandcamp_url or release.bandcamp_url:
        return "bandcamp"
    return None


def playable_clause() -> Any:
    """`plays_from` as SQL, for a query that joins the track's `Release`."""
    return or_(
        Track.stream_key.is_not(None),
        Track.soundcloud_url.is_not(None),
        Track.bandcamp_url.is_not(None),
        Release.bandcamp_url.is_not(None),
    )


def bandcamp_of(track: Track, release: Release) -> str | None:
    """The Bandcamp player a track plays in: its own, else its release's;
    None unless it plays from Bandcamp."""
    if plays_from(track, release) != "bandcamp":
        return None
    return track.bandcamp_url or release.bandcamp_url


def stream_url(track: Track) -> str | None:
    if not track.stream_key:
        return None
    try:
        return storage.public_url(track.stream_key)
    except storage.StorageNotConfigured:
        return None


def soundcloud_link(url: str) -> tuple[str, str]:
    """The link in its plain form and its kind, a track or a playlist, as
    `embeds` reads it; 422 for anything else."""
    found = embeds.recognise(url.strip())
    if found is None or found.provider != "soundcloud" or found.kind not in ("track", "set"):
        raise _invalid(
            "soundcloud_url",
            "discography.not_soundcloud",
            "That isn't a SoundCloud track or playlist. Copy the link from the track's page.",
        )
    parts = urlsplit(url.strip())
    return f"https://soundcloud.com{parts.path.rstrip('/')}", found.kind


#: What a field says when its paste isn't Bandcamp's player of its kind.
NOT_BANDCAMP = {
    "track": (
        "That isn't a Bandcamp track's embed code. On the track's Bandcamp page, "
        "choose Share, then Embed, and copy the code."
    ),
    "album": (
        "That isn't a Bandcamp album's embed code. On the album's Bandcamp page, "
        "choose Share, then Embed, and copy the code."
    ),
}


def bandcamp_player(pasted: str, kind: str) -> str:
    """The Bandcamp player a paste names, as the page's link with the
    player's id in its fragment: from Bandcamp's own embed code, or from the
    link its field shows back. Only the link is kept, and nothing in a code
    runs or loads (`embeds` reads it by pattern); 422 for anything else, or
    for a player of the other kind."""
    text = pasted.strip()
    if text.startswith("<"):
        code = embeds.from_bandcamp_code(text)
        text = code[0] if code else ""
    found = embeds.recognise(text) if text else None
    if found is None or found.provider != "bandcamp" or found.kind != kind:
        raise _invalid("bandcamp_url", "discography.not_bandcamp", NOT_BANDCAMP[kind])
    parts = urlsplit(text)
    slug = parts.path.strip("/").split("/")[1]
    return f"https://{parts.hostname}/{kind}/{slug}#{parts.fragment}"


# --- covers ----------------------------------------------------------------------------------


def _cover(picture: media.Picture | None) -> dict[str, Any] | None:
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
    db: AsyncSession, releases: Sequence[Release]
) -> dict[uuid.UUID, media.Picture]:
    ids = [
        each for release in releases for each in (release.cover_id, release.back_cover_id) if each
    ]
    return await media.pictures(db, ids)


async def _check_cover(db: AsyncSession, field: str, image_id: uuid.UUID) -> None:
    if await media.picture(db, image_id) is None:
        raise _invalid(field, "discography.cover_not_found", "The media library has no such image.")


async def _place_covers(db: AsyncSession, release: Release) -> None:
    """The release's covers recorded as its uses, and any other image it placed let go."""
    kept = [each for each in (release.cover_id, release.back_cover_id) if each]
    for image_id in kept:
        await media.use(
            db,
            image_id,
            owner=owner(release.id),
            label=release.title,
            link=f"/admin/music/{release.id}",
        )
    await media.release(db, owner=owner(release.id), keep=kept)


# --- credits ---------------------------------------------------------------------------------


async def credits_of(
    db: AsyncSession,
    *,
    release_ids: Iterable[uuid.UUID] = (),
    track_ids: Iterable[uuid.UUID] = (),
) -> dict[uuid.UUID, list[dict[str, Any]]]:
    """Each release's and track's credits, in order, by its id."""
    releases, tracks = list(set(release_ids)), list(set(track_ids))
    found: dict[uuid.UUID, list[dict[str, Any]]] = {each: [] for each in [*releases, *tracks]}
    if not found:
        return found
    rows = await db.execute(
        select(Credit, Person, Role)
        .join(Person, Person.id == Credit.person_id)
        .join(Role, Role.id == Credit.role_id)
        .where(or_(Credit.release_id.in_(releases), Credit.track_id.in_(tracks)))
        .order_by(Credit.position)
    )
    for credit, person, role in rows:
        holder = cast(uuid.UUID, credit.release_id or credit.track_id)  # a CHECK holds one
        found[holder].append(
            {
                "role_id": str(role.id),
                "role": role.name,
                "person_id": str(person.id),
                "name": person.name,
                "profile": person.profile,
                "member_id": person.roster_profile_id,
            }
        )
    return found


def _board_credits(credits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Credits as an editor takes them: the linked member is the Credits board's."""
    return [{key: each[key] for key in each if key != "member_id"} for each in credits]


async def public_credits(db: AsyncSession, credits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each credit as a page says it: its role, its name, and the member's
    page while the name is linked to one the site shows. One read of the
    members for them all, and none when no name is linked."""
    linked = [each["member_id"] for each in credits if each["member_id"] is not None]
    members = (await _members(db, linked) or {}) if linked else {}
    said: list[dict[str, Any]] = []
    for each in credits:
        member = members.get(each["member_id"])
        path = member.path if member is not None and member.live else None
        said.append({"role": each["role"], "name": each["name"], "path": path})
    return said


# --- members (0.1.8) -------------------------------------------------------------------------


def _members_off() -> Problem:
    return Problem("discography.members_off", 422, "The site's members are off.")


async def _members(db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref] | None:
    """The members among `ids` that are there, hidden ones too; None while
    nothing gives members (the module that does is off, or isn't here)."""
    wanted = list(dict.fromkeys(ids))
    found: dict[uuid.UUID, refs.Ref] = {}
    try:
        for start in range(0, len(wanted), refs.MAX_IDS):
            found.update(await refs.find(db, MEMBER, wanted[start : start + refs.MAX_IDS]))
    except refs.UnknownType:
        return None
    return found


async def member_choices(db: AsyncSession, q: str | None, cursor: str | None) -> dict[str, Any]:
    """A page of members to link a name to, hidden ones too."""
    try:
        page = await refs.pick(db, MEMBER, q, cursor=cursor)
    except refs.UnknownType:
        raise _members_off() from None
    except ValueError:
        raise _invalid("cursor", "kernel.invalid_request", "Not a page of these members.") from None
    return {
        "items": [
            {
                "id": str(each.id),
                "name": each.title,
                "line": each.line,
                "image": each.image,
                "shown": each.live,
            }
            for each in page["items"]
        ],
        "next_cursor": page["next_cursor"],
    }


def _person_saved(db: AsyncSession, person: Person, *, by: uuid.UUID | None) -> None:
    person.version += 1
    person.updated_at = clock.now()
    audit.record(
        db, "discography.person.changed", actor=by, target=("discography.person", person.id)
    )


async def link_member(db: AsyncSession, name: str, member_id: uuid.UUID) -> bool:
    """Links the credited `name` to the member while it's still unlinked, and
    says whether it did: so a seed run twice changes nothing, and what staff
    chose stands. The caller commits."""
    person = await db.scalar(
        select(Person)
        .where(func.lower(Person.name) == name.strip().lower(), Person.profile == "unlinked")
        .with_for_update()
    )
    if person is None or member_id not in (await _members(db, [member_id]) or {}):
        return False
    person.profile, person.roster_profile_id = "member", member_id
    _person_saved(db, person, by=None)
    await db.flush()
    return True


async def forget_member(db: AsyncSession, member_id: uuid.UUID) -> None:
    """A deleted member's names back to unlinked, so the Credits board asks
    again. A second run finds none."""
    linked = await db.scalars(
        select(Person).where(Person.roster_profile_id == member_id).with_for_update()
    )
    for person in linked:
        person.profile, person.roster_profile_id = "unlinked", None
        _person_saved(db, person, by=None)
    await db.flush()


async def _person(db: AsyncSession, name: str) -> uuid.UUID:
    now = clock.now()
    await db.execute(
        insert(Person)
        .values(
            id=uuid.uuid4(),
            version=1,
            name=name,
            profile="unlinked",
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing()
    )
    found = await db.scalar(select(Person.id).where(func.lower(Person.name) == name.lower()))
    if found is None:  # only a name deleted between the two statements
        raise Problem("discography.changed", 409, "A credit's name changed just now. Save again.")
    return found


async def _prune_people(db: AsyncSession) -> None:
    """Every person no credit names any more."""
    await db.execute(delete(Person).where(~sa.exists().where(Credit.person_id == Person.id)))


async def _replace_credits(
    db: AsyncSession,
    items: list[dict[str, Any]],
    *,
    release_id: uuid.UUID | None = None,
    track_id: uuid.UUID | None = None,
) -> None:
    role_ids = [_uuid(each["role_id"], "credits") for each in items]
    known = set(await db.scalars(select(Role.id).where(Role.id.in_(role_ids))))
    if any(each not in known for each in role_ids):
        raise _invalid(
            "credits", "discography.role_not_found", "One of those roles isn't on the list."
        )
    await db.execute(
        delete(Credit).where(
            Credit.release_id == release_id if release_id else Credit.track_id == track_id
        )
    )
    for position, (item, role_id) in enumerate(zip(items, role_ids, strict=True)):
        db.add(
            Credit(
                id=uuid.uuid4(),
                person_id=await _person(db, item["name"]),
                role_id=role_id,
                release_id=release_id,
                track_id=track_id,
                position=position,
            )
        )
    await db.flush()
    await _prune_people(db)


# --- links -----------------------------------------------------------------------------------


def platform_of(url: str) -> tuple[str, str]:
    """The platform a streaming link is on, from its host, and the link; 422 otherwise."""
    text = url.strip()
    if len(text) > MAX_URL:
        raise _invalid(
            "links", "discography.not_a_link", f"A link is {MAX_URL} characters at most."
        )
    try:
        parts = urlsplit(text)
        host = (parts.hostname or "").lower()
    except ValueError:
        host, parts = "", None
    if parts is None or parts.scheme.lower() != "https" or not host:
        raise _invalid("links", "discography.not_a_link", "A link starts with https://.")
    for platform in PLATFORMS:
        hosts = PLATFORM_HOSTS[platform]
        if host in hosts or (platform == "bandcamp" and host.endswith(".bandcamp.com")):
            return platform, text
    names = ", ".join(PLATFORM_LABELS[each] for each in PLATFORMS)
    raise _invalid(
        "links",
        "discography.not_a_platform",
        f"{host} isn't one of the platforms a release links to: {names}.",
    )


async def _replace_links(db: AsyncSession, release_id: uuid.UUID | None, urls: list[str]) -> None:
    read = [platform_of(each) for each in urls]
    platforms = [platform for platform, _ in read]
    if len(set(platforms)) != len(platforms):
        raise _invalid("links", "discography.platform_twice", "One link a platform.")
    await db.execute(
        delete(Link).where(
            Link.release_id == release_id if release_id else Link.release_id.is_(None)
        )
    )
    for position, (platform, url) in enumerate(read):
        db.add(
            Link(
                id=uuid.uuid4(),
                release_id=release_id,
                platform=platform,
                url=url,
                position=position,
            )
        )
    await db.flush()


async def links_of(
    db: AsyncSession, release_ids: Iterable[uuid.UUID | None]
) -> dict[uuid.UUID | None, list[dict[str, str]]]:
    wanted = list(set(release_ids))
    found: dict[uuid.UUID | None, list[dict[str, str]]] = {each: [] for each in wanted}
    ids = [each for each in wanted if each is not None]
    clauses = [Link.release_id.in_(ids)] if ids else []
    if None in wanted:
        clauses.append(Link.release_id.is_(None))
    if not clauses:
        return found
    for link in await db.scalars(select(Link).where(or_(*clauses)).order_by(Link.position)):
        found[link.release_id].append(
            {"platform": link.platform, "label": PLATFORM_LABELS[link.platform], "url": link.url}
        )
    return found


# --- search ----------------------------------------------------------------------------------


async def document(db: AsyncSession, release: Release) -> search.Document:
    """A release's words: its lines, its tracks' titles, every credit and,
    while the site shows them, its lyrics."""
    return (await documents(db, [release]))[0]


async def documents(db: AsyncSession, releases: Sequence[Release]) -> list[search.Document]:
    """Each release's words, in the order given: the tracks, credits and the
    lyrics setting read once for them all, so a reindex's page is three reads,
    not three a release (CodeRabbit on #145, 0.1.3)."""
    tracks = await tracks_of(db, [release.id for release in releases])
    shown = {
        release.id: [track for track in tracks[release.id] if plays_from(track, release)]
        for release in releases
    }
    credited = await credits_of(
        db,
        release_ids=[release.id for release in releases],
        track_ids=[track.id for each in shown.values() for track in each],
    )
    lyrics = (await settings_of(db)).show_lyrics
    found: list[search.Document] = []
    for release in releases:
        playing = shown[release.id]
        names = {
            each["name"]
            for holder in (release.id, *(track.id for track in playing))
            for each in credited[holder]
        }
        words = " ".join(
            part
            for part in (
                release.artist_line,
                release.credit_line,
                release.summary,
                *(track.title for track in playing),
                *sorted(names),
                *((track.lyrics or "") for track in playing if lyrics),
            )
            if part
        )
        found.append(
            search.Document(CONTENT_TYPE, release.id, release.title, words, release_path(release))
        )
    return found


async def _touched(db: AsyncSession, release: Release) -> None:
    """A live release changed: its search document again, and the word for the homepage."""
    if release.status != lifecycle.PUBLISHED:
        return
    await search.index(db, await document(db, release))
    from discography.events import ReleaseChanged

    await events.emit(db, "discography.release.changed", ReleaseChanged(release_id=release.id))


# --- public reads ----------------------------------------------------------------------------


def _explicit(release: Release, tracks: Iterable[Track], settings: Settings) -> bool:
    return settings.show_explicit_badge and any(
        t.explicit for t in tracks if plays_from(t, release)
    )


async def cards(db: AsyncSession, releases: Sequence[Release]) -> list[dict[str, Any]]:
    """Live releases as a list shows them, in the order given."""
    settings = await settings_of(db)
    pictures = await pictures_of(db, releases)
    tracks = await tracks_of(db, [release.id for release in releases])
    return [
        {
            "id": str(release.id),
            "title": release.title,
            "slug": release.slug,
            "kind": release.kind,
            "year": release.year,
            "artist_line": release.artist_line,
            "credit_line": release.credit_line,
            "summary": release.summary,
            "cover": _cover(pictures.get(release.cover_id) if release.cover_id else None),
            "explicit": _explicit(release, tracks[release.id], settings),
            "track_count": sum(1 for track in tracks[release.id] if plays_from(track, release)),
            "tracklist_to_come": release.tracklist_to_come,
            "path": release_path(release),
            "published_at": _when(release.published_at),
        }
        for release in releases
    ]


def _cursor_of(at: datetime, ident: uuid.UUID) -> str:
    return f"{at.isoformat()}~{ident}"


def _after(cursor: str) -> tuple[datetime, uuid.UUID]:
    at, mark, ident = cursor.partition("~")
    try:
        when, found = datetime.fromisoformat(at), uuid.UUID(ident)
    except ValueError:
        when = None
    if not mark or when is None or when.utcoffset() is None:
        raise _invalid("cursor", "kernel.invalid_request", "Not a page of these releases.")
    return when, found


async def page_of(
    db: AsyncSession, *, kind: str | None, cursor: str | None, limit: int = PER_PAGE
) -> dict[str, Any]:
    """A page of live releases, newest first."""
    statement = select(Release).where(lifecycle.visible(Release))
    if kind is not None:
        statement = statement.where(Release.kind == kind)
    if cursor is not None:
        at, ident = _after(cursor)
        statement = statement.where(
            sa.tuple_(Release.published_at, Release.id)
            < sa.tuple_(
                sa.literal(at, Release.published_at.type), sa.literal(ident, Release.id.type)
            )
        )
    rows = list(
        await db.scalars(
            statement.order_by(Release.published_at.desc(), Release.id.desc()).limit(limit + 1)
        )
    )
    more = len(rows) > limit
    rows = rows[:limit]
    last = rows[-1] if rows else None
    return {
        "items": await cards(db, rows),
        "next_cursor": (
            _cursor_of(last.published_at, last.id)
            if more and last is not None and last.published_at
            else None
        ),
    }


async def newest(db: AsyncSession, limit: int = PER_PAGE) -> list[Release]:
    return list(
        await db.scalars(
            select(Release)
            .where(lifecycle.visible(Release))
            .order_by(Release.published_at.desc(), Release.id.desc())
            .limit(limit)
        )
    )


#: The ids one read by id takes (0.1.2).
MAX_IDS = 50


async def releases_by_id(
    db: AsyncSession, ids: Sequence[uuid.UUID], *, kind: str | None = None
) -> list[dict[str, Any]]:
    """The live releases among `ids`, in the order given, each once: a
    homepage's deck, after `featured` chose them."""
    wanted = list(dict.fromkeys(ids))
    if not wanted:
        return []
    statement = select(Release).where(Release.id.in_(wanted), lifecycle.visible(Release))
    if kind is not None:
        statement = statement.where(Release.kind == kind)
    found = {release.id: release for release in await db.scalars(statement)}
    return await cards(db, [found[each] for each in wanted if each in found])


async def tracks_by_id(db: AsyncSession, ids: Sequence[uuid.UUID]) -> list[dict[str, Any]]:
    """The live tracks that play among `ids`, in the order given, each once,
    with its release: a homepage's Spotlight, after `featured` chose them."""
    wanted = list(dict.fromkeys(ids))
    if not wanted:
        return []
    rows = list(
        await db.execute(
            select(Track, Release)
            .join(Release, Release.id == Track.release_id)
            .where(Track.id.in_(wanted), lifecycle.visible(Release), playable_clause())
        )
    )
    releases = list({release.id: release for _, release in rows}.values())
    pictures = await pictures_of(db, releases)
    every = await tracks_of(db, [release.id for release in releases])
    numbered = {
        track.id: number
        for release in releases
        for number, track in _shown_tracks(release, every[release.id])
    }
    label = (await settings_of(db)).show_explicit_badge
    found: dict[uuid.UUID, dict[str, Any]] = {}
    for track, release in rows:
        cover = pictures.get(release.cover_id) if release.cover_id else None
        found[track.id] = {
            **_line(release, track, numbered[track.id], label=label),
            "release": {
                "title": release.title,
                "slug": release.slug,
                "artist_line": release.artist_line,
                "cover": _cover(cover),
                "path": release_path(release),
            },
        }
    return [found[each] for each in wanted if each in found]


def _valid_slug(slug: str) -> bool:
    return len(slug) <= MAX_SLUG and _SLUG.fullmatch(slug) is not None


async def live(db: AsyncSession, slug: str) -> Release | str | None:
    """The live release at `slug`; where it is now for an address a live
    release left; else None."""
    if not _valid_slug(slug):
        return None
    found = await db.scalar(select(Release).where(Release.slug == slug, lifecycle.visible(Release)))
    if found is not None:
        return found
    return await _moved(db, slug)


async def _moved(db: AsyncSession, old: str) -> str | None:
    return (await _move_of(db, old))[1]


async def _move_of(db: AsyncSession, old: str) -> tuple[bool, str | None]:
    """Whether an address was left, and where it is now: None when what left it
    can't be shown any more."""
    row = (
        await db.execute(
            select(Release, Move.track_id)
            .join(Move, Move.release_id == Release.id)
            .where(Move.old_path == old, lifecycle.visible(Release))
        )
    ).first()
    if row is None:
        return False, None
    release, track_id = row
    if track_id is None:
        path = release_path(release)
        return True, (path if path != f"{PREFIX}{old}" else None)
    track = await db.get(Track, track_id)
    if track is None or not plays_from(track, release):
        return True, None
    return True, track_path(release, track)


def _line(release: Release, track: Track, number: int, *, label: bool) -> dict[str, Any]:
    """A track as a tracklist shows it; `label` is the site's `show_explicit_badge`."""
    return {
        "id": str(track.id),
        "title": track.title,
        "slug": track.slug,
        "number": number,
        "duration_ms": track.duration_ms,
        "explicit": label and track.explicit,
        "plays_from": plays_from(track, release),
        "stream_url": stream_url(track) if plays_from(track, release) == "upload" else None,
        "soundcloud_url": track.soundcloud_url,
        "soundcloud_kind": track.soundcloud_kind,
        "bandcamp_url": bandcamp_of(track, release),
        "has_lyrics": bool(track.lyrics),
        "path": track_path(release, track),
    }


def _shown_tracks(release: Release, tracks: list[Track]) -> list[tuple[int, Track]]:
    """The release's tracks that play, numbered from 1 in their order."""
    return list(enumerate((track for track in tracks if plays_from(track, release)), start=1))


async def shown(db: AsyncSession, release: Release) -> dict[str, Any]:
    """A live release as its page draws it."""
    [card] = await cards(db, [release])
    pictures = await pictures_of(db, [release])
    tracks = _shown_tracks(release, (await tracks_of(db, [release.id]))[release.id])
    credited = await credits_of(db, release_ids=[release.id])
    links = await links_of(db, [release.id])
    label = (await settings_of(db)).show_explicit_badge
    return {
        **card,
        "back_cover": _cover(
            pictures.get(release.back_cover_id) if release.back_cover_id else None
        ),
        "tracks": [_line(release, track, number, label=label) for number, track in tracks],
        "credits": await public_credits(db, credited[release.id]),
        "links": links[release.id],
        "updated_at": release.updated_at.isoformat(),
    }


async def live_track(
    db: AsyncSession, slug: str, track_slug: str
) -> tuple[Release, Track, int] | str | None:
    """The live, playable track at `slug`/`track_slug`, with its number; where
    it is now for an address it left; else None."""
    if not (_valid_slug(slug) and _valid_slug(track_slug)):
        return None
    release = await db.scalar(
        select(Release).where(Release.slug == slug, lifecycle.visible(Release))
    )
    if release is None:
        # The track's own old address first: it names the track, wherever both
        # slugs have gone since (Codex on #145), and a track that can't play
        # any more is gone, never another track with its old slug (CodeRabbit
        # on #145). Else the release's, then the track's slug looked up there,
        # so no answer is a move to another move.
        left, direct = await _move_of(db, f"{slug}/{track_slug}")
        if left:
            return direct
        moved = await _moved(db, slug)
        if moved is None or moved.count("/") != 2:
            return None
        now = await live_track(db, moved.rsplit("/", 1)[1], track_slug)
        return track_path(now[0], now[1]) if isinstance(now, tuple) else now
    tracks = _shown_tracks(release, (await tracks_of(db, [release.id]))[release.id])
    for number, track in tracks:
        if track.slug == track_slug:
            return release, track, number
    moved = await _moved(db, f"{slug}/{track_slug}")
    return moved


async def track_shown(
    db: AsyncSession, release: Release, track: Track, number: int
) -> dict[str, Any]:
    settings = await settings_of(db)
    pictures = await pictures_of(db, [release])
    credited = await credits_of(db, track_ids=[track.id])
    return {
        **_line(release, track, number, label=settings.show_explicit_badge),
        "release": {
            "title": release.title,
            "slug": release.slug,
            "kind": release.kind,
            "path": release_path(release),
        },
        "artist_line": release.artist_line,
        "cover": _cover(pictures.get(release.cover_id) if release.cover_id else None),
        "peaks": track.peaks if plays_from(track, release) == "upload" else None,
        "lyrics": track.lyrics if settings.show_lyrics and track.lyrics else None,
        "credits": await public_credits(db, credited[track.id]),
    }


async def artist_links(db: AsyncSession) -> list[dict[str, str]]:
    return (await links_of(db, [None]))[None]


# --- the admin: releases ---------------------------------------------------------------------


def _audio(release: Release, track: Track) -> dict[str, Any]:
    return {
        "state": track.audio_state,
        "plays_from": plays_from(track, release),
        "percent": track.processing_percent,
        "error": track.audio_error,
        "error_words": ERROR_WORDS.get(track.audio_error or ""),
        "master_name": track.master_name,
        "master_bytes": track.master_bytes,
        "soundcloud_url": track.soundcloud_url,
        "soundcloud_kind": track.soundcloud_kind,
        "bandcamp_url": track.bandcamp_url,
        "duration_ms": track.duration_ms,
        "stream_url": stream_url(track),
    }


def _admin_track(release: Release, track: Track, credits: int) -> dict[str, Any]:
    return {
        "id": str(track.id),
        "version": track.version,
        "release_id": str(release.id),
        "release_title": release.title,
        "number": track.position + 1,
        "title": track.title,
        "slug": track.slug,
        "explicit": track.explicit,
        "audio": _audio(release, track),
        "has_lyrics": bool(track.lyrics),
        "credit_count": credits,
    }


async def _credit_counts(db: AsyncSession, track_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not track_ids:
        return {}
    rows = await db.execute(
        select(Credit.track_id, func.count())
        .where(Credit.track_id.in_(track_ids))
        .group_by(Credit.track_id)
    )
    return {track_id: int(count) for track_id, count in rows if track_id is not None}


async def _rows(db: AsyncSession, releases: Sequence[Release]) -> list[dict[str, Any]]:
    pictures = await pictures_of(db, releases)
    tracks = await tracks_of(db, [release.id for release in releases])
    return [
        {
            "id": str(release.id),
            "version": release.version,
            "title": release.title,
            "slug": release.slug,
            "kind": release.kind,
            "year": release.year,
            "artist_line": release.artist_line,
            "cover": _cover(pictures.get(release.cover_id) if release.cover_id else None),
            "status": release.status,
            "publish_at": _when(release.publish_at),
            "published_at": _when(release.published_at),
            "track_count": len(tracks[release.id]),
            "unplayable": sum(1 for track in tracks[release.id] if not plays_from(track, release)),
            "tracklist_to_come": release.tracklist_to_come,
            "updated_at": release.updated_at.isoformat(),
        }
        for release in releases
    ]


async def every_release(db: AsyncSession) -> list[dict[str, Any]]:
    """Every release, newest edit first."""
    found = list(await db.scalars(select(Release).order_by(Release.updated_at.desc(), Release.id)))
    return await _rows(db, found)


async def full_release(db: AsyncSession, release: Release) -> dict[str, Any]:
    [row] = await _rows(db, [release])
    pictures = await pictures_of(db, [release])
    tracks = (await tracks_of(db, [release.id]))[release.id]
    counts = await _credit_counts(db, [track.id for track in tracks])
    credited = await credits_of(db, release_ids=[release.id])
    links = await links_of(db, [release.id])
    moves = await db.scalars(
        select(Move.old_path)
        .where(Move.release_id == release.id, Move.track_id.is_(None))
        .order_by(Move.created_at)
    )
    return {
        **row,
        "credit_line": release.credit_line,
        "summary": release.summary,
        "bandcamp_url": release.bandcamp_url,
        "back_cover": _cover(
            pictures.get(release.back_cover_id) if release.back_cover_id else None
        ),
        "tracks": [_admin_track(release, track, counts.get(track.id, 0)) for track in tracks],
        "credits": _board_credits(credited[release.id]),
        "links": links[release.id],
        "moves": [f"{PREFIX}{each}" for each in moves],
        "path": release_path(release),
    }


async def taken_by(db: AsyncSession, slug: str, release_id: uuid.UUID | None) -> str | None:
    """The title of the other release at `slug`, if there is one."""
    found: str | None = await db.scalar(
        select(Release.title).where(Release.slug == slug, Release.id != release_id)
    )
    return found


async def _free(db: AsyncSession, slug: str, release_id: uuid.UUID | None) -> None:
    other = await taken_by(db, slug, release_id)
    if other is not None:
        raise _taken(slug, other)


async def create_release(
    db: AsyncSession, fields: dict[str, Any], *, by: uuid.UUID | None
) -> Release:
    """A new release, a draft. Its slug, left out, is made from its title."""
    title: str = fields["title"]
    if fields.get("slug"):
        slug = fields["slug"]
        await _free(db, slug, None)
    else:
        slug = await unique_release_slug(db, slug_for(title), None)
    covers: dict[str, uuid.UUID | None] = {}
    for field in ("cover_id", "back_cover_id"):
        value = fields.get(field)
        covers[field] = _uuid(value, field) if value else None
        if covers[field] is not None:
            await _check_cover(db, field, cast(uuid.UUID, covers[field]))
    now = clock.now()
    release = Release(
        id=uuid.uuid4(),
        version=1,
        kind=fields.get("kind") or "album",
        title=title,
        slug=slug,
        year=fields.get("year"),
        artist_line=fields.get("artist_line") or "",
        credit_line=fields.get("credit_line") or "",
        summary=fields.get("summary") or "",
        cover_id=covers["cover_id"],
        back_cover_id=covers["back_cover_id"],
        tracklist_to_come=bool(fields.get("tracklist_to_come")),
        created_at=now,
        updated_at=now,
    )
    db.add(release)
    await _flushed(db, slug)
    await db.execute(delete(Move).where(Move.old_path == slug))
    await _place_covers(db, release)
    await revisions.keep(db, CONTENT_TYPE, release.id, by=by)
    audit.record(db, "discography.release.created", actor=by, target=(CONTENT_TYPE, release.id))
    return release


def _changed(problem_of: str, extra: dict[str, Any]) -> Problem:
    return Problem(
        "discography.changed",
        409,
        f"Someone saved this {problem_of} since you opened it. Here is how it reads now.",
        extra=extra,
    )


async def _leave(
    db: AsyncSession, old: str, release_id: uuid.UUID, track_id: uuid.UUID | None
) -> None:
    statement = insert(Move).values(
        old_path=old, release_id=release_id, track_id=track_id, created_at=clock.now()
    )
    await db.execute(
        statement.on_conflict_do_update(
            index_elements=[Move.old_path],
            set_={
                "release_id": statement.excluded.release_id,
                "track_id": statement.excluded.track_id,
                "created_at": statement.excluded.created_at,
            },
        )
    )


RELEASE_FIELDS = (
    "title",
    "kind",
    "year",
    "artist_line",
    "credit_line",
    "summary",
    "tracklist_to_come",
)
_CLEARABLE = ("year",)


async def _reorder(db: AsyncSession, release: Release, ids: list[str]) -> None:
    tracks = (await tracks_of(db, [release.id]))[release.id]
    wanted = [_uuid(each, "track_ids") for each in ids]
    if sorted(wanted) != sorted(track.id for track in tracks) or len(set(wanted)) != len(wanted):
        raise _invalid(
            "track_ids",
            "discography.tracks_changed",
            "Send every one of the release's tracks, once.",
        )
    order = {track_id: position for position, track_id in enumerate(wanted)}
    await db.execute(sa.text("SET CONSTRAINTS uq_discography_track_position DEFERRED"))
    for track in tracks:
        if track.position != order[track.id]:
            track.position = order[track.id]
    await db.flush()


async def change_release(
    db: AsyncSession,
    release_id: uuid.UUID,
    version: int,
    fields: dict[str, Any],
    *,
    by: uuid.UUID | None,
) -> Release:
    """Saves the fields sent; 409 `discography.changed` on a stale `version`."""
    release = await get_release(db, release_id, lock=True)
    if version != release.version:
        raise _changed("release", {"release": await full_release(db, release)})
    await revisions.before(db, CONTENT_TYPE, release.id)
    old_slug = release.slug
    slug = fields.get("slug") or old_slug
    if slug != old_slug:
        await _free(db, slug, release.id)
    for field in ("cover_id", "back_cover_id"):
        if field in fields:
            value = _uuid(fields[field], field) if fields[field] else None
            if value is not None and value != getattr(release, field):
                await _check_cover(db, field, value)
            setattr(release, field, value)
    for name in RELEASE_FIELDS:
        if name not in fields:
            continue
        if fields[name] is None and name not in _CLEARABLE:
            continue
        setattr(release, name, fields[name])
    if "bandcamp_url" in fields:
        pasted = fields["bandcamp_url"]
        release.bandcamp_url = bandcamp_player(pasted, "album") if (pasted or "").strip() else None
    release.slug = slug
    release.version += 1
    release.updated_at = clock.now()
    await _flushed(db, slug)
    if slug != old_slug:
        await db.execute(delete(Move).where(Move.old_path == slug))
        if release.status == lifecycle.PUBLISHED:
            await _leave(db, old_slug, release.id, None)
            for track in (await tracks_of(db, [release.id]))[release.id]:
                await _leave(db, f"{old_slug}/{track.slug}", release.id, track.id)
    if fields.get("credits") is not None:
        await _replace_credits(db, fields["credits"], release_id=release.id)
    if fields.get("links") is not None:
        await _replace_links(db, release.id, fields["links"])
    if fields.get("track_ids") is not None:
        await _reorder(db, release, fields["track_ids"])
    await _place_covers(db, release)
    await _touched(db, release)
    await revisions.keep(db, CONTENT_TYPE, release.id, by=by)
    audit.record(
        db,
        "discography.release.changed",
        actor=by,
        target=(CONTENT_TYPE, release.id),
        details={"moved_from": old_slug} if slug != old_slug else None,
    )
    return release


def _at(text: str) -> datetime:
    try:
        at = datetime.fromisoformat(text)
    except ValueError:
        at = None
    if at is None or at.utcoffset() is None:
        raise _invalid(
            "at",
            "kernel.invalid_request",
            "A time with its zone, such as 2026-12-01T00:00:00-05:00.",
        )
    return at


async def publish(
    db: AsyncSession, release_id: uuid.UUID, at: str | None, *, by: uuid.UUID | None
) -> Release:
    """Live now, or on release day at `at` (the kernel shows it within a minute).
    A single waiting for its stream file goes when the person says, not the job."""
    release = await get_release(db, release_id, lock=True)
    release.publish_when_ready = False
    if at is None:
        await lifecycle.publish(db, release)
        audit.record(
            db, "discography.release.published", actor=by, target=(CONTENT_TYPE, release.id)
        )
    else:
        when = _at(at)
        await lifecycle.schedule(db, release, when)
        audit.record(
            db,
            "discography.release.scheduled",
            actor=by,
            target=(CONTENT_TYPE, release.id),
            details={"at": when.isoformat()},
        )
    return release


async def _leave_tracks_as_read(db: AsyncSession, release: Release) -> None:
    """What visitors read of a live release's tracks takes no later save, as the
    kernel sees to for the release: before it comes down, or is deleted."""
    if release.status == lifecycle.PUBLISHED:
        for track in (await tracks_of(db, [release.id]))[release.id]:
            await revisions.went_live(db, TRACK_TYPE, track.id)


async def unpublish(db: AsyncSession, release_id: uuid.UUID, *, by: uuid.UUID | None) -> Release:
    """Back to a draft, and kept one: a single waiting for its stream file stays a draft."""
    release = await get_release(db, release_id, lock=True)
    release.publish_when_ready = False
    await _leave_tracks_as_read(db, release)
    await lifecycle.unpublish(db, release)
    audit.record(db, "discography.release.unpublished", actor=by, target=(CONTENT_TYPE, release.id))
    return release


def _files_of(track: Track) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if track.master_key:
        found.append({"key": track.master_key, "public": False})
    if track.stream_key:
        found.append({"key": track.stream_key, "public": True})
    return found


async def _delete_later(db: AsyncSession, files: list[dict[str, Any]]) -> None:
    if files:
        await jobs.enqueue(db, DELETE_FILES, {"files": files})


async def remove_release(db: AsyncSession, release_id: uuid.UUID, *, by: uuid.UUID | None) -> None:
    """Off the site and into the trash for 30 days, with its tracks, credits, links
    and moves. Its files, its covers' uses, its tracks' plays and the word that it's
    gone wait until it's let go (`discography.revisions`)."""
    release = await get_release(db, release_id, lock=True)
    slug = release.slug
    await _leave_tracks_as_read(db, release)
    await revisions.trash(db, CONTENT_TYPE, release_id, by=by)
    await db.delete(release)
    await db.flush()
    await _prune_people(db)
    await search.remove(db, CONTENT_TYPE, release_id)
    audit.record(
        db,
        "discography.release.deleted",
        actor=by,
        target=(CONTENT_TYPE, release_id),
        details={"slug": slug},
    )


# --- the admin: tracks -----------------------------------------------------------------------


async def full_track(db: AsyncSession, track: Track) -> dict[str, Any]:
    release = await get_release(db, track.release_id)
    credited = await credits_of(db, track_ids=[track.id])
    return {
        **_admin_track(release, track, len(credited[track.id])),
        "lyrics": track.lyrics,
        "credits": _board_credits(credited[track.id]),
        "peaks": track.peaks,
        "path": track_path(release, track),
        "release_status": release.status,
        "publish_when_ready": release.publish_when_ready,
    }


async def _next_position(db: AsyncSession, release_id: uuid.UUID) -> int:
    top = await db.scalar(select(func.max(Track.position)).where(Track.release_id == release_id))
    return 0 if top is None else top + 1


async def _room_for_one(db: AsyncSession, release_id: uuid.UUID) -> None:
    """409 when the release holds MAX_TRACKS already: a save sends every track's
    id, and takes no more than that (CodeRabbit on #145)."""
    count = await db.scalar(
        select(func.count()).select_from(Track).where(Track.release_id == release_id)
    )
    if (count or 0) >= MAX_TRACKS:
        raise Problem(
            "discography.too_many_tracks",
            409,
            f"A release holds {MAX_TRACKS} tracks at most. Make another release for the rest.",
        )


async def _keep_both(
    db: AsyncSession, release: Release, track: Track, *, by: uuid.UUID | None
) -> None:
    """A new track's first version, and the release's with one track more."""
    await revisions.keep(db, CONTENT_TYPE, release.id, by=by)
    await revisions.keep(db, TRACK_TYPE, track.id, by=by)


async def create_track(
    db: AsyncSession,
    release_id: uuid.UUID,
    title: str,
    soundcloud_url: str | None,
    *,
    by: uuid.UUID | None,
) -> Track:
    """A track at the end of the release: with a SoundCloud link, or no audio yet."""
    release = await get_release(db, release_id, lock=True)
    await _room_for_one(db, release.id)
    await revisions.before(db, CONTENT_TYPE, release.id)
    link, kind = soundcloud_link(soundcloud_url) if soundcloud_url else (None, None)
    now = clock.now()
    track = Track(
        id=uuid.uuid4(),
        version=1,
        release_id=release.id,
        position=await _next_position(db, release.id),
        title=title,
        slug=await unique_track_slug(db, release, slug_for(title), None),
        soundcloud_url=link,
        soundcloud_kind=kind,
        audio_state="none",
        created_at=now,
        updated_at=now,
    )
    db.add(track)
    await _flushed(db, track.slug, "track")
    await _touched(db, release)
    await _keep_both(db, release, track, by=by)
    audit.record(db, "discography.track.created", actor=by, target=("discography.track", track.id))
    return track


def _basename(filename: str | None) -> str:
    """The file's own name, its folders and anything unprintable dropped, whole:
    a title is read from this before the name kept is cut (CodeRabbit on #187)."""
    text = unicodedata.normalize("NFC", (filename or "").replace("\\", "/").rsplit("/", 1)[-1])
    return "".join(each for each in text if each.isprintable()).strip() or "upload"


def _kept_name(name: str) -> str:
    """The name kept for the master: 150 characters at most, its extension whole,
    since a title is read from it (0.1.9)."""
    stem, _, extension = name.rpartition(".")
    return f"{stem[: storage.MAX_FILENAME - len(extension) - 1]}.{extension}"


def single_title(name: str) -> str:
    """A file's name without its extension, underscores and runs of spaces made
    single spaces: what an upload with no title in its tags is called, and what a
    single from a file always is (0.1.6)."""
    stem = name.rsplit(".", 1)[0] if "." in name else name
    words = " ".join(stem.replace("_", " ").split())
    return words[:200] or "Untitled"


def _not_audio() -> Problem:
    return Problem(
        "discography.not_audio",
        415,
        "That isn't audio this site reads: upload WAV, AIFF, FLAC, Ogg or MP3.",
    )


def _storage_off() -> Problem:
    return Problem(
        "discography.storage_off",
        503,
        "Uploads need the site's storage. Until it's set up, use a SoundCloud link.",
    )


async def begin_upload(
    db: AsyncSession, *, filename: str, size: int, by: uuid.UUID
) -> uploads.Ticket:
    """A ticket to send one master straight to the private bucket, over 16 MB in
    parts (0.1.9, decision 0117): 415 `discography.not_audio` for a name that
    isn't one of `MASTER_TYPES`, 413 `discography.too_large` past 500 MB, 503
    `discography.storage_off`."""
    name = _basename(filename)
    kind = MASTER_TYPES.get(name.rpartition(".")[2].lower()) if "." in name else None
    if kind is None:
        raise _not_audio()
    if size > MAX_MASTER_BYTES:
        raise Problem(
            "discography.too_large",
            413,
            "The file is over 500 MB. Export a smaller copy, such as a FLAC, and upload that.",
            extra={"max_bytes": MAX_MASTER_BYTES},
        )
    extension, content_type = kind
    try:
        return await uploads.begin(
            db,
            module=MODULE,
            key=f"discography/masters/{uuid.uuid4()}/{secrets.token_hex(6)}{extension}",
            content_type=content_type,
            size=size,
            max_bytes=MAX_MASTER_BYTES,
            public=False,
            filename=_kept_name(name),
            by=by,
            parts=True,
        )
    except Problem as refused:
        if refused.code != "kernel.storage_off":
            raise
        raise _storage_off() from None


async def part_links(
    db: AsyncSession, upload_id: uuid.UUID, numbers: list[int], *, by: uuid.UUID
) -> list[uploads.PartLink]:
    """A link for each of these parts of a big master (decision 0115)."""
    return await uploads.part_links(db, upload_id, module=MODULE, by=by, numbers=numbers)


async def cancel_upload(db: AsyncSession, upload_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """The upload given up: what landed, if anything, gone."""
    await uploads.cancel(db, upload_id, module=MODULE, by=by)


async def _landed(db: AsyncSession, upload_id: str, *, by: uuid.UUID) -> uploads.Landed:
    """The ticket spent, its file the caller's to keep: 415 `discography.not_audio`,
    the file gone, when it doesn't start as audio. Its length, its rate and
    whether it reads to its end are the job's to find. Until the commit the file
    is the ticket's: a rollback leaves it for the next try, and the ticket's
    cancel or prune takes it, so no master is left that no track names."""
    heard = True

    def looks_like(head: bytes) -> bool:
        nonlocal heard
        heard = audio.starts_as_audio(head)
        return heard

    try:
        return await uploads.finish(
            db, _uuid(upload_id, "upload_id"), module=MODULE, by=by, looks_like=looks_like
        )
    except Problem as refused:
        if refused.code == "kernel.storage_off":
            raise _storage_off() from None
        if not heard:
            raise _not_audio() from None
        raise


async def _take_master(
    db: AsyncSession, track: Track, landed: uploads.Landed, named: dict[str, str] | None = None
) -> None:
    """The landed file the track's master, and the job queued to make its stream.
    `named` is the title and slug the file's name gave a new track, kept on it
    for the job to better from the file's tags (`title_from_tags`)."""
    old = [{"key": track.master_key, "public": False}] if track.master_key else []
    track.master_key, track.master_bytes = landed.key, landed.size
    track.master_name, track.file_named = landed.filename, named
    track.audio_state, track.processing_percent, track.audio_error = "processing", 0, None
    track.updated_at = clock.now()
    await _delete_later(db, old)
    await _queue_process(db, track)


async def _queue_process(db: AsyncSession, track: Track) -> None:
    await jobs.enqueue(db, PROCESS, {"track_id": str(track.id), "master_key": track.master_key})


async def upload_track(
    db: AsyncSession, release_id: uuid.UUID, upload_id: str, *, by: uuid.UUID
) -> Track:
    """A new track at the end of the release from a landed master, titled from
    its name until the job reads its tags, queued for processing."""
    landed = await _landed(db, upload_id, by=by)
    release = await get_release(db, release_id, lock=True)
    return await _uploaded_track(
        db, release, landed, single_title(landed.filename or ""), from_tags=True, by=by
    )


async def upload_single(db: AsyncSession, upload_id: str, *, by: uuid.UUID) -> Track:
    """A single from a landed master (0.1.6, the video contract's §2 F): a draft
    release of kind `single` and its one track, both named after the file
    without its extension, whatever its tags say, with `publish_when_ready`, so
    the job puts it on the site once its stream file is made. A file refused
    leaves no release."""
    landed = await _landed(db, upload_id, by=by)
    title = single_title(landed.filename or "")
    release = await create_release(db, {"title": title, "kind": "single"}, by=by)
    release.publish_when_ready = True
    return await _uploaded_track(db, release, landed, title, from_tags=False, by=by)


async def _uploaded_track(
    db: AsyncSession,
    release: Release,
    landed: uploads.Landed,
    title: str,
    *,
    from_tags: bool,
    by: uuid.UUID,
) -> Track:
    """A track at the end of `release`, held by the caller, with the landed file
    its master."""
    await _room_for_one(db, release.id)
    await revisions.before(db, CONTENT_TYPE, release.id)
    now = clock.now()
    track = Track(
        id=uuid.uuid4(),
        version=1,
        release_id=release.id,
        position=await _next_position(db, release.id),
        title=title,
        slug=await unique_track_slug(db, release, slug_for(title), None),
        audio_state="none",
        created_at=now,
        updated_at=now,
    )
    db.add(track)
    await _flushed(db, track.slug, "track")
    named = {"title": track.title, "slug": track.slug} if from_tags else None
    await _take_master(db, track, landed, named)
    await _keep_both(db, release, track, by=by)
    audit.record(db, "discography.track.uploaded", actor=by, target=("discography.track", track.id))
    return track


async def title_from_tags(
    db: AsyncSession, release: Release, track: Track, title: str | None
) -> None:
    """The job's: a track uploaded to a release takes the title in its file's
    tags, and the address that spells, each only while it's still what the
    file's name gave (`file_named`), so nothing typed since is lost. A job that
    fails leaves `file_named`, so Try again's does the same (Codex and
    CodeRabbit on #297). Its version stands, as it does when the job sets its
    length: an editor open on it follows, and a save sends only what the person
    changed. The caller holds the release, then the track."""
    named, track.file_named = track.file_named, None
    said = " ".join((title or "").split())[:MAX_TITLE]
    if named is None or not said or track.title != named["title"] or said == track.title:
        return
    track.title = said
    old_slug = track.slug
    if old_slug == named["slug"]:
        track.slug = await unique_track_slug(db, release, slug_for(said), track.id)
    await _flushed(db, track.slug, "track")
    if track.slug != old_slug:
        await db.execute(delete(Move).where(Move.old_path == f"{release.slug}/{track.slug}"))
        if release.status == lifecycle.PUBLISHED:
            await _leave(db, f"{release.slug}/{old_slug}", release.id, track.id)
    await revisions.keep(db, TRACK_TYPE, track.id, by=None)


async def replace_audio(
    db: AsyncSession, track_id: uuid.UUID, upload_id: str, *, by: uuid.UUID
) -> Track:
    """A new master for the track: its stream is made again. The old stream
    plays until the new one is ready."""
    landed = await _landed(db, upload_id, by=by)
    track = await get_track(db, track_id, lock=True)
    await _take_master(db, track, landed)
    track.version += 1
    audit.record(db, "discography.track.uploaded", actor=by, target=("discography.track", track.id))
    return track


async def remove_audio(db: AsyncSession, track_id: uuid.UUID, *, by: uuid.UUID | None) -> Track:
    """The upload gone: the track plays from its link or its Bandcamp player, if it has one."""
    track = await get_track(db, track_id, lock=True)
    release = await get_release(db, track.release_id)
    files = _files_of(track)
    track.master_key = track.master_name = track.stream_key = None
    track.master_bytes = track.processing_percent = None
    track.audio_error = None
    track.peaks = None
    track.audio_state = "none"
    if not plays_from(track, release):
        track.duration_ms = None
    track.version += 1
    track.updated_at = clock.now()
    await _delete_later(db, files)
    await _touched(db, release)
    audit.record(
        db, "discography.track.audio_removed", actor=by, target=("discography.track", track.id)
    )
    return track


async def retry(db: AsyncSession, track_id: uuid.UUID, *, by: uuid.UUID | None) -> Track:
    track = await get_track(db, track_id, lock=True)
    if not track.master_key or track.audio_state != "failed":
        raise Problem("discography.nothing_to_retry", 409, "Only a failed upload is tried again.")
    track.audio_state, track.processing_percent, track.audio_error = "processing", 0, None
    await _queue_process(db, track)
    return track


async def track_taken_by(
    db: AsyncSession, release_id: uuid.UUID, slug: str, track_id: uuid.UUID
) -> str | None:
    """The title of the release's other track at `slug`, if there is one."""
    found: str | None = await db.scalar(
        select(Track.title).where(
            Track.release_id == release_id, Track.slug == slug, Track.id != track_id
        )
    )
    return found


TRACK_FIELDS = ("title", "explicit", "lyrics", "duration_ms")


async def change_track(
    db: AsyncSession,
    track_id: uuid.UUID,
    version: int,
    fields: dict[str, Any],
    *,
    by: uuid.UUID | None,
) -> Track:
    release, track = await _release_then_track(db, track_id)
    if version != track.version:
        raise _changed("track", {"track": await full_track(db, track)})
    await revisions.before(db, TRACK_TYPE, track.id)
    old_slug = track.slug
    slug = fields.get("slug") or old_slug
    if "soundcloud_url" in fields:
        link = fields["soundcloud_url"]
        track.soundcloud_url, track.soundcloud_kind = (
            soundcloud_link(link) if link else (None, None)
        )
    if "bandcamp_url" in fields:
        pasted = fields["bandcamp_url"]
        track.bandcamp_url = bandcamp_player(pasted, "track") if (pasted or "").strip() else None
    for name in TRACK_FIELDS:
        if name not in fields:
            continue
        value = fields[name]
        if name in ("title", "explicit") and value is None:
            continue  # neither clears: null leaves it as it is
        if name == "lyrics":
            value = value if value and value.strip() else None
        if name == "duration_ms" and track.stream_key:
            continue  # the stream file's own length stands
        setattr(track, name, value)
    if slug != old_slug:
        taken = await track_taken_by(db, release.id, slug, track.id)
        if taken is not None:
            raise _taken(slug, taken, "track")
    track.slug = slug
    track.version += 1
    track.updated_at = clock.now()
    await _flushed(db, slug, "track")
    if slug != old_slug:
        await db.execute(delete(Move).where(Move.old_path == f"{release.slug}/{slug}"))
        if release.status == lifecycle.PUBLISHED:
            await _leave(db, f"{release.slug}/{old_slug}", release.id, track.id)
    if fields.get("credits") is not None:
        await _replace_credits(db, fields["credits"], track_id=track.id)
    await _touched(db, release)
    await revisions.keep(db, TRACK_TYPE, track.id, by=by)
    audit.record(db, "discography.track.changed", actor=by, target=("discography.track", track.id))
    return track


async def remove_track(db: AsyncSession, track_id: uuid.UUID, *, by: uuid.UUID | None) -> None:
    """Off its release and into the trash for 30 days. Its files, its plays and the
    word that it's gone wait until it's let go (`discography.revisions`)."""
    release, track = await _release_then_track(db, track_id)
    await revisions.before(db, CONTENT_TYPE, release.id)
    await revisions.trash(db, TRACK_TYPE, track_id, by=by)
    await db.delete(track)
    await db.flush()
    await db.execute(sa.text("SET CONSTRAINTS uq_discography_track_position DEFERRED"))
    for position, each in enumerate((await tracks_of(db, [release.id]))[release.id]):
        each.position = position
    await db.flush()
    await _prune_people(db)
    await _touched(db, release)
    await revisions.keep(db, CONTENT_TYPE, release.id, by=by)
    audit.record(db, "discography.track.deleted", actor=by, target=("discography.track", track_id))


SHOWS = ("all", "cant_play", "no_lyrics", "no_credits")


async def every_track(
    db: AsyncSession, *, q: str | None, show: str, cursor: str | None, limit: int = ADMIN_PER_PAGE
) -> dict[str, Any]:
    """Every track on every release, by release then place: the Tracks board."""
    statement = select(Track, Release).join(Release, Release.id == Track.release_id)
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        statement = statement.where(or_(Track.title.ilike(like), Release.title.ilike(like)))
    if show == "cant_play":
        statement = statement.where(~playable_clause())
    elif show == "no_lyrics":
        statement = statement.where(Track.lyrics.is_(None))
    elif show == "no_credits":
        statement = statement.where(~sa.exists().where(Credit.track_id == Track.id))
    offset = 0
    if cursor is not None:
        if not (cursor.isascii() and cursor.isdigit()) or len(cursor) > 6:
            raise _invalid("cursor", "kernel.invalid_request", "Not a page of these tracks.")
        offset = int(cursor)
    rows = list(
        await db.execute(
            statement.order_by(Release.updated_at.desc(), Release.id, Track.position)
            .offset(offset)
            .limit(limit + 1)
        )
    )
    more = len(rows) > limit
    rows = rows[:limit]
    counts = await _credit_counts(db, [track.id for track, _ in rows])
    total = await db.scalar(select(func.count()).select_from(Track)) or 0
    releases = await db.scalar(select(func.count(sa.distinct(Track.release_id)))) or 0
    return {
        "items": [_admin_track(release, track, counts.get(track.id, 0)) for track, release in rows],
        "next_cursor": str(offset + limit) if more else None,
        "total": total,
        "releases": releases,
    }


# --- people, roles and the artist's links ----------------------------------------------------


async def every_person(db: AsyncSession) -> dict[str, Any]:
    people = list(await db.scalars(select(Person).order_by(func.lower(Person.name))))
    rows = await db.execute(
        select(Credit.person_id, Role.name, Release.id, Release.title)
        .join(Role, Role.id == Credit.role_id)
        .outerjoin(Track, Track.id == Credit.track_id)
        .join(Release, Release.id == sa.func.coalesce(Credit.release_id, Track.release_id))
        .order_by(Release.title, Release.id, Role.position)
    )
    # By release, not by title: two releases may share one (CodeRabbit on #145).
    seen: dict[uuid.UUID, dict[uuid.UUID, tuple[str, list[str]]]] = {}
    counts: dict[uuid.UUID, int] = {}
    for person_id, role, release_id, title in rows:
        _, roles = seen.setdefault(person_id, {}).setdefault(release_id, (title, []))
        if role not in roles:
            roles.append(role)
        counts[person_id] = counts.get(person_id, 0) + 1
    # The linked members, or None while the site has no members to link.
    members = (
        await _members(db, [p.roster_profile_id for p in people if p.roster_profile_id])
        if MEMBER in await refs.types(db)
        else None
    )
    items = []
    for person in people:
        by_release = seen.get(person.id, {})
        credited = "; ".join(
            f"{' and '.join(roles)}, {title}" for title, roles in by_release.values()
        )
        items.append(
            {
                "id": str(person.id),
                "version": person.version,
                "name": person.name,
                "profile": person.profile,
                "roster_profile_id": (
                    str(person.roster_profile_id) if person.roster_profile_id else None
                ),
                "member": (
                    _linked_member(person.roster_profile_id, members.get(person.roster_profile_id))
                    if person.roster_profile_id and members is not None
                    else None
                ),
                "credited_for": credited,
                "credits": counts.get(person.id, 0),
            }
        )
    return {
        "items": items,
        "unlinked": sum(1 for p in people if p.profile == "unlinked"),
        "members_on": members is not None,
    }


def _linked_member(member_id: uuid.UUID, member: refs.Ref | None) -> dict[str, Any]:
    """The Credits board's view of a linked member: shown, hidden or gone."""
    if member is None:
        return {"id": str(member_id), "name": None, "line": "", "image": None, "state": "gone"}
    return {
        "id": str(member_id),
        "name": member.title,
        "line": member.line,
        "image": member.image,
        "state": "shown" if member.live else "hidden",
    }


async def change_person(
    db: AsyncSession,
    person_id: uuid.UUID,
    version: int,
    fields: dict[str, Any],
    *,
    by: uuid.UUID | None,
) -> Person:
    person = await db.scalar(select(Person).where(Person.id == person_id).with_for_update())
    if person is None:
        raise _not_found("person")
    if version != person.version:
        raise Problem("discography.changed", 409, "Someone changed this name since you opened it.")
    if fields.get("name"):
        clash = await db.scalar(
            select(Person).where(
                func.lower(Person.name) == fields["name"].lower(), Person.id != person.id
            )
        )
        if clash is not None:
            raise _invalid("name", "discography.name_taken", f"{clash.name} is credited already.")
        person.name = fields["name"]
    if fields.get("member_id"):
        member = _uuid(fields["member_id"], "member_id")
        found = await _members(db, [member])
        if found is None:
            raise _members_off()
        if member not in found:
            raise _invalid("member_id", "discography.member_not_found", "There's no such member.")
        person.profile, person.roster_profile_id = "member", member
    elif fields.get("profile"):
        person.profile = fields["profile"]
        person.roster_profile_id = None
    _person_saved(db, person, by=by)
    await db.flush()
    return person


async def every_role(db: AsyncSession) -> list[dict[str, Any]]:
    rows = await db.execute(
        select(Role, func.count(Credit.id))
        .outerjoin(Credit, Credit.role_id == Role.id)
        .group_by(Role.id)
        .order_by(Role.position)
    )
    return [{"id": str(role.id), "name": role.name, "credits": count} for role, count in rows]


async def put_roles(db: AsyncSession, items: list[dict[str, Any]], *, by: uuid.UUID | None) -> None:
    """The whole list, in order. A role left out goes; 409 if a credit names it."""
    names = [each["name"].lower() for each in items]
    if len(set(names)) != len(names):
        raise _invalid("items", "discography.role_twice", "Each role once.")
    current = {role.id: role for role in await db.scalars(select(Role).with_for_update())}
    kept: set[uuid.UUID] = set()
    for each in items:
        if each.get("id"):
            role_id = _uuid(each["id"], "items")
            if role_id not in current:
                raise _invalid("items", "discography.role_not_found", "That role is gone.")
            if role_id in kept:  # the same role twice, by its id (CodeRabbit on #145)
                raise _invalid("items", "discography.role_twice", "Each role once.")
            kept.add(role_id)
    gone = [role_id for role_id in current if role_id not in kept]
    if gone:
        used = await db.scalar(
            select(Role.name)
            .join(Credit, Credit.role_id == Role.id)
            .where(Role.id.in_(gone))
            .limit(1)
        )
        if used is not None:
            raise Problem(
                "discography.role_in_use", 409, f"Credits name {used}: change them before it goes."
            )
        await db.execute(delete(Role).where(Role.id.in_(gone)))
    for role in current.values():  # out of the way of the new names and places
        role.name, role.position = f"~{role.id}", 1000 + role.position
    await db.flush()
    for position, each in enumerate(items):
        if each.get("id"):
            role = current[_uuid(each["id"], "items")]
            role.name, role.position = each["name"], position
        else:
            db.add(Role(id=uuid.uuid4(), name=each["name"], position=position))
    await db.flush()
    audit.record(db, "discography.roles.changed", actor=by)


async def put_artist_links(db: AsyncSession, urls: list[str], *, by: uuid.UUID | None) -> None:
    await _replace_links(db, None, urls)
    audit.record(db, "discography.links.changed", actor=by)


# --- the dashboard ---------------------------------------------------------------------------


async def unplayable_live(db: AsyncSession) -> tuple[Release, Track] | None:
    """The first track on a live release that can't play."""
    row = (
        await db.execute(
            select(Release, Track)
            .join(Track, Track.release_id == Release.id)
            .where(lifecycle.visible(Release), ~playable_clause())
            .order_by(Release.published_at.desc(), Track.position)
            .limit(1)
        )
    ).first()
    return None if row is None else (row[0], row[1])


async def failed_upload(db: AsyncSession) -> tuple[Release, Track] | None:
    row = (
        await db.execute(
            select(Release, Track)
            .join(Track, Track.release_id == Release.id)
            .where(Track.audio_state == "failed")
            .order_by(Track.updated_at.desc())
            .limit(1)
        )
    ).first()
    return None if row is None else (row[0], row[1])


# --- plays -----------------------------------------------------------------------------------


async def count_play(db: AsyncSession, request: Request, track_id: uuid.UUID) -> bool:
    """One play of a live track that plays, counted once a listener a day by
    audio-player; False for anything else, which counts nothing. Written in the
    caller's transaction.

    The track's row is held (FOR KEY SHARE) until that transaction ends, so a
    delete waits for the play and its `forget` takes it too, rather than the
    play landing after the delete (CodeRabbit on #151). A save of the track or
    the job's stream file doesn't wait: only a delete or a FOR UPDATE does."""
    row = (
        await db.execute(
            select(Track, Release)
            .join(Release, Release.id == Track.release_id)
            .where(Track.id == track_id, lifecycle.visible(Release))
            .with_for_update(read=True, key_share=True, of=Track)
        )
    ).first()
    # Bandcamp's frame says nothing back, so no listen in it is counted (decision 0075).
    if row is None or plays_from(row[0], row[1]) in (None, "bandcamp"):
        return False
    return await audio_player.count(db, request, source=PLAYS, item_id=track_id)


async def plays_week(db: AsyncSession, today: date) -> dict[str, Any]:
    """The Dashboard's "Plays this week": the plays of today and the six days
    before, of the seven before those, and the track with the most this week
    (the first title in order on a tie). Only tracks there are now count."""
    start = today - timedelta(days=WEEK - 1)
    this = await audio_player.plays(db, PLAYS, since=start, until=today)
    last = await audio_player.plays(
        db, PLAYS, since=start - timedelta(days=WEEK), until=start - timedelta(days=1)
    )
    ids = set(this) | set(last)
    titles: dict[uuid.UUID, str] = {}
    if ids:
        rows = await db.execute(select(Track.id, Track.title).where(Track.id.in_(ids)))
        titles = {row.id: row.title for row in rows}
    this = {each: plays for each, plays in this.items() if each in titles}
    leader = min(
        this, key=lambda each: (-this[each], titles[each].casefold(), str(each)), default=None
    )
    return {
        "this_week": sum(this.values()),
        "last_week": sum(plays for each, plays in last.items() if each in titles),
        "leading": None if leader is None else titles[leader],
    }
