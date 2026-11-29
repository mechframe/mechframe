"""roster's rules on the database (`dev plans/contracts/roster.md` §2, §3,
§7): who may change a profile (decision 0076), each refusal, saves that
cross, disciplines, photos, links, work, accounts, the order, moves, search
and deleting."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import pytest
from roster import service
from roster.models import Profile, SlugMove, Work
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem
from kernel.models import SearchDocument

from ..conftest import make_image, make_person, make_role, new_discipline, slug
from .conftest import Things

pytestmark = pytest.mark.db

EDIT, MANAGE = service.EDIT, service.MANAGE
STAFF = uuid.UUID("00000000-0000-0000-0000-00000000aaaa")


async def _member(db: AsyncSession, name: str = "J Tone") -> uuid.UUID:
    """Someone whose role holds `edit` alone, as a site's artist role does."""
    return await make_person(db, name, role=await make_role(db, EDIT))


async def _new(db: AsyncSession, **fields: Any) -> Profile:
    profile = await service.create(db, {"name": "J Tone", "slug": slug(), **fields}, by=STAFF)
    await db.commit()
    return profile


async def _save(
    db: AsyncSession,
    profile: Profile,
    fields: dict[str, Any],
    *,
    by: uuid.UUID = STAFF,
    manages: bool = True,
    edits: bool = True,
) -> Profile:
    await db.refresh(profile)
    changed = await service.change(
        db, profile.id, profile.version, fields, by=by, manages=manages, edits=edits
    )
    await db.commit()
    return changed


async def _shown(db: AsyncSession, **fields: Any) -> Profile:
    profile = await _new(db, **fields)
    return await _save(db, profile, {"shown": True})


async def _problem(call: Any) -> Problem:
    with pytest.raises(Problem) as raised:
        await call
    return raised.value


# --- adding ----------------------------------------------------------------------------------


async def test_a_new_profile_is_hidden_last_in_the_order_with_a_slug_from_its_name(
    db: AsyncSession,
) -> None:
    name = f"Lil' Ma {uuid.uuid4().hex[:6]}"
    first = await _new(db, name=name, slug=None, line="Poet")
    second = await _new(db, name=name, slug=None)
    assert first.slug == service.slug_for(name)
    assert first.slug.startswith("lil-ma-")
    assert second.slug == f"{first.slug}-2"
    assert (first.shown, first.on_ring, first.line) == (False, True, "Poet")
    assert second.position == first.position + 1


async def test_a_taken_slug_is_409_on_adding_and_on_saving(db: AsyncSession) -> None:
    taken = (await _new(db)).slug
    again = await _problem(service.create(db, {"name": "Another", "slug": taken}, by=STAFF))
    assert (again.code, again.status) == ("roster.slug_taken", 409)
    await db.rollback()
    other = await _new(db)
    moved = await _problem(_save(db, other, {"slug": taken}))
    assert (moved.code, moved.status) == ("roster.slug_taken", 409)
    await db.rollback()


# --- who may ---------------------------------------------------------------------------------


async def test_a_member_changes_their_own_photo_line_bio_links_work_and_disciplines(
    db: AsyncSession, things: Things
) -> None:
    member = await _member(db)
    profile = await _new(db, user_id=str(member))
    photo = await make_image(db)
    discipline = await new_discipline(db, "Poetry")
    thing = things.add("Catalyst")
    saved = await _save(
        db,
        profile,
        {
            "photo_id": str(photo),
            "line": "MC and producer",
            "bio": "In my own words.\n\nTwo paragraphs.",
            "links": ["https://soundcloud.com/j-tone"],
            "work": [{"type": things.type, "id": str(thing)}],
            "disciplines": [discipline],
        },
        by=member,
        manages=False,
    )
    shown = await service.one(db, saved)
    assert (shown["line"], shown["photo_id"], shown["version"]) == (
        "MC and producer",
        str(photo),
        2,
    )
    assert shown["links"] == [{"url": "https://soundcloud.com/j-tone", "service": "SoundCloud"}]
    assert [each["title"] for each in shown["work"]] == ["Catalyst"]
    assert [each["slug"] for each in shown["disciplines"]] == [discipline]


