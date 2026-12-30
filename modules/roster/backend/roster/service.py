"""roster's logic (`dev plans/contracts/roster.md` §2): add, save, order and
delete a profile; read a shown one, or the move an old slug left; list the
shown members; their disciplines, photos, links, work and accounts.

**Who may change a profile** (decision 0076): staff holding
`roster.profile.manage` change every field of every profile. Someone holding
`roster.profile.edit` changes their own profile's photo, line, disciplines,
bio, links and work, and only while they hold it, so a member whose role is
taken away keeps no hold on their page. The routes say which each person
holds; the checks are made here, on the row as it's locked.

**A save changes the site at once:** there is no working copy. A shown
profile's search document is written again in the same transaction; hiding
or deleting one takes it out.

**Its disciplines** are terms of the kernel's `roster_discipline` (hook 2). A
save names existing terms: a member never makes one, staff holding
`kernel.taxonomy.manage` do. **Its photo** is media's image: placing it
records the profile as the image's use (`media.public.use`). **Its work** is
item references (hook 11): any module's things through `kernel.refs`, kept
as `{ref_type, ref_id}`, shown on the member's page while they're live.

**Every save keeps the version before it, and a delete goes to the trash**
(hook 15, `roster.revisions`): `kernel.revisions` is told in each one's own
transaction, once it holds the profile's row.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Iterable, Mapping, Sequence
from typing import Any
from urllib.parse import urlsplit

import sqlalchemy as sa
from media import public as media
from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, audit, clock, refs, revisions, search, settings, taxonomy
from kernel import people as kernel_people
from roster.models import (
    MAX_LINK,
    MAX_LINKS,
    MAX_SLUG,
    MAX_WORK,
    SLUG_PATTERN,
    Profile,
    SlugMove,
    Work,
)
from roster.schemas import Settings

CONTENT_TYPE = "roster.profile"
VOCABULARY = "roster_discipline"
#: The Collective page, and a shown member's page: /collective/<slug>.
COLLECTIVE = "/collective"
PREFIX = "/collective/"
EDIT = "roster.profile.edit"
MANAGE = "roster.profile.manage"
#: The most profiles a site holds: the lists answer all of them, and an order names each.
MAX_PROFILES = 500
#: The disciplines read in one page of the kernel's terms.
MAX_TERMS = 500
#: What a member may change on their own profile; every other field is staff's.
OWN = frozenset({"photo_id", "line", "disciplines", "bio", "links", "work"})
STAFF = frozenset({"name", "slug", "badge", "user_id", "shown", "on_ring"})
#: The plain fields a save sets as they're sent.
_PLAIN = ("name", "line", "bio", "badge", "shown", "on_ring")
#: The smallest a photo's shorter side may be.
MIN_PHOTO = 600
_SLUG = re.compile(SLUG_PATTERN)

#: The services a link's host names, by the host's last two parts.
SERVICES = {
    "bandcamp.com": "Bandcamp",
    "facebook.com": "Facebook",
    "fb.com": "Facebook",
    "instagram.com": "Instagram",
    "soundcloud.com": "SoundCloud",
    "spotify.com": "Spotify",
    "tiktok.com": "TikTok",
    "twitter.com": "X",
    "x.com": "X",
    "youtube.com": "YouTube",
    "youtu.be": "YouTube",
}
WEBSITE = "Website"


def _not_found() -> Problem:
    return Problem("roster.profile_not_found", 404, "There's no such member.")


def _forbidden() -> Problem:
    return Problem("kernel.forbidden", 403, "You don't have permission to do that.")


def _invalid(field: str, code: str, message: str) -> Problem:
    return Problem(code, 422, message, errors={field: [message]})


def _uuid(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise _invalid(field, "kernel.invalid_request", "That isn't an id.") from None


async def get(db: AsyncSession, profile_id: uuid.UUID, *, lock: bool = False) -> Profile:
    statement = select(Profile).where(Profile.id == profile_id)
    found = await db.scalar(statement.with_for_update() if lock else statement)
    if found is None:
        raise _not_found()
    return found


def path(profile: Profile) -> str:
    return f"{PREFIX}{profile.slug}"


def owner(profile_id: uuid.UUID) -> str:
    """The profile as the media library names a place an image is used."""
    return f"{CONTENT_TYPE}:{profile_id}"


def _ordered(statement: Any) -> Any:
    return statement.order_by(Profile.position, Profile.name, Profile.id)


# --- who may ---------------------------------------------------------------------------------


def may_change(profile: Profile, *, by: uuid.UUID, manages: bool, edits: bool) -> None:
    """Returns for staff holding `manage`, and for the profile's own member
    while they hold `edit`; otherwise 403."""
    if manages:
        return
    if edits and profile.user_id is not None and profile.user_id == by:
        return
    raise _forbidden()


# --- slugs -----------------------------------------------------------------------------------


def slug_for(text: str) -> str:
    """The slug a name spells: "Lil' Ma" is `lil-ma`. Empty when it has no
    letters or digits to spell one with (blog's)."""
    folded = unicodedata.normalize("NFKD", text.replace("'", "").replace(chr(0x2019), ""))
    parts: list[str] = []
    part = ""
    for each in folded.lower():
        if unicodedata.combining(each):
            continue
        if each.isascii() and each.isalnum():
            part += each
        elif part:
            parts.append(part)
            part = ""
    if part:
        parts.append(part)
    return "-".join(parts)[:MAX_SLUG].strip("-")


async def unique_slug(
    db: AsyncSession, base: str, exclude: uuid.UUID | None = None, *, moved: bool = False
) -> str:
    """`base`, or `base-2`, `base-3` and on, the first no other profile has; with
    `moved`, none that sends visitors on to another profile either."""
    base = base or "member"
    slug, number = base, 2
    while True:
        taken = select(Profile.id).where(Profile.slug == slug)
        if exclude is not None:
            taken = taken.where(Profile.id != exclude)
        if await db.scalar(taken) is None and not (
            moved and await db.scalar(select(SlugMove.slug).where(SlugMove.slug == slug))
        ):
            return slug
        suffix = f"-{number}"
        slug = f"{base[: MAX_SLUG - len(suffix)].rstrip('-')}{suffix}"
        number += 1


def _taken(slug: str) -> Problem:
    said = f"Another member is at {PREFIX}{slug}."
    return Problem(
        "roster.slug_taken", 409, f"{said} Choose another address.", errors={"slug": [said]}
    )


def _account_taken() -> Problem:
    said = "That account is linked to another member's profile."
    return Problem("roster.account_taken", 409, said, errors={"user_id": [said]})


async def taken_by(db: AsyncSession, slug: str, profile_id: uuid.UUID | None) -> uuid.UUID | None:
    """The other profile at `slug`, if there is one."""
    found: uuid.UUID | None = await db.scalar(
        select(Profile.id).where(Profile.slug == slug, Profile.id != profile_id)
    )
    return found


async def _free(db: AsyncSession, slug: str, profile_id: uuid.UUID | None) -> None:
    if await taken_by(db, slug, profile_id) is not None:
        raise _taken(slug)


#: The unique constraints a flush answers 409 for; any other failure goes up as it is.
SLUG_CONSTRAINT = "uq_roster_profile_slug"
ACCOUNT_CONSTRAINT = "uq_roster_profile_user_id"


async def _flushed(db: AsyncSession, slug: str) -> None:
    """Flushes; a slug or an account another profile took meanwhile is 409."""
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError as error:
        said = str(error.orig)
        if SLUG_CONSTRAINT in said:
            raise _taken(slug) from None
        if ACCOUNT_CONSTRAINT in said:
            raise _account_taken() from None
        raise


async def _leave(db: AsyncSession, profile: Profile, old: str) -> None:
    """The shown profile left `old`: a move from there to wherever it goes."""
    statement = insert(SlugMove).values(slug=old, profile_id=profile.id, created_at=clock.now())
    await db.execute(
        statement.on_conflict_do_update(
            index_elements=[SlugMove.slug],
            set_={
                "profile_id": statement.excluded.profile_id,
                "created_at": statement.excluded.created_at,
            },
        )
    )


# --- accounts --------------------------------------------------------------------------------


def _staff_name(person: kernel_people.Person) -> str:
    return person.display_name or person.email


async def accounts(db: AsyncSession) -> list[dict[str, Any]]:
    """Every active account that may edit a profile, by name, with the profile
    it's linked to."""
    editors = await kernel_people.holding(db, EDIT)
    linked = {
        row.user_id: row.id
        for row in await db.execute(
            select(Profile.user_id, Profile.id).where(
                Profile.user_id.in_([each.id for each in editors])
            )
        )
    }
    found = [
        {
            "id": str(each.id),
            "name": _staff_name(each),
            "profile_id": str(linked[each.id]) if each.id in linked else None,
        }
        for each in editors
    ]
    return sorted(found, key=lambda each: (each["name"].casefold(), each["id"]))


async def _accounts_of(
    db: AsyncSession, ids: Iterable[uuid.UUID | None]
) -> dict[uuid.UUID, dict[str, Any]]:
    """Each linked account's name, and whether it may edit a profile."""
    wanted = {each for each in ids if each is not None}
    may = {each.id for each in await kernel_people.holding(db, EDIT, wanted)}
    return {
        each.id: {"id": str(each.id), "name": _staff_name(each), "may_edit": each.id in may}
        for each in (await kernel_people.by_ids(db, wanted)).values()
    }


async def check_account(db: AsyncSession, user_id: uuid.UUID) -> None:
    if not await kernel_people.holding(db, EDIT, [user_id]):
        raise _invalid(
            "user_id",
            "roster.not_a_member_account",
            "A profile is linked to an account that may edit a profile.",
        )


async def check_unlinked(
    db: AsyncSession, user_id: uuid.UUID, profile_id: uuid.UUID | None
) -> None:
    statement = select(Profile.id).where(Profile.user_id == user_id)
    if profile_id is not None:
        statement = statement.where(Profile.id != profile_id)
    if await db.scalar(statement) is not None:
        raise _account_taken()


# --- disciplines -----------------------------------------------------------------------------


async def terms(db: AsyncSession) -> list[dict[str, Any]]:
    """The disciplines, in the order staff set: each term's id, slug, label and position."""
    found = taxonomy.vocabulary(VOCABULARY)
    if found is None:
        return []
    out: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        listed = await taxonomy.listed(db, found, cursor=cursor, limit=MAX_TERMS)
        out.extend(listed["items"])
        cursor = listed["next_cursor"]
        if cursor is None:
            return out


def _no_discipline() -> Problem:
    return _invalid("disciplines", "roster.unknown_discipline", "There's no such discipline.")


async def _check_disciplines(db: AsyncSession, slugs: Sequence[str]) -> list[str]:
    """The ids of the disciplines `slugs`, each once, in the order sent, or
    422: a member never makes one."""
    known = {term["slug"]: str(term["id"]) for term in await terms(db)}
    wanted = list(dict.fromkeys(slugs))
    if any(each not in known for each in wanted):
        raise _no_discipline()
    return [known[each] for each in wanted]


async def _file(
    db: AsyncSession, profile_id: uuid.UUID, slugs: Sequence[str], term_ids: Sequence[str]
) -> None:
    """Tags the profile with exactly `slugs`, the terms `term_ids` that were
    checked. If staff deleted one since, tagging would make it again: 422
    instead, and the caller's transaction rolls back (blog's)."""
    tagged = await taxonomy.tag(db, CONTENT_TYPE, profile_id, VOCABULARY, list(slugs))
    if sorted(str(term.id) for term in tagged) != sorted(term_ids):
        raise _no_discipline()


async def disciplines_of(
    db: AsyncSession, ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[dict[str, str]]]:
    """Each profile's disciplines, in the vocabulary's order."""
    wanted = list(ids)
    found = await taxonomy.terms_for(db, CONTENT_TYPE, wanted)
    order = {term["slug"]: number for number, term in enumerate(await terms(db))} if found else {}
    out: dict[uuid.UUID, list[dict[str, str]]] = {each: [] for each in wanted}
    for ident, held in found.items():
        mine = [each for each in held if each.vocabulary == VOCABULARY]
        mine.sort(key=lambda term: (order.get(term.slug, len(order)), term.slug))
        out[ident] = [{"slug": term.slug, "label": term.label} for term in mine]
    return out


async def counted(db: AsyncSession, *, shown: bool) -> list[dict[str, Any]]:
    """Every discipline with its members, the shown ones or all of them: the
    profiles' ids in one read and their terms in another (portfolio's)."""
    statement = select(Profile.id)
    if shown:
        statement = statement.where(Profile.shown.is_(True))
    held = await disciplines_of(db, list(await db.scalars(statement)))
    counts: dict[str, int] = {}
    for disciplines in held.values():
        for each in disciplines:
            counts[each["slug"]] = counts.get(each["slug"], 0) + 1
    return [{**term, "members": counts.get(term["slug"], 0)} for term in await terms(db)]


async def settings_of(db: AsyncSession) -> Settings:
    """The Collective settings as saved, else their defaults."""
    found = await settings.for_module(db, "roster")
    return found if isinstance(found, Settings) else Settings()


async def shown_disciplines(db: AsyncSession) -> list[dict[str, str]]:
    """The disciplines with a shown member, as the public sees them, in staff's order."""
    return [
        {"slug": each["slug"], "label": each["label"]}
        for each in await counted(db, shown=True)
        if each["members"] > 0
    ]


async def is_discipline(db: AsyncSession, slug: str) -> bool:
    return any(term["slug"] == slug for term in await terms(db))


# --- photos and links ------------------------------------------------------------------------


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
    db: AsyncSession, profiles: Sequence[Profile]
) -> dict[uuid.UUID, media.Picture]:
    return await media.pictures(db, [each.photo_id for each in profiles if each.photo_id])


