"""A member's versions, and the trash (kernel.revisions, hook 15, decision 0134;
`dev plans/contracts/revisions.md`).

**A version** is what the editor saves: the name, the address, what they do, the
disciplines by their terms' ids (staff may rename them), the bio, the badge, the
photo, the links, the work, the account and the homepage ring. Whether the page
is shown is never in it, nor is its place in the order.

**Brought back,** what can't come leaves the profile as it is now there, and is
named: an address another member took, a photo or a discipline deleted since, a
thing of their work that's gone, an account that may not edit a profile any
more or is somebody else's now. A member brings back versions of their own
profile, and what only staff change (decision 0076) stays as it is.

**Out of the trash,** a profile is hidden, with its id and its old place. The
addresses that led to it lead to it again. A name in the credits linked to it
never stopped being: `roster.profile.deleted` says a profile is gone only once
it's let go, and its photo is free then too.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Any, ClassVar

from media import public as media
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, events, refs, revisions, taxonomy
from kernel import people as kernel_people
from roster import service
from roster.events import ProfileDeleted
from roster.models import Profile, SlugMove

#: What only staff change, as a sentence names it when a member's version leaves it out.
STAFFS = {
    "name": "the name",
    "slug": "the address",
    "badge": "the badge",
    "user_id": "the account",
    "on_ring": "their place on the homepage ring",
}


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _count(number: int, one: str, more: str) -> list[str]:
    """The words for `number` of something that couldn't come."""
    if number == 0:
        return []
    return [one if number == 1 else f"{number} {more}"]


async def _filed(db: AsyncSession, profile_id: uuid.UUID) -> list[str]:
    """The ids of the disciplines the profile has now, in an order that only
    changes with them."""
    terms = (await taxonomy.terms_for(db, service.CONTENT_TYPE, [profile_id]))[profile_id]
    return sorted(str(each.id) for each in terms if each.vocabulary == service.VOCABULARY)


async def _disciplines(db: AsyncSession, term_ids: list[str]) -> list[str]:
    """The slugs those disciplines have now, without those deleted since."""
    found = await taxonomy.by_ids(db, [uuid.UUID(each) for each in term_ids])
    return [each.slug for each in found.values() if each.vocabulary == service.VOCABULARY]


async def _allowed(check: Any) -> bool:
    """Whether one of the save's own checks lets the value through."""
    try:
        await check
    except Problem:
        return False
    return True


async def _values(db: AsyncSession, profile: Profile) -> dict[str, Any]:
    """What the editor saves, as the profile has it now."""
    work = (await service.work_rows(db, [profile.id]))[profile.id]
    return {
        "name": profile.name,
        "slug": profile.slug,
        "line": profile.line,
        "disciplines": await _filed(db, profile.id),
        "bio": profile.bio,
        "badge": profile.badge,
        "photo_id": str(profile.photo_id) if profile.photo_id else None,
        "links": list(profile.links or []),
        "work": [{"type": kind, "id": str(ident)} for kind, ident in work],
        "user_id": str(profile.user_id) if profile.user_id else None,
        "on_ring": profile.on_ring,
    }