@pytest.mark.parametrize(
    "fields",
    [{"name": "New name"}, {"shown": True}, {"badge": "Solo work"}, {"on_ring": False}],
)
async def test_a_member_may_not_change_what_only_staff_change(
    db: AsyncSession, fields: dict[str, Any]
) -> None:
    member = await _member(db)
    profile = await _new(db, user_id=str(member))
    refused = await _problem(_save(db, profile, fields, by=member, manages=False))
    assert (refused.code, refused.status) == ("kernel.forbidden", 403)
    await db.rollback()


async def test_a_member_sending_a_staff_field_unchanged_is_let_through(db: AsyncSession) -> None:
    member = await _member(db)
    profile = await _new(db, user_id=str(member), name="Moya Brown")
    saved = await _save(
        db, profile, {"name": "Moya Brown", "line": "Singer"}, by=member, manages=False
    )
    assert (saved.name, saved.line) == ("Moya Brown", "Singer")


async def test_no_one_but_staff_and_the_profile_s_own_member_changes_it(db: AsyncSession) -> None:
    member = await _member(db)
    stranger = await _member(db, "Someone else")
    profile = await _new(db, user_id=str(member))
    refused = await _problem(_save(db, profile, {"line": "Theirs"}, by=stranger, manages=False))
    assert refused.code == "kernel.forbidden"
    await db.rollback()
    # Their own, without `edit` any more: no hold on it.
    lost = await _problem(
        _save(db, profile, {"line": "Mine"}, by=member, manages=False, edits=False)
    )
    assert lost.code == "kernel.forbidden"
    await db.rollback()


async def test_a_stale_version_is_409_with_the_profile_now(db: AsyncSession) -> None:
    profile = await _new(db)
    await _save(db, profile, {"line": "First"})
    stale = await _problem(
        service.change(db, profile.id, 1, {"line": "Second"}, by=STAFF, manages=True, edits=True)
    )
    assert (stale.code, stale.status) == ("roster.changed", 409)
    assert stale.extra["profile"]["line"] == "First"
    await db.rollback()


async def test_two_saves_of_one_profile_make_one_version(database: Any) -> None:
    """The row is locked as it's read: two saves sent with the same version
    make one change and one 409, never two changes. Each save is held after
    its lock until both have been sent, so they really race (a mutant without
    the lock lets both through)."""
    async with database.sessions() as db:
        profile = await _new(db)
    outcomes: list[str] = []

    async def save(line: str) -> None:
        async with database.sessions() as session:
            try:
                await service.change(
                    session, profile.id, 1, {"line": line}, by=STAFF, manages=True, edits=True
                )
                await asyncio.sleep(0.2)
                await session.commit()
                outcomes.append("saved")
            except Problem as problem:
                await session.rollback()
                outcomes.append(problem.code)

    await asyncio.gather(save("One"), save("Two"))
    assert sorted(outcomes) == ["roster.changed", "saved"]
    async with database.sessions() as db:
        assert await db.scalar(select(Profile.version).where(Profile.id == profile.id)) == 2


# --- photos and links ------------------------------------------------------------------------


async def test_a_photo_must_be_in_the_library_and_600_pixels_on_its_shorter_side(
    db: AsyncSession,
) -> None:
    profile = await _new(db)
    missing = await _problem(_save(db, profile, {"photo_id": str(uuid.uuid4())}))
    assert (missing.code, missing.status) == ("roster.photo_not_found", 422)
    await db.rollback()
    small = await make_image(db, width=1200, height=599)
    refused = await _problem(_save(db, profile, {"photo_id": str(small)}))
    assert (refused.code, refused.status) == ("roster.photo_too_small", 422)
    await db.rollback()
    square = await make_image(db, width=600, height=600)
    assert (await _save(db, profile, {"photo_id": str(square)})).photo_id == square


async def test_a_photo_s_use_is_recorded_and_let_go(db: AsyncSession) -> None:
    profile = await _new(db)
    first, second = await make_image(db), await make_image(db)
    owner = service.owner(profile.id)

    async def uses() -> list[uuid.UUID]:
        rows = await db.execute(
            text("SELECT image_id FROM media_use WHERE owner = :owner"), {"owner": owner}
        )
        return [row.image_id for row in rows]

    await _save(db, profile, {"photo_id": str(first)})
    assert await uses() == [first]
    await _save(db, profile, {"photo_id": str(second)})
    assert await uses() == [second]
    await _save(db, profile, {"photo_id": None})
    assert await uses() == []