async def check_photo(db: AsyncSession, photo_id: uuid.UUID) -> None:
    found = await media.picture(db, photo_id)
    if found is None:
        raise _invalid("photo_id", "roster.photo_not_found", "The media library has no such image.")
    if min(found.width, found.height) < MIN_PHOTO:
        raise _invalid(
            "photo_id",
            "roster.photo_too_small",
            f"A photo is at least {MIN_PHOTO} pixels on its shorter side.",
        )


async def place_photo(db: AsyncSession, profile: Profile) -> None:
    """The profile's photo recorded as its use, and any other image it placed let go."""
    if profile.photo_id is None:
        await media.release(db, owner=owner(profile.id))
        return
    await media.use(
        db,
        profile.photo_id,
        owner=owner(profile.id),
        label=profile.name,
        link=f"/admin/roster/{profile.id}",
    )
    await media.release(db, owner=owner(profile.id), keep=[profile.photo_id])


def service_of(url: str) -> str:
    """The service a link's host is, such as "SoundCloud"; "Website" for any other."""
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    parts = host.split(".")
    return SERVICES.get(".".join(parts[-2:]), WEBSITE) if len(parts) >= 2 else WEBSITE


def links_of(profile: Profile) -> list[dict[str, str]]:
    return [{"url": url, "service": service_of(url)} for url in profile.links or []]


