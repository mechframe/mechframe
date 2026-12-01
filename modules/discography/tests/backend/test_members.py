"""A credited name linked to a member (0.1.8, `dev plans/contracts/
discography-link-it.md` §2, §7): the link and its states, the public pages'
paths and the server copy's links, the listener that lets a deleted member go,
a site's seed's `link_member`, and the member search. The members are made-up
`roster.profile` things in `kernel.refs`: nothing here imports roster."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace
from types import SimpleNamespace
from typing import Any

import pytest
from discography import events as discography_events
from discography import public, service
from discography.models import Person, Release, Track
from discography.schemas import PersonChange
from discography.server_copy import PAGES
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, Problem, clock, refs, server_copy
from kernel import events as kernel_events

from ..conftest import slug

pytestmark = pytest.mark.db
LINK = "https://soundcloud.com/petrodestroys/catalyst"
PICTURE = "https://files.music.test/petro.jpg"


@dataclass
class Members(refs.Source):
    """Members, in memory: `add` one, `hide` it or `drop` it."""

    type: str = "roster.profile"
    label: str = "Members"
    items: dict[uuid.UUID, refs.Ref] = field(default_factory=dict)
    asked: list[Any] = field(default_factory=list)

    def add(self, name: str = "petroTHAdestroyer", *, shown: bool = True) -> uuid.UUID:
        ident = uuid.uuid4()
        path = f"/collective/m-{ident.hex[:8]}" if shown else None
        self.items[ident] = refs.Ref(ident, name, "MC and producer", PICTURE, path, shown)
        return ident

    def hide(self, ident: uuid.UUID) -> None:
        self.items[ident] = replace(self.items[ident], live=False, path=None)

    def drop(self, ident: uuid.UUID) -> None:
        del self.items[ident]

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        self.asked.append(("find", sorted(ids)))
        return {each: self.items[each] for each in ids if each in self.items}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        self.asked.append(("pick", q, cursor, limit))
        found = [each for each in self.items.values() if not q or q.lower() in each.title.lower()]
        if cursor is not None and not cursor.isdecimal():
            raise ValueError(f"{cursor!r} isn't a page of these members.")
        start = int(cursor) if cursor else 0
        end = start + limit
        return {"items": found[start:end], "next_cursor": str(end) if end < len(found) else None}


class Switches:
    """Whether roster is on: it is until a test turns it off."""

    def __init__(self) -> None:
        self.off = False

    async def on(self, db: AsyncSession, *, fresh: bool = False) -> frozenset[str]:
        return frozenset() if self.off else frozenset({"roster"})


@dataclass
class Collective:
    members: Members
    switches: Switches


@pytest.fixture
def collective() -> Iterator[Collective]:
    found = Collective(Members(), Switches())
    refs.install({"roster.profile": found.members}, found.switches)
    yield found
    refs.install({}, None)


def _name(stem: str = "petro") -> str:
    """A name no other test credits."""
    return f"{stem} {uuid.uuid4().hex[:8]}"


async def _live(
    db: AsyncSession, *names: str, on_track: str | None = None
) -> tuple[Release, Track]:
    """A live release crediting `names`, with one linked track crediting `on_track`."""
    role = str((await service.every_role(db))[0]["id"])
    release = await service.create_release(db, {"title": "Catalyst", "slug": slug()}, by=None)
    await db.commit()
    await service.change_release(
        db,
        release.id,
        release.version,
        {"credits": [{"role_id": role, "name": each} for each in names]},
        by=None,
    )
    track = await service.create_track(db, release.id, "Gather Around", LINK, by=None)
    if on_track:
        await service.change_track(
            db,
            track.id,
            track.version,
            {"credits": [{"role_id": role, "name": on_track}]},
            by=None,
        )
    await service.publish(db, release.id, None, by=None)
    await db.commit()
    return release, track


async def _person(db: AsyncSession, name: str) -> Person:
    found = await db.scalar(select(Person).where(func.lower(Person.name) == name.lower()))
    assert found is not None
    await db.refresh(found)
    return found


async def _held(db: AsyncSession, name: str) -> tuple[str, uuid.UUID | None, int]:
    person = await _person(db, name)
    return person.profile, person.roster_profile_id, person.version


async def _row(db: AsyncSession, name: str) -> dict[str, Any]:
    [row] = [each for each in (await service.every_person(db))["items"] if each["name"] == name]
    return row


async def _link(db: AsyncSession, name: str, member: uuid.UUID) -> None:
    person = await _person(db, name)
    await service.change_person(db, person.id, person.version, {"member_id": str(member)}, by=None)
    await db.commit()


async def _refused(db: AsyncSession, name: str, fields: dict[str, Any], version: int) -> Problem:
    person = await _person(db, name)
    ident = person.id
    with pytest.raises(Problem) as refused:
        await service.change_person(db, ident, version, fields, by=None)
    await db.rollback()
    return refused.value


# --- the link --------------------------------------------------------------------------------


async def test_a_name_links_to_a_member_relinks_and_unlinks(
    db: AsyncSession, collective: Collective
) -> None:
    name = _name()
    await _live(db, name)
    first = collective.members.add("petroTHAdestroyer")
    second = collective.members.add("J Tone")

    await _link(db, name, first)
    assert await _held(db, name) == ("member", first, 2)
    row = await _row(db, name)
    assert row["member"] == {
        "id": str(first),
        "name": "petroTHAdestroyer",
        "line": "MC and producer",
        "image": PICTURE,
        "state": "shown",
    }
    assert (await service.every_person(db))["members_on"] is True

    await _link(db, name, second)
    assert await _held(db, name) == ("member", second, 3)

    person = await _person(db, name)
    await service.change_person(db, person.id, 3, {"profile": "not_member"}, by=None)
    await db.commit()
    assert await _held(db, name) == ("not_member", None, 4)
    assert (await _row(db, name))["member"] is None


async def test_two_names_may_link_to_one_member(db: AsyncSession, collective: Collective) -> None:
    first, second = _name("petro"), _name("petroDESTROYS")
    await _live(db, first, second)
    member = collective.members.add()
    await _link(db, first, member)
    await _link(db, second, member)
    assert (await _held(db, first))[1] == (await _held(db, second))[1] == member


async def test_a_link_is_refused_off_unknown_or_stale(
    db: AsyncSession, collective: Collective
) -> None:
    name = _name()
    await _live(db, name)
    member = collective.members.add()

    unknown = await _refused(db, name, {"member_id": str(uuid.uuid4())}, 1)
    assert (unknown.status, unknown.code) == (422, "discography.member_not_found")
    stale = await _refused(db, name, {"member_id": str(member)}, 7)
    assert (stale.status, stale.code) == (409, "discography.changed")
    collective.switches.off = True
    off = await _refused(db, name, {"member_id": str(member)}, 1)
    assert (off.status, off.code) == (422, "discography.members_off")
    assert await _held(db, name) == ("unlinked", None, 1)


def test_a_save_takes_a_profile_or_a_member_never_both_and_never_member_by_itself() -> None:
    member = str(uuid.uuid4())
    assert PersonChange(version=1, member_id=member).member_id == member
    with pytest.raises(ValidationError):
        PersonChange(version=1, profile="collective", member_id=member)
    with pytest.raises(ValidationError):
        PersonChange.model_validate({"version": 1, "profile": "member"})


async def test_the_board_says_whether_a_linked_member_is_shown_hidden_gone_or_off(
    db: AsyncSession, collective: Collective
) -> None:
    name = _name()
    await _live(db, name)
    member = collective.members.add(shown=False)
    await _link(db, name, member)  # a hidden member may be linked, before they show

    assert (await _row(db, name))["member"]["state"] == "hidden"
    collective.members.drop(member)
    assert (await _row(db, name))["member"] == {
        "id": str(member),
        "name": None,
        "line": "",
        "image": None,
        "state": "gone",
    }
    collective.switches.off = True
    board = await service.every_person(db)
    assert board["members_on"] is False
    row = await _row(db, name)
    assert (row["profile"], row["member"]) == ("member", None)
    assert row["roster_profile_id"] == str(member)  # kept for when the module is back


# --- the public pages and the server copy ----------------------------------------------------


async def test_a_credit_carries_the_members_page_only_while_theyre_shown(
    db: AsyncSession, collective: Collective
) -> None:
    linked, other, featured = _name("petro"), _name("Rob"), _name("J Tone")
    release, track = await _live(db, linked, other, on_track=featured)
    member = collective.members.add()
    await _link(db, linked, member)
    await _link(db, featured, member)
    path = collective.members.items[member].path

    collective.members.asked.clear()
    shown = await public.release(db, release.slug)
    assert shown is not None
    said = shown.model_dump()["credits"]
    assert [(each["name"], each["path"]) for each in said] == [(linked, path), (other, None)]
    assert collective.members.asked == [("find", [member])]  # one read for the page
    on_track = await public.track(db, release.slug, track.slug)
    assert on_track is not None
    assert [each["path"] for each in on_track.model_dump()["credits"]] == [path]

    async def paths() -> list[str | None]:
        again = await public.release(db, release.slug)
        assert again is not None
        return [each["path"] for each in again.model_dump()["credits"]]

    collective.members.hide(member)
    assert await paths() == [None, None]
    collective.members.drop(member)
    assert await paths() == [None, None]
    collective.switches.off = True
    assert await paths() == [None, None]


async def test_a_page_with_no_linked_name_asks_nothing_of_the_members(
    db: AsyncSession, collective: Collective
) -> None:
    release, _ = await _live(db, _name("Rob"))
    collective.members.asked.clear()
    assert await public.release(db, release.slug) is not None
    assert collective.members.asked == []


async def test_the_server_copy_links_a_shown_members_name(
    db: AsyncSession, collective: Collective
) -> None:
    linked, featured = _name("petro"), _name("J Tone")
    release, track = await _live(db, linked, on_track=featured)
    member = collective.members.add()
    await _link(db, linked, member)
    await _link(db, featured, member)
    path = collective.members.items[member].path

    async def words(of_track: bool = False) -> str:
        at = service.track_path(release, track) if of_track else service.release_path(release)
        params = {"release": release.slug, **({"track": track.slug} if of_track else {})}
        page = await PAGES.page(db, at, params)  # type: ignore[union-attr]
        assert isinstance(page, server_copy.Page)
        return str(page.words)

    assert f'<a href="{path}">{linked}</a>' in await words()
    assert f'<a href="{path}">{featured}</a>' in await words(of_track=True)
    collective.members.hide(member)
    said = await words()
    assert linked in said
    assert "/collective/" not in said


# --- a deleted member ------------------------------------------------------------------------


async def test_a_deleted_members_names_go_back_to_not_linked(
    db: AsyncSession, database: Database, collective: Collective
) -> None:
    first, second, kept = _name("petro"), _name("petroDESTROYS"), _name("J Tone")
    await _live(db, first, second, kept)
    gone, stays = collective.members.add(), collective.members.add("J Tone")
    for name, member in ((first, gone), (second, gone), (kept, stays)):
        await _link(db, name, member)

    ctx = SimpleNamespace(sessions=database.sessions)
    heard = kernel_events.Event(
        uuid.uuid4(), "roster.profile.deleted", 1, clock.now(), {"id": str(gone)}
    )
    await discography_events._forget_member(ctx, heard)  # type: ignore[arg-type]
    await discography_events._forget_member(ctx, heard)  # type: ignore[arg-type]

    assert await _held(db, first) == ("unlinked", None, 3)
    assert await _held(db, second) == ("unlinked", None, 3)
    assert await _held(db, kept) == ("member", stays, 2)


def test_discography_says_it_listens_for_a_deleted_member() -> None:
    assert discography_events.FORGET.event == "roster.profile.deleted"
    assert discography_events.FORGET.name == "discography.forget_member"


# --- a site's seed ---------------------------------------------------------------------------


async def test_link_member_links_a_name_once_and_never_over_staffs_choice(
    db: AsyncSession, collective: Collective
) -> None:
    name, settled = _name("petro"), _name("Rob")
    await _live(db, name, settled)
    member, other = collective.members.add(), collective.members.add("J Tone")
    person = await _person(db, settled)
    await service.change_person(db, person.id, 1, {"profile": "not_member"}, by=None)
    await db.commit()

    assert await public.link_member(db, name.upper(), member) is True
    await db.rollback()  # it leaves the commit to its caller
    assert await _held(db, name) == ("unlinked", None, 1)

    assert await public.link_member(db, name.upper(), member) is True
    await db.commit()
    assert await _held(db, name) == ("member", member, 2)
    assert await public.link_member(db, name, other) is False
    assert await public.link_member(db, settled, member) is False
    assert await public.link_member(db, _name("Nobody"), member) is False
    await db.commit()
    assert await _held(db, name) == ("member", member, 2)
    assert await _held(db, settled) == ("not_member", None, 2)


async def test_link_member_does_nothing_for_no_such_member_or_with_members_off(
    db: AsyncSession, collective: Collective
) -> None:
    name = _name()
    await _live(db, name)
    assert await public.link_member(db, name, uuid.uuid4()) is False
    member = collective.members.add()
    collective.switches.off = True
    assert await public.link_member(db, name, member) is False
    await db.commit()
    assert await _held(db, name) == ("unlinked", None, 1)


# --- the member search -----------------------------------------------------------------------


async def test_the_member_search_answers_the_pickers_page_hidden_members_too(
    db: AsyncSession, collective: Collective
) -> None:
    petro = collective.members.add("petroTHAdestroyer")
    tone = collective.members.add("J Tone", shown=False)
    page = await service.member_choices(db, None, None)
    assert [(each["id"], each["name"], each["shown"]) for each in page["items"]] == [
        (str(petro), "petroTHAdestroyer", True),
        (str(tone), "J Tone", False),
    ]
    assert page["items"][0]["image"] == PICTURE
    assert page["next_cursor"] is None

    named = await service.member_choices(db, "tone", None)
    assert [each["id"] for each in named["items"]] == [str(tone)]
    await service.member_choices(db, "tone", "0")
    assert collective.members.asked[-1] == ("pick", "tone", "0", refs.PICK_LIMIT)


async def test_the_member_search_refuses_a_bad_page_and_members_off(
    db: AsyncSession, collective: Collective
) -> None:
    with pytest.raises(Problem) as bad:
        await service.member_choices(db, None, "not-a-page")
    assert (bad.value.status, bad.value.code) == (422, "kernel.invalid_request")
    collective.switches.off = True
    with pytest.raises(Problem) as off:
        await service.member_choices(db, None, None)
    assert (off.value.status, off.value.code) == (422, "discography.members_off")
