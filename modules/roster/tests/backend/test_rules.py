"""roster's smaller rules (`dev plans/contracts/roster.md` §2): the bodies'
checks, saves that change nothing, work whose module is off, and the edges
of the reads."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from pydantic import ValidationError
from roster import public, service
from roster.models import Profile
from roster.schemas import NewProfile, ProfileChange, Settings
from roster.server_copy import PAGES
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, refs, server_copy, taxonomy

from ..conftest import make_person, make_role, new_discipline, slug
from .conftest import Things

pytestmark = pytest.mark.db

STAFF = uuid.UUID("00000000-0000-0000-0000-00000000aaaa")


async def _new(db: AsyncSession, **fields: Any) -> Profile:
    profile = await service.create(db, {"name": "J Tone", "slug": slug(), **fields}, by=STAFF)
    await db.commit()
    return profile


async def _save(db: AsyncSession, profile: Profile, fields: dict[str, Any], **who: Any) -> Profile:
    await db.refresh(profile)
    changed = await service.change(
        db,
        profile.id,
        profile.version,
        fields,
        by=who.get("by", STAFF),
        manages=who.get("manages", True),
        edits=True,
    )
    await db.commit()
    return changed


async def _problem(call: Any) -> Problem:
    with pytest.raises(Problem) as raised:
        await call
    return raised.value


# --- the bodies ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("model", "body"),
    [
        (NewProfile, {"name": "   "}),
        (NewProfile, {"name": "Two\nlines"}),
        (ProfileChange, {"version": 1, "name": " "}),
        (ProfileChange, {"version": 1, "bio": "A bell\x07"}),
        (ProfileChange, {"version": 1, "badge": "Solo\twork"}),
        (ProfileChange, {"version": 1, "disciplines": ["d" * 81]}),
        (ProfileChange, {"version": 1, "work": [{"type": "x.y", "id": "z", "extra": 1}]}),
        (Settings, {"tab_names": {"blog.post": "x" * 61}}),
        (Settings, {"title": "   "}),
        (Settings, {"booking_link": "https://"}),
        (Settings, {"booking_link": "https://?x"}),
        (Settings, {"tab_names": {"Blog.Post": "Posts"}}),
        (Settings, {"tab_names": {"blog.post.extra": "Posts"}}),
    ],
)
def test_the_bodies_refuse_what_won_t_do(model: Any, body: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(body)


def test_the_bodies_keep_what_will() -> None:
    change = ProfileChange.model_validate(
        {"version": 1, "bio": "One.\r\n\r\nTwo.", "line": None, "links": None, "work": None}
    )
    assert change.bio == "One.\n\nTwo."
    assert change.line is None
    found = Settings.model_validate({"booking_link": "https://example.test/book", "lead": ""})
    assert found.booking_link == "https://example.test/book"


def test_slugs_fold_accents_and_drop_what_spells_nothing() -> None:
    assert service.slug_for("Ünïcode Señor") == "unicode-senor"
    assert service.slug_for("!!!") == ""


# --- saves that change nothing ---------------------------------------------------------------


async def test_saving_what_a_profile_already_has_changes_nothing_but_its_version(
    db: AsyncSession, things: Things
) -> None:
    discipline = await new_discipline(db)
    first, second = things.add("One"), things.add("Two")
    work = [{"type": things.type, "id": str(each)} for each in (first, second)]
    profile = await _new(db)
    await _save(db, profile, {"disciplines": [discipline], "work": work})
    again = await _save(db, profile, {"disciplines": [discipline], "work": work})
    assert again.version == 3
    # The same things in another order: none of them new, so nothing to look up.
    turned = await _save(db, profile, {"work": list(reversed(work))})
    listed = (await service.one(db, turned))["work"]
    assert [each["title"] for each in listed] == ["Two", "One"]


async def test_a_member_sending_their_own_slug_and_account_unchanged_is_let_through(
    db: AsyncSession,
) -> None:
    member = await make_person(db, "N33kNow", role=await make_role(db, service.EDIT))
    profile = await _new(db, user_id=str(member))
    saved = await _save(
        db,
        profile,
        {"slug": profile.slug, "user_id": str(member), "line": "Producer"},
        by=member,
        manages=False,
    )
    assert saved.line == "Producer"
    bad = await _problem(
        service.change(
            db,
            profile.id,
            saved.version,
            {"user_id": "not-an-id"},
            by=member,
            manages=False,
            edits=True,
        )
    )
    assert (bad.code, bad.status) == ("kernel.invalid_request", 422)
    await db.rollback()


async def test_a_work_id_that_isn_t_one_and_too_much_work_are_422(
    db: AsyncSession, things: Things
) -> None:
    profile = await _new(db)
    ident = profile.id
    bad = await _problem(_save(db, profile, {"work": [{"type": things.type, "id": "nope"}]}))
    assert (bad.code, bad.status) == ("kernel.invalid_request", 422)
    await db.rollback()
    many = [{"type": things.type, "id": str(things.add(f"T{n}"))} for n in range(49)]
    refused = await _problem(
        service.change(db, ident, 1, {"work": many}, by=STAFF, manages=True, edits=True)
    )
    assert (refused.code, refused.status) == ("roster.too_much_work", 422)
    await db.rollback()


# --- work whose module is off, and the reads' edges ------------------------------------------


async def test_work_whose_module_is_off_shows_nowhere_and_stays_until_it_s_removed(
    db: AsyncSession, things: Things, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = await _new(db)
    await _save(
        db, profile, {"shown": True, "work": [{"type": things.type, "id": str(things.add("Off"))}]}
    )
    monkeypatch.setattr(refs, "_sources", {})
    shown = (await service.one(db, profile))["work"]
    assert shown[0]["gone"] is True
    assert (await service.member(db, profile, {}))["tabs"] == []
    refused = await _problem(service.choices(db, things.type, None, None))
    assert refused.code == "roster.unknown_kind"


async def test_without_the_vocabulary_there_are_no_disciplines(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(taxonomy, "_declared", taxonomy.Declared({}, {}))
    assert await service.terms(db) == []


async def test_the_reads_of_nothing_answer_nothing(db: AsyncSession) -> None:
    assert await public.profile_cards(db, []) == []
    assert await service.found_work(db, []) == {}
    base = slug()
    assert await service.unique_slug(db, base, exclude=uuid.uuid4()) == base


async def test_a_long_bio_is_cut_at_a_word_for_the_description(db: AsyncSession) -> None:
    profile = await _new(db)
    await _save(db, profile, {"shown": True, "bio": "word " * 60})
    assert PAGES is not None
    page = await PAGES.page(db, service.path(profile), {"slug": profile.slug})
    assert isinstance(page, server_copy.Page)
    # Cut where a word ends, never inside one.
    assert page.description == " ".join(["word"] * 31) + "…"


# --- review round on #177 --------------------------------------------------------------------


async def test_more_than_200_things_of_one_kind_are_looked_up_in_batches(
    db: AsyncSession, things: Things
) -> None:
    """`kernel.refs.find` takes 200 ids at most: the admin list's lookup across
    every profile's work asks in batches, each id once (Codex on #177)."""
    ids = [things.add(f"Post {n}") for n in range(250)]
    rows = [(things.type, each) for each in ids] + [(things.type, ids[0])]
    found = await service.found_work(db, rows)
    assert len(found) == 250
    assert all(isinstance(each, refs.Ref) for each in found.values())