def _bad_link(message: str) -> Problem:
    return _invalid("links", "roster.bad_link", message)


def _checked_links(urls: Sequence[str]) -> list[str]:
    """Up to eight https addresses, each once, in order, or 422."""
    if len(urls) > MAX_LINKS:
        raise _bad_link(f"A member has {MAX_LINKS} links at most.")
    out: list[str] = []
    for url in urls:
        if not url:
            continue
        try:
            parts = urlsplit(url)
            host = parts.hostname
            user = parts.username
        except ValueError:  # an unmatched bracket, say (CodeRabbit on #177)
            raise _bad_link("Each link is an address starting https://.") from None
        if (
            len(url) > MAX_LINK
            or parts.scheme.lower() != "https"
            or not host
            or "." not in host
            or user is not None
            or "\\" in url
            or " " in url
        ):
            raise _bad_link("Each link is an address starting https://.")
        if url not in out:
            out.append(url)
    return out


# --- work ------------------------------------------------------------------------------------


class _Off:
    """A thing whose module is off: shown nowhere, and kept until it's removed."""


OFF = _Off()


async def found_work(
    db: AsyncSession, rows: Sequence[tuple[str, uuid.UUID]]
) -> dict[tuple[str, uuid.UUID], refs.Ref | _Off | None]:
    """Each thing through its type's source, each id asked once, in batches
    `refs.find` takes (200 at most; Codex on #177): its Ref, OFF when its
    module is off, or None when it's gone."""
    by_type: dict[str, list[uuid.UUID]] = {}
    for kind, ident in rows:
        by_type.setdefault(kind, [])
        if ident not in by_type[kind]:
            by_type[kind].append(ident)
    out: dict[tuple[str, uuid.UUID], refs.Ref | _Off | None] = {}
    for kind, ids in by_type.items():
        found: dict[uuid.UUID, refs.Ref] = {}
        try:
            for start in range(0, len(ids), refs.MAX_IDS):
                found.update(await refs.find(db, kind, ids[start : start + refs.MAX_IDS]))
        except refs.UnknownType:
            out.update({(kind, each): OFF for each in ids})
            continue
        out.update({(kind, each): found.get(each) for each in ids})
    return out