@pytest.mark.parametrize(
    "links",
    [
        ["http://soundcloud.com/j-tone"],
        ["javascript:alert(1)"],
        ["https://user@soundcloud.com/j-tone"],
        ["https://localhost/x"],
        [f"https://example.com/{each}" for each in range(9)],
        [f"https://example.com/{'a' * 500}"],
    ],
)
async def test_links_are_up_to_eight_https_addresses(db: AsyncSession, links: list[str]) -> None:
    profile = await _new(db)
    refused = await _problem(_save(db, profile, {"links": links}))
    assert (refused.code, refused.status) == ("roster.bad_link", 422)
    await db.rollback()


async def test_each_link_is_named_by_its_host_once_in_order(db: AsyncSession) -> None:
    profile = await _new(db)
    sent = [
        "https://www.instagram.com/jtone",
        "https://open.spotify.com/artist/1",
        "https://jtone.bandcamp.com",
        "https://youtu.be/abc",
        "https://www.instagram.com/jtone",
        "https://jtone.example",
    ]
    saved = await _save(db, profile, {"links": sent})
    assert [each["service"] for each in service.links_of(saved)] == [
        "Instagram",
        "Spotify",
        "Bandcamp",
        "YouTube",
        "Website",
    ]


# --- disciplines -----------------------------------------------------------------------------


async def test_disciplines_tag_a_profile_and_filter_the_shown_members(db: AsyncSession) -> None:
    poetry = await new_discipline(db, "Poetry", position=1)
    music = await new_discipline(db, "Music", position=0)
    tagged = await _shown(db)
    await _save(db, tagged, {"disciplines": [poetry, music, poetry]})
    hidden = await _new(db)
    await _save(db, hidden, {"disciplines": [poetry]})
    (card,) = await service.cards(db, [tagged])
    assert [each["slug"] for each in card["disciplines"]] == [music, poetry]
    found = await service.shown_profiles(db, discipline=poetry)
    assert [each.id for each in found] == [tagged.id]
    shown = {each["slug"]: each for each in await service.shown_disciplines(db)}
    assert poetry in shown
    assert music in shown
    counted = {each["slug"]: each["members"] for each in await service.counted(db, shown=False)}
    assert counted[poetry] == 2


async def test_an_unknown_discipline_is_422_to_save_and_404_to_filter(db: AsyncSession) -> None:
    profile = await _new(db)
    refused = await _problem(_save(db, profile, {"disciplines": ["no-such-thing"]}))
    assert (refused.code, refused.status) == ("roster.unknown_discipline", 422)
    await db.rollback()
    missing = await _problem(service.shown_profiles(db, discipline="no-such-thing"))
    assert (missing.code, missing.status) == ("roster.discipline_not_found", 404)


async def test_a_discipline_with_only_hidden_members_isn_t_offered(db: AsyncSession) -> None:
    lonely = await new_discipline(db, "Lonely")
    hidden = await _new(db)
    await _save(db, hidden, {"disciplines": [lonely]})
    assert lonely not in {each["slug"] for each in await service.shown_disciplines(db)}


# --- work ------------------------------------------------------------------------------------


async def test_a_member_s_page_lists_only_live_work_under_its_tab_names(
    db: AsyncSession, things: Things, others: Things
) -> None:
    album = things.add("Catalyst", line="Album, 2026")
    draft = things.add("Unreleased", live=False)
    piece = others.add("Sunburst")
    single = things.add("Hook It Up")
    profile = await _shown(db)
    work = [
        {"type": kind.type, "id": str(each)}
        for kind, each in ((things, album), (others, piece), (things, draft), (things, single))
    ]
    await _save(db, profile, {"work": work})
    names = {things.type: "Music"}
    shown = await service.member(db, profile, names)
    assert [(tab["label"], [each["title"] for each in tab["items"]]) for tab in shown["tabs"]] == [
        ("Music", ["Catalyst", "Hook It Up"]),
        ("Others", ["Sunburst"]),
    ]
    # Kinds given one name share a tab.
    shared = await service.member(db, profile, {things.type: "Work", others.type: "Work"})
    assert [tab["label"] for tab in shared["tabs"]] == ["Work"]
    assert len(shared["tabs"][0]["items"]) == 3