class Profiles(revisions.Source):
    type = service.CONTENT_TYPE
    label = "Member"
    edit = service.MANAGE
    delete = service.MANAGE
    edit_own = service.EDIT
    link = "/admin/roster/{id}"
    labels: ClassVar[Mapping[str, str]] = {
        "photo_id": "Photo",
        "name": "Name",
        "slug": "Address",
        "line": "What they do",
        "disciplines": "Disciplines",
        "bio": "Bio",
        "badge": "Badge",
        "work": "On this page",
        "user_id": "Account",
        "on_ring": "Show on the homepage ring",
        "links": "Links",
    }
    people = ("user_id",)

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        profile = await db.get(Profile, id)
        if profile is None:
            return None
        return revisions.Fields(
            title=profile.name,
            live=profile.shown,
            values=await _values(db, profile),
            aside={
                "version": profile.version,
                "position": profile.position,
                "created_at": _when(profile.created_at),
                "moves": list(
                    await db.scalars(
                        select(SlugMove.slug)
                        .where(SlugMove.profile_id == id)
                        .order_by(SlugMove.created_at, SlugMove.slug)
                    )
                ),
            },
            owner=profile.user_id,
            saved_at=profile.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        found = {"slug": f"{service.PREFIX}{values['slug']}"} if values.get("slug") else {}
        if values.get("photo_id"):
            photo = uuid.UUID(values["photo_id"])
            found["photo_id"] = (await media.names(db, [photo])).get(photo, "A deleted picture")
        if values.get("disciplines"):
            ids = [uuid.UUID(each) for each in values["disciplines"]]
            terms = await taxonomy.by_ids(db, ids)
            found["disciplines"] = "\n".join(
                sorted(
                    terms[each].label if each in terms else "A deleted discipline" for each in ids
                )
            )
        if values.get("work"):
            rows = [(each["type"], uuid.UUID(each["id"])) for each in values["work"]]
            there = await service.found_work(db, rows)
            found["work"] = "\n".join(
                ref.title if isinstance(ref := there[row], refs.Ref) else "Something that's gone"
                for row in rows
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
        profile = await service.get(db, id, lock=True)
        manages = await kernel_people.can(db, by, service.MANAGE)
        kept, left = dict(values), []
        if not manages:
            now = await _values(db, profile)
            left += [words for name, words in STAFFS.items() if kept[name] != now[name]]
            for name in STAFFS:
                del kept[name]
        else:
            if kept["slug"] != profile.slug and await service.taken_by(db, kept["slug"], id):
                left.append(f"the address {service.PREFIX}{kept.pop('slug')}")
            account = uuid.UUID(kept["user_id"]) if kept["user_id"] else None
            if account not in (None, profile.user_id) and not (
                await _allowed(service.check_account(db, account))
                and await _allowed(service.check_unlinked(db, account, id))
            ):
                left.append("the account")
                del kept["user_id"]
        photo = uuid.UUID(kept["photo_id"]) if kept["photo_id"] else None
        if photo not in (None, profile.photo_id) and not await _allowed(
            service.check_photo(db, photo)
        ):
            left.append("the photo")
            del kept["photo_id"]
        wanted = kept["disciplines"]
        kept["disciplines"] = await _disciplines(db, wanted)
        left += _count(len(wanted) - len(kept["disciplines"]), "a discipline", "disciplines")
        kept["work"], gone = await self._work(db, id, kept["work"])
        left += _count(gone, "something from their page", "things from their page")
        saved = await service.change(
            db,
            id,
            version,
            kept,
            by=by,
            manages=manages,
            edits=await kernel_people.can(db, by, service.EDIT),
        )
        return revisions.Restored(saved.version, left)

    async def _work(
        self, db: AsyncSession, id: uuid.UUID, wanted: list[dict[str, str]]
    ) -> tuple[list[dict[str, str]], int]:
        """The version's work that a save would take: what's on the profile now,
        gone or not, and what's there to add. And how many it wouldn't."""
        held = set((await service.work_rows(db, [id]))[id])
        rows = [(each["type"], uuid.UUID(each["id"])) for each in wanted]
        there = await service.found_work(db, [row for row in rows if row not in held])
        takes = [
            {"type": kind, "id": str(ident)}
            for kind, ident in rows
            if (kind, ident) in held or isinstance(there.get((kind, ident)), refs.Ref)
        ]
        return takes, len(rows) - len(takes)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside, left = fields.values, fields.aside, []
        await service.check_room(db)
        slug = await service.unique_slug(db, values["slug"], moved=True)
        if slug != values["slug"]:
            left.append(f"the address {service.PREFIX}{values['slug']}")
        account = uuid.UUID(values["user_id"]) if values.get("user_id") else None
        if account is not None and not (
            await kernel_people.by_ids(db, [account])
            and await _allowed(service.check_unlinked(db, account, None))
        ):
            left.append("the account")
            account = None
        photo = uuid.UUID(values["photo_id"]) if values.get("photo_id") else None
        if photo is not None and await media.picture(db, photo) is None:
            left.append("the photo")
            photo = None
        wanted = values.get("disciplines") or []
        disciplines = await _disciplines(db, wanted)
        left += _count(len(wanted) - len(disciplines), "a discipline", "disciplines")
        profile = Profile(
            id=id,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            name=values["name"],
            slug=slug,
            line=values.get("line", ""),
            bio=values.get("bio", ""),
            badge=values.get("badge", ""),
            photo_id=photo,
            links=list(values.get("links") or []),
            user_id=account,
            shown=False,
            on_ring=values.get("on_ring", True),
            position=aside.get("position", 0),
            created_at=datetime.fromisoformat(aside["created_at"]),
            updated_at=clock.now(),
        )
        db.add(profile)
        await db.flush()
        await taxonomy.tag(db, service.CONTENT_TYPE, id, service.VOCABULARY, disciplines)
        # A thing gone since stays on the list, as it does on a profile that wasn't deleted.
        await service.replace_work(
            db, id, [(each["type"], uuid.UUID(each["id"])) for each in values.get("work") or []]
        )
        await service.place_photo(db, profile)
        await _lead_here_again(db, id, aside.get("moves") or [])
        return revisions.Restored(profile.version, left)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        await media.release(db, owner=service.owner(id))
        await events.emit(db, "roster.profile.deleted", ProfileDeleted(id=id))


async def _lead_here_again(db: AsyncSession, profile_id: uuid.UUID, moves: list[str]) -> None:
    """The addresses that led to the profile, but those a member has or left since."""
    taken = set(await db.scalars(select(Profile.slug).where(Profile.slug.in_(moves))))
    for slug in moves:
        if slug not in taken:
            await db.execute(
                insert(SlugMove)
                .values(slug=slug, profile_id=profile_id, created_at=clock.now())
                .on_conflict_do_nothing()
            )


REVISIONS: tuple[revisions.Source, ...] = (Profiles(),)