async def work_rows(
    db: AsyncSession, profile_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[tuple[str, uuid.UUID]]]:
    out: dict[uuid.UUID, list[tuple[str, uuid.UUID]]] = {each: [] for each in profile_ids}
    if not profile_ids:
        return out
    rows = await db.execute(
        select(Work.profile_id, Work.ref_type, Work.ref_id)
        .where(Work.profile_id.in_(list(profile_ids)))
        .order_by(Work.profile_id, Work.position)
    )
    for row in rows:
        out[row.profile_id].append((row.ref_type, row.ref_id))
    return out


def _admin_work(kind: str, ident: uuid.UUID, found: refs.Ref | _Off | None) -> dict[str, Any]:
    if isinstance(found, refs.Ref):
        return {
            "type": kind,
            "id": str(ident),
            "title": found.title,
            "line": found.line,
            "image": found.image,
            "live": found.live,
            "gone": False,
        }
    return {
        "type": kind,
        "id": str(ident),
        "title": "",
        "line": "",
        "image": None,
        "live": False,
        "gone": True,
    }


async def kinds(db: AsyncSession) -> list[dict[str, str]]:
    """The kinds of thing a profile may point at: every module's that's on, but roster's own."""
    return [
        {"type": kind, "label": label}
        for kind, label in (await refs.types(db)).items()
        if kind != CONTENT_TYPE
    ]