async def test_new_work_must_be_a_kind_that_s_on_and_there(
    db: AsyncSession, things: Things
) -> None:
    profile = await _new(db)
    ident = profile.id
    unknown = await _problem(
        _save(db, profile, {"work": [{"type": "nothing.here", "id": str(uuid.uuid4())}]})
    )
    assert (unknown.code, unknown.status) == ("roster.unknown_kind", 422)
    await db.rollback()
    itself = await _problem(
        _save(db, profile, {"work": [{"type": service.CONTENT_TYPE, "id": str(ident)}]})
    )
    assert itself.code == "roster.unknown_kind"
    await db.rollback()
    gone = await _problem(
        _save(db, profile, {"work": [{"type": things.type, "id": str(uuid.uuid4())}]})
    )
    assert (gone.code, gone.status) == ("roster.work_not_found", 422)
    await db.rollback()


async def test_a_thing_already_on_the_page_stays_when_it_s_gone_until_it_s_removed(
    db: AsyncSession, things: Things
) -> None:
    kept, new = things.add("Catalyst"), things.add("New single")
    profile = await _new(db)
    await _save(db, profile, {"work": [{"type": things.type, "id": str(kept)}]})
    del things.held[kept]
    both = [{"type": things.type, "id": str(each)} for each in (kept, new)]
    saved = await _save(db, profile, {"work": both})
    listed = (await service.one(db, saved))["work"]
    assert [(each["title"], each["gone"]) for each in listed] == [("", True), ("New single", False)]
    rows = await db.scalar(
        select(func.count()).select_from(Work).where(Work.profile_id == profile.id)
    )
    assert rows == 2


async def test_the_picker_gives_only_live_things_and_never_roster_s_own(
    db: AsyncSession, things: Things
) -> None:
    things.add("Live one")
    things.add("Draft one", live=False)
    page = await service.choices(db, things.type, None, None)
    assert [each["title"] for each in page["items"]] == ["Live one"]
    refused = await _problem(service.choices(db, service.CONTENT_TYPE, None, None))
    assert refused.code == "roster.unknown_kind"
    bad = await _problem(service.choices(db, things.type, None, "not-a-cursor"))
    assert (bad.code, bad.status) == ("kernel.invalid_request", 422)
    assert service.CONTENT_TYPE not in {each["type"] for each in await service.kinds(db)}


# --- accounts --------------------------------------------------------------------------------


async def test_a_profile_links_to_one_account_that_may_edit_a_profile(db: AsyncSession) -> None:
    member = await _member(db, "N33kNow")
    plain = await make_person(db, "A fan")
    first = await _new(db, user_id=str(member))
    first_id = first.id
    refused = await _problem(_save(db, await _new(db), {"user_id": str(plain)}))
    assert (refused.code, refused.status) == ("roster.not_a_member_account", 422)
    await db.rollback()
    taken = await _problem(_save(db, await _new(db), {"user_id": str(member)}))
    assert (taken.code, taken.status) == ("roster.account_taken", 409)
    await db.rollback()
    first = await service.get(db, first_id)
    account = (await service.one(db, first))["account"]
    assert account == {"id": str(member), "name": "N33kNow", "may_edit": True}
    listed = {each["id"]: each for each in await service.accounts(db)}
    assert listed[str(member)]["profile_id"] == str(first_id)
    assert str(plain) not in listed
    unlinked = await _save(db, first, {"user_id": None})
    assert unlinked.user_id is None


async def test_a_suspended_account_isn_t_offered(db: AsyncSession) -> None:
    role = await make_role(db, EDIT)
    away = await make_person(db, "Away", role=role, status="suspended")
    assert str(away) not in {each["id"] for each in await service.accounts(db)}