class _Paged(refs.Source):
    """A kind whose newest edits are drafts: its first page holds no live thing."""

    type = "paged.thing"
    label = "Paged"

    def __init__(self) -> None:
        self.pages = [
            [refs.Ref(uuid.uuid4(), f"Draft {n}", "", None, None, False) for n in range(3)],
            [refs.Ref(uuid.uuid4(), "Live one", "", None, "/live", True)],
        ]

    async def find(self, db: AsyncSession, ids: Any) -> dict[uuid.UUID, refs.Ref]:
        return {}

    async def pick(self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int) -> Any:
        at = int(cursor or 0)
        more = at + 1 < len(self.pages)
        return {"items": self.pages[at], "next_cursor": str(at + 1) if more else None}


async def test_the_picker_reads_on_past_a_page_of_drafts(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A first page of only drafts doesn't say there's nothing live: the picker
    reads on until it has some, or there's no more (Codex on #177)."""
    paged = _Paged()
    monkeypatch.setitem(refs._sources, paged.type, paged)
    page = await service.choices(db, paged.type, None, None)
    assert [each["title"] for each in page["items"]] == ["Live one"]
    assert page["next_cursor"] is None


async def test_a_site_holds_so_many_members_and_no_more(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every list answers every profile, and an order names each, so the site
    has a ceiling: one more than it is 422 (cubic and CodeRabbit on #177)."""
    await _new(db)
    count = await db.scalar(text("SELECT count(*) FROM roster_profile"))
    monkeypatch.setattr(service, "MAX_PROFILES", int(count or 0))
    refused = await _problem(service.create(db, {"name": "One more", "slug": slug()}, by=STAFF))
    assert (refused.code, refused.status) == ("roster.too_many_profiles", 422)
    await db.rollback()


async def test_a_link_that_won_t_parse_is_422_not_an_error(db: AsyncSession) -> None:
    profile = await _new(db)
    refused = await _problem(_save(db, profile, {"links": ["https://["]}))
    assert (refused.code, refused.status) == ("roster.bad_link", 422)
    await db.rollback()


async def test_the_export_holds_the_whole_profile_and_the_page_its_book_link(
    db: AsyncSession, things: Things, monkeypatch: pytest.MonkeyPatch
) -> None:
    from roster import privacy as roster_privacy

    from kernel import privacy

    member = await make_person(db, "Lil' Ma", role=await make_role(db, service.EDIT))
    discipline = await new_discipline(db, "Poetry")
    thing = things.add("Catalyst")
    profile = await _new(db, user_id=str(member))
    await _save(
        db,
        profile,
        {
            "shown": True,
            "disciplines": [discipline],
            "work": [{"type": things.type, "id": str(thing)}],
        },
    )
    (only,) = (
        await roster_privacy.export_user_data(db, privacy.Subject(user_id=member, email="x@x.test"))
    )["profiles"]
    assert only["disciplines"] == ["Poetry"]
    assert only["work"] == [{"type": things.type, "id": str(thing)}]
    assert (only["on_ring"], only["photo_id"]) == (True, None)
    from roster import server_copy as roster_copy

    async def booked(db: AsyncSession) -> Settings:
        return Settings(booking_link="/contact")

    monkeypatch.setattr(roster_copy, "_settings", booked)
    assert PAGES is not None
    page = await PAGES.page(db, service.path(profile), {"slug": profile.slug})
    assert isinstance(page, server_copy.Page)
    assert 'href="/contact"' in str(page.words)
    assert f"Book {profile.name}" in str(page.words)


async def test_two_adds_at_the_limit_make_one_profile(
    database: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The count and the insert are one step: two adds at the last free place
    make one profile and one 422, never one past the limit. Each add holds its
    transaction open after its insert, so they really race (CodeRabbit on #177)."""
    import asyncio

    async with database.sessions() as db:
        count = int(await db.scalar(text("SELECT count(*) FROM roster_profile")) or 0)
    monkeypatch.setattr(service, "MAX_PROFILES", count + 1)
    outcomes: list[str] = []

    async def add(name: str) -> None:
        async with database.sessions() as session:
            try:
                await service.create(session, {"name": name, "slug": slug()}, by=STAFF)
                await asyncio.sleep(0.3)
                await session.commit()
                outcomes.append("added")
            except Problem as problem:
                await session.rollback()
                outcomes.append(problem.code)

    await asyncio.gather(add("First"), add("Second"))
    assert sorted(outcomes) == ["added", "roster.too_many_profiles"]
    async with database.sessions() as db:
        assert await db.scalar(text("SELECT count(*) FROM roster_profile")) == count + 1