async def tabs(
    db: AsyncSession, rows: Sequence[tuple[str, uuid.UUID]], names: Mapping[str, str]
) -> list[dict[str, Any]]:
    """The live things of `rows`, in their order, each under its kind's tab:
    the settings' name for it, else its own label. Kinds given one name share
    a tab; the tabs come in the order of each one's first thing."""
    found = await found_work(db, rows)
    labels = await refs.types(db) if rows else {}
    out: dict[str, list[dict[str, Any]]] = {}
    for kind, ident in rows:
        ref = found.get((kind, ident))
        if not isinstance(ref, refs.Ref) or not ref.live:
            continue
        label = names.get(kind) or labels.get(kind) or kind
        out.setdefault(label, []).append(
            {
                "type": kind,
                "id": str(ident),
                "title": ref.title,
                "line": ref.line,
                "image": ref.image,
                "path": ref.path,
            }
        )
    return [{"label": label, "items": items} for label, items in out.items()]


async def _checked_work(
    db: AsyncSession, sent: Sequence[Mapping[str, str]], kept: Sequence[tuple[str, uuid.UUID]]
) -> list[tuple[str, uuid.UUID]]:
    """The work sent, each thing once, in order. A thing already on the
    profile stays, gone or not, until it's removed; a new one must be a kind
    that's on, and there: 422 otherwise."""
    if len(sent) > MAX_WORK:
        raise _invalid("work", "roster.too_much_work", f"A member's page lists {MAX_WORK} at most.")
    wanted: list[tuple[str, uuid.UUID]] = []
    for each in sent:
        thing = (each["type"], _uuid(each["id"], "work"))
        if thing not in wanted:
            wanted.append(thing)
    new = [thing for thing in wanted if thing not in set(kept)]
    if not new:
        return wanted
    known = {each["type"] for each in await kinds(db)}
    if any(kind not in known for kind, _ in new):
        raise _invalid("work", "roster.unknown_kind", "The site has no such kind of thing.")
    found = await found_work(db, new)
    if any(not isinstance(found.get(thing), refs.Ref) for thing in new):
        raise _invalid("work", "roster.work_not_found", "One of those things isn't on the site.")
    return wanted


async def replace_work(
    db: AsyncSession, profile_id: uuid.UUID, wanted: Sequence[tuple[str, uuid.UUID]]
) -> None:
    await db.execute(delete(Work).where(Work.profile_id == profile_id))
    if wanted:
        await db.execute(
            sa.insert(Work),
            [
                {"profile_id": profile_id, "position": number, "ref_type": kind, "ref_id": ident}
                for number, (kind, ident) in enumerate(wanted)
            ],
        )


#: The source's pages one picker page reads at most, looking past drafts for live things.
PICK_PAGES = 5


async def choices(db: AsyncSession, kind: str, q: str | None, cursor: str | None) -> dict[str, Any]:
    """A page of `kind`'s live things to add, through `kernel.refs.pick`. A
    source answers drafts too, so the picker reads on, a few of its pages at
    most, until it has a page's worth of live things or there are no more
    (Codex on #177); `next_cursor` carries on from there."""
    refused = _invalid("type", "roster.unknown_kind", "The site has no such kind of thing.")
    if kind == CONTENT_TYPE:
        raise refused
    items: list[dict[str, Any]] = []
    for _ in range(PICK_PAGES):
        try:
            page = await refs.pick(db, kind, q, cursor=cursor)
        except refs.UnknownType:
            raise refused from None
        except ValueError:
            raise _invalid(
                "cursor", "kernel.invalid_request", "Not a page of these things."
            ) from None
        items.extend(_admin_work(kind, each.id, each) for each in page["items"] if each.live)
        cursor = page["next_cursor"]
        if cursor is None or len(items) >= refs.PICK_LIMIT:
            break
    return {"items": items, "next_cursor": cursor}


# --- what the site shows ---------------------------------------------------------------------


async def documents(db: AsyncSession, profiles: Sequence[Profile]) -> list[search.Document]:
    """Profiles as site search finds them: each one's name, line, disciplines and bio."""
    held = await disciplines_of(db, [each.id for each in profiles])
    found = []
    for profile in profiles:
        labels = " ".join(each["label"] for each in held.get(profile.id, []))
        body = " ".join(part for part in (profile.line, labels, profile.bio) if part)
        found.append(search.Document(CONTENT_TYPE, profile.id, profile.name, body, path(profile)))
    return found


async def document(db: AsyncSession, profile: Profile) -> search.Document:
    (found,) = await documents(db, [profile])
    return found