async def test_the_admin_list_is_every_profile_for_staff_and_your_own_for_a_member(
    db: AsyncSession,
) -> None:
    member = await _member(db)
    mine = await _new(db, user_id=str(member))
    await _new(db)
    everyone = await service.every(db, mine=None)
    assert {mine.id} < {uuid.UUID(each["id"]) for each in everyone["items"]}
    assert everyone["no_photo"] is not None
    assert everyone["no_photo"] >= 2
    own = await service.every(db, mine=member)
    assert [each["id"] for each in own["items"]] == [str(mine.id)]
    assert (own["no_photo"], own["no_words"]) == (None, None)


# --- the order -------------------------------------------------------------------------------


async def test_an_order_names_every_profile_once(db: AsyncSession) -> None:
    first, second = await _new(db), await _new(db)
    ids = [str(each) for each in await db.scalars(select(Profile.id).order_by(Profile.position))]
    ids.remove(str(second.id))
    ids.insert(0, str(second.id))
    found = await service.reorder(db, ids, by=STAFF)
    await db.commit()
    assert found[0].id == second.id
    assert found[0].position == 0
    assert await db.scalar(select(Profile.position).where(Profile.id == first.id)) > 0
    short = await _problem(service.reorder(db, ids[1:], by=STAFF))
    assert (short.code, short.status) == ("roster.order_mismatch", 422)
    await db.rollback()
    twice = await _problem(service.reorder(db, [*ids, ids[0]], by=STAFF))
    assert twice.code == "roster.order_mismatch"
    await db.rollback()


# --- addresses and search --------------------------------------------------------------------


async def test_a_shown_profile_s_old_slug_moves_to_its_new_one(db: AsyncSession) -> None:
    profile = await _shown(db)
    old = profile.slug
    renamed = await _save(db, profile, {"slug": slug()})
    move = await service.shown_at(db, old)
    assert isinstance(move, SlugMove)
    assert await service.moved_to(db, move) == service.path(renamed)
    # A profile that takes the slug ends the move.
    taker = await _new(db, slug=old)
    assert await db.scalar(select(SlugMove).where(SlugMove.slug == old)) is None
    assert await service.shown_at(db, old) is None  # the taker is hidden
    await _save(db, taker, {"shown": True})
    assert isinstance(await service.shown_at(db, old), Profile)


async def test_a_hidden_profile_has_no_page_and_no_search_document(db: AsyncSession) -> None:
    profile = await _new(db, name=f"Seeker {uuid.uuid4().hex[:6]}")

    async def documents() -> int:
        return int(
            await db.scalar(
                select(func.count())
                .select_from(SearchDocument)
                .where(SearchDocument.content_id == profile.id)
            )
            or 0
        )

    assert await service.shown_at(db, profile.slug) is None
    assert await documents() == 0
    await _save(db, profile, {"shown": True})
    assert await documents() == 1
    await _save(db, profile, {"shown": False})
    assert await documents() == 0
    assert await service.shown_at(db, "Not A Slug!") is None


async def test_deleting_a_profile_takes_its_work_moves_terms_photo_and_document(
    db: AsyncSession, things: Things, said: list[tuple[str, Any]]
) -> None:
    discipline = await new_discipline(db)
    profile = await _shown(db)
    old = profile.slug
    await _save(
        db,
        profile,
        {
            "slug": slug(),
            "photo_id": str(await make_image(db)),
            "disciplines": [discipline],
            "work": [{"type": things.type, "id": str(things.add("Catalyst"))}],
        },
    )
    await service.remove(db, profile.id, by=STAFF)
    await db.commit()
    assert await db.get(Profile, profile.id) is None
    assert await db.scalar(select(SlugMove).where(SlugMove.slug == old)) is None
    for count in (
        "SELECT count(*) FROM roster_work WHERE profile_id = :id",
        "SELECT count(*) FROM kernel_term_link WHERE content_id = :id",
        "SELECT count(*) FROM kernel_search_document WHERE content_id = :id",
    ):
        assert await db.scalar(text(count), {"id": profile.id}) == 0, count
    uses = await db.scalar(
        text("SELECT count(*) FROM media_use WHERE owner = :owner"),
        {"owner": service.owner(profile.id)},
    )
    assert uses == 0
    assert [(name, payload.id) for name, payload in said] == [
        ("roster.profile.deleted", profile.id)
    ]
    missing = await _problem(service.get(db, profile.id))
    assert (missing.code, missing.status) == ("roster.profile_not_found", 404)