async def _indexed(db: AsyncSession, profile: Profile) -> None:
    """Search finds a shown profile, and never a hidden one."""
    if profile.shown:
        await search.index(db, await document(db, profile))
    else:
        await search.remove(db, CONTENT_TYPE, profile.id)


async def shown_at(db: AsyncSession, slug: str) -> Profile | SlugMove | None:
    """The shown profile at `slug`, else the move a shown profile left there, else None."""
    if len(slug) > MAX_SLUG or _SLUG.fullmatch(slug) is None:
        return None
    found: Profile | None = await db.scalar(
        select(Profile).where(Profile.slug == slug, Profile.shown.is_(True))
    )
    if found is not None:
        return found
    move: SlugMove | None = await db.scalar(
        select(SlugMove)
        .join(Profile, Profile.id == SlugMove.profile_id)
        .where(SlugMove.slug == slug, Profile.shown.is_(True), Profile.slug != slug)
    )
    return move


async def moved_to(db: AsyncSession, move: SlugMove) -> str:
    return path(await get(db, move.profile_id))


async def cards(db: AsyncSession, profiles: Sequence[Profile]) -> list[dict[str, Any]]:
    """Profiles as the Collective page shows them, in the order given."""
    pictures = await pictures_of(db, profiles)
    held = await disciplines_of(db, [each.id for each in profiles])
    return [
        {
            "id": str(profile.id),
            "slug": profile.slug,
            "name": profile.name,
            "line": profile.line,
            "badge": profile.badge,
            "disciplines": held.get(profile.id, []),
            "photo": picture_of(pictures.get(profile.photo_id) if profile.photo_id else None),
            "on_ring": profile.on_ring,
            "path": path(profile),
        }
        for profile in profiles
    ]


async def shown_profiles(db: AsyncSession, *, discipline: str | None = None) -> list[Profile]:
    """The shown profiles in order, of one discipline when it's named (404 for one that isn't)."""
    statement = select(Profile).where(Profile.shown.is_(True))
    if discipline is not None:
        if not await is_discipline(db, discipline):
            raise Problem("roster.discipline_not_found", 404, "There's no such discipline.")
        statement = statement.where(
            Profile.id.in_(taxonomy.tagged(CONTENT_TYPE, VOCABULARY, discipline))
        )
    return list(await db.scalars(_ordered(statement).limit(MAX_PROFILES)))


async def member(db: AsyncSession, profile: Profile, names: Mapping[str, str]) -> dict[str, Any]:
    """A shown profile as its page draws it."""
    (card,) = await cards(db, [profile])
    rows = (await work_rows(db, [profile.id]))[profile.id]
    return {
        **card,
        "bio": profile.bio,
        "links": links_of(profile),
        "tabs": await tabs(db, rows, names),
    }


async def shown_in_order(db: AsyncSession, ids: Sequence[uuid.UUID]) -> list[Profile]:
    """The shown profiles of `ids`, in the order given."""
    if not ids:
        return []
    found = {
        each.id: each
        for each in await db.scalars(
            select(Profile).where(Profile.shown.is_(True), Profile.id.in_(list(ids)))
        )
    }
    return [found[each] for each in dict.fromkeys(ids) if each in found]


# --- the admin's reads -----------------------------------------------------------------------


async def full(db: AsyncSession, profiles: Sequence[Profile]) -> list[dict[str, Any]]:
    """Profiles as the admin's list and editor show them, in the order given."""
    pictures = await pictures_of(db, profiles)
    held = await disciplines_of(db, [each.id for each in profiles])
    people = await _accounts_of(db, [each.user_id for each in profiles])
    rows = await work_rows(db, [each.id for each in profiles])
    found = await found_work(db, [thing for each in rows.values() for thing in each])
    out = []
    for profile in profiles:
        out.append(
            {
                "id": str(profile.id),
                "slug": profile.slug,
                "name": profile.name,
                "line": profile.line,
                "disciplines": held.get(profile.id, []),
                "bio": profile.bio,
                "badge": profile.badge,
                "photo_id": str(profile.photo_id) if profile.photo_id else None,
                "picture": picture_of(pictures.get(profile.photo_id) if profile.photo_id else None),
                "links": links_of(profile),
                "work": [
                    _admin_work(kind, ident, found.get((kind, ident)))
                    for kind, ident in rows[profile.id]
                ],
                "account": people.get(profile.user_id) if profile.user_id else None,
                "shown": profile.shown,
                "on_ring": profile.on_ring,
                "position": profile.position,
                "version": profile.version,
                "updated_at": profile.updated_at.isoformat(),
                "path": path(profile) if profile.shown else None,
            }
        )
    return out


async def one(db: AsyncSession, profile: Profile) -> dict[str, Any]:
    (shown,) = await full(db, [profile])
    return shown


async def every(db: AsyncSession, *, mine: uuid.UUID | None) -> dict[str, Any]:
    """Every profile in order, or only `mine`'s (the one linked to them), with
    the notes' counts for staff."""
    statement = select(Profile)
    if mine is not None:
        statement = statement.where(Profile.user_id == mine)
    rows = list(await db.scalars(_ordered(statement).limit(MAX_PROFILES)))
    no_photo = no_words = None
    if mine is None:
        no_photo = int(
            await db.scalar(
                select(func.count()).select_from(Profile).where(Profile.photo_id.is_(None))
            )
            or 0
        )
        no_words = int(
            await db.scalar(
                select(func.count())
                .select_from(Profile)
                .where(or_(func.btrim(Profile.line) == "", func.btrim(Profile.bio) == ""))
            )
            or 0
        )
    return {"items": await full(db, rows), "no_photo": no_photo, "no_words": no_words}


# --- changing --------------------------------------------------------------------------------


async def check_room(db: AsyncSession) -> None:
    """422 when the site holds as many members as it may. One add at a time until
    the caller's transaction ends, so two at the last free place can't both count
    it free (CodeRabbit on #177)."""
    await db.execute(sa.text("SELECT pg_advisory_xact_lock(hashtext('roster.profile.create'))"))
    if (await db.scalar(select(func.count()).select_from(Profile)) or 0) >= MAX_PROFILES:
        raise _invalid(
            "name", "roster.too_many_profiles", f"A site holds {MAX_PROFILES} members at most."
        )


async def create(db: AsyncSession, fields: dict[str, Any], *, by: uuid.UUID) -> Profile:
    """A new profile, hidden, last in the order. Its slug, left out, is made from its name."""
    name: str = fields["name"]
    if fields.get("slug"):
        slug = fields["slug"]
        await _free(db, slug, None)
    else:
        slug = await unique_slug(db, slug_for(name))
    user_id = _uuid(fields["user_id"], "user_id") if fields.get("user_id") else None
    if user_id is not None:
        await check_account(db, user_id)
        await check_unlinked(db, user_id, None)
    await check_room(db)
    last = await db.scalar(select(func.max(Profile.position)))
    now = clock.now()
    profile = Profile(
        id=uuid.uuid4(),
        version=1,
        name=name,
        slug=slug,
        line=fields.get("line") or "",
        bio="",
        badge="",
        photo_id=None,
        links=[],
        user_id=user_id,
        shown=False,
        on_ring=True,
        position=0 if last is None else last + 1,
        created_at=now,
        updated_at=now,
    )
    db.add(profile)
    await _flushed(db, slug)
    # The slug a profile holds is its own, shown or not: a move there ends.
    await db.execute(delete(SlugMove).where(SlugMove.slug == slug))
    await revisions.keep(db, CONTENT_TYPE, profile.id, by=by)
    audit.record(db, "roster.profile.created", actor=by, target=(CONTENT_TYPE, profile.id))
    if user_id is not None:
        audit.record(db, "roster.profile.linked", actor=by, target=(CONTENT_TYPE, profile.id))
    return profile


def _differs(profile: Profile, name: str, value: Any) -> bool:
    if name in _PLAIN:
        return value is not None and getattr(profile, name) != value
    if name == "slug":
        return value is not None and value != profile.slug
    if name == "user_id":
        return (uuid.UUID(value) if value else None) != profile.user_id
    return True


async def change(
    db: AsyncSession,
    profile_id: uuid.UUID,
    version: int,
    fields: dict[str, Any],
    *,
    by: uuid.UUID,
    manages: bool,
    edits: bool,
) -> Profile:
    """Saves the fields sent; 409 `roster.changed` on a stale `version`, with
    the profile now. A field only staff may change, changed by its member, is 403."""
    profile = await get(db, profile_id, lock=True)
    may_change(profile, by=by, manages=manages, edits=edits)
    if version != profile.version:
        raise Problem(
            "roster.changed",
            409,
            "Someone saved this profile since you opened it. Here is how it reads now.",
            extra={"profile": await one(db, profile)},
        )
    if not manages:
        if fields.get("user_id"):
            _uuid(fields["user_id"], "user_id")
        if any(_differs(profile, name, fields[name]) for name in STAFF if name in fields):
            raise _forbidden()
    await revisions.before(db, CONTENT_TYPE, profile.id)
    changed: list[str] = []
    old_slug, old_photo, old_name, was_shown = (
        profile.slug,
        profile.photo_id,
        profile.name,
        profile.shown,
    )
    slug = fields.get("slug") or old_slug  # null leaves it as it is
    if slug != old_slug:
        await _free(db, slug, profile.id)
    term_ids: list[str] | None = None
    if fields.get("disciplines") is not None:
        term_ids = await _check_disciplines(db, fields["disciplines"])
        now_held = (await disciplines_of(db, [profile.id]))[profile.id]
        if sorted(each["slug"] for each in now_held) == sorted(set(fields["disciplines"])):
            term_ids = None  # the ones it has: nothing to file, nothing to audit
    linked: uuid.UUID | bool | None = False  # False: the account isn't changing
    if "user_id" in fields:
        account = _uuid(fields["user_id"], "user_id") if fields["user_id"] else None
        if account != profile.user_id:
            if account is not None:
                await check_account(db, account)
                await check_unlinked(db, account, profile.id)
            linked = account
    if "photo_id" in fields:
        photo = _uuid(fields["photo_id"], "photo_id") if fields["photo_id"] else None
        if photo != old_photo:
            if photo is not None:
                await check_photo(db, photo)
            profile.photo_id = photo
            changed.append("photo_id")
    if fields.get("links") is not None:
        links = _checked_links(fields["links"])
        if links != list(profile.links or []):
            profile.links = links
            changed.append("links")
    work: list[tuple[str, uuid.UUID]] | None = None
    if fields.get("work") is not None:
        kept = (await work_rows(db, [profile.id]))[profile.id]
        work = await _checked_work(db, fields["work"], kept)
        if work == kept:
            work = None
        else:
            changed.append("work")
    for name in _PLAIN:
        value = fields.get(name)
        if value is not None and getattr(profile, name) != value:
            setattr(profile, name, value)
            changed.append(name)
    if slug != old_slug:
        profile.slug = slug
        changed.append("slug")
    if linked is not False:
        profile.user_id = linked if isinstance(linked, uuid.UUID) else None
        changed.append("user_id")
    if term_ids is not None:
        changed.append("disciplines")
    profile.version += 1
    profile.updated_at = clock.now()
    await _flushed(db, slug)
    if slug != old_slug:
        # The slug a profile holds is its own, shown or not: a move there ends;
        # the one it left is a move, while it's shown.
        await db.execute(delete(SlugMove).where(SlugMove.slug == slug))
        if profile.shown:
            await _leave(db, profile, old_slug)
    if term_ids is not None:
        await _file(db, profile.id, list(dict.fromkeys(fields["disciplines"])), term_ids)
    if work is not None:
        await replace_work(db, profile.id, work)
    if profile.photo_id != old_photo or profile.name != old_name:
        await place_photo(db, profile)
    if profile.shown or was_shown:
        await _indexed(db, profile)
    await revisions.keep(db, CONTENT_TYPE, profile.id, by=by)
    target = (CONTENT_TYPE, profile.id)
    audit.record(
        db, "roster.profile.changed", actor=by, target=target, details={"fields": sorted(changed)}
    )
    if profile.shown != was_shown:
        action = "roster.profile.shown" if profile.shown else "roster.profile.hidden"
        audit.record(db, action, actor=by, target=target)
    if linked is not False:
        action = "roster.profile.linked" if linked else "roster.profile.unlinked"
        audit.record(db, action, actor=by, target=target)
    return profile


def _mismatch() -> Problem:
    return _invalid(
        "ids", "roster.order_mismatch", "An order names every member once, and no one else."
    )


async def reorder(db: AsyncSession, ids: Sequence[str], *, by: uuid.UUID) -> list[Profile]:
    """Every profile at its place in `ids`, which names each one once; 422 otherwise."""
    wanted = [_uuid(each, "ids") for each in ids]
    found = {
        each.id: each
        for each in await db.scalars(select(Profile).order_by(Profile.id).with_for_update())
    }
    if len(set(wanted)) != len(wanted) or set(wanted) != set(found):
        raise _mismatch()
    for number, ident in enumerate(wanted):
        found[ident].position = number
    await db.flush()
    audit.record(db, "roster.profile.reordered", actor=by, details={"members": len(wanted)})
    return [found[each] for each in wanted]


async def remove(db: AsyncSession, profile_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """The profile off the site and into the trash for 30 days, with its work, its
    moves, its disciplines and its search document. Its photo stays placed, and
    what others keep about it stays theirs, until it's let go
    (`roster.revisions`), so both are there if the profile comes back."""
    profile = await get(db, profile_id, lock=True)
    slug = profile.slug
    await revisions.trash(db, CONTENT_TYPE, profile_id, by=by)
    await db.delete(profile)
    await db.flush()
    await taxonomy.untag_all(db, CONTENT_TYPE, profile_id)
    await search.remove(db, CONTENT_TYPE, profile_id)
    audit.record(
        db,
        "roster.profile.deleted",
        actor=by,
        target=(CONTENT_TYPE, profile_id),
        details={"slug": slug},
    )
