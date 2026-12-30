"""A member's versions and the trash (`roster.revisions`, hook 15, decision
0134): a version brought back whole and what stays when it can't come, a
member's hold on their own profile, and a deleted profile back as it was, hidden."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from roster import service
from roster.models import Profile, SlugMove
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, revisions, taxonomy
from kernel.models import Revision, Trash

from ..conftest import STAFF, make_image, make_person, make_role, new_discipline, slug
from .conftest import Things

pytestmark = pytest.mark.db

TYPE = service.CONTENT_TYPE


@pytest.fixture
def later(monkeypatch: pytest.MonkeyPatch) -> Any:
    """`later(minutes)`: the clock that much on, past the ten minutes that make
    one person's saves one version."""
    ahead = timedelta(0)
    real = clock.now

    def move(minutes: float) -> None:
        nonlocal ahead
        ahead += timedelta(minutes=minutes)

    monkeypatch.setattr(clock, "now", lambda: real() + ahead)
    return move


async def _editor(db: AsyncSession) -> uuid.UUID:
    return await make_person(db, "Ana Editor", role="editor")


async def _member(db: AsyncSession, name: str = "petro") -> uuid.UUID:
    return await make_person(db, name, role=await make_role(db, service.EDIT))


async def _new(db: AsyncSession, **fields: Any) -> Profile:
    profile = await service.create(db, {"name": "J Tone", "slug": slug(), **fields}, by=STAFF)
    await db.commit()
    return profile


async def _save(
    db: AsyncSession, profile: Profile, by: uuid.UUID, *, manages: bool = True, **fields: Any
) -> Profile:
    saved = await service.change(
        db, profile.id, profile.version, fields, by=by, manages=manages, edits=True
    )
    await db.commit()
    return saved


async def _version(db: AsyncSession, profile_id: uuid.UUID, number: int) -> uuid.UUID:
    found = await db.scalar(
        select(Revision.id).where(
            Revision.type == TYPE, Revision.thing_id == profile_id, Revision.number == number
        )
    )
    assert found is not None
    return found


async def _bring_back(
    db: AsyncSession, by: uuid.UUID, profile_id: uuid.UUID, number: int
) -> tuple[Profile, list[str]]:
    now = await service.get(db, profile_id)
    restored = await revisions.bring_back(
        db, by, await _version(db, profile_id, number), version=now.version
    )
    await db.commit()
    profile = await service.get(db, profile_id)
    assert restored.version == profile.version
    return profile, list(restored.left_out)


async def _delete(db: AsyncSession, by: uuid.UUID, profile_id: uuid.UUID) -> uuid.UUID:
    """Deletes the profile, and gives its row in the trash."""
    await service.remove(db, profile_id, by=by)
    await db.commit()
    found = await db.scalar(
        select(Trash.id).where(Trash.type == TYPE, Trash.thing_id == profile_id)
    )
    assert found is not None
    return found


async def _restore(
    db: AsyncSession, by: uuid.UUID, trash_id: uuid.UUID
) -> tuple[Profile, list[str]]:
    row, _, restored = await revisions.restore(db, by, trash_id)
    await db.commit()
    return await service.get(db, row.thing_id), list(restored.left_out)


async def _uses(db: AsyncSession, profile_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        await db.scalars(
            text("SELECT image_id FROM media_use WHERE owner = :owner"),
            {"owner": service.owner(profile_id)},
        )
    )


async def _drop_term(db: AsyncSession, term_slug: str) -> None:
    term = next(each for each in await service.terms(db) if each["slug"] == term_slug)
    await taxonomy.remove(db, uuid.UUID(term["id"]), actor=STAFF)
    await db.commit()


# --- a version -------------------------------------------------------------------------------


async def test_a_version_shows_what_changed_and_comes_back_whole(
    db: AsyncSession, later: Any, things: Things
) -> None:
    ana, petro = await _editor(db), await _member(db)
    poet, dj = await new_discipline(db, "Poets"), await new_discipline(db, "DJs")
    photo = await make_image(db)
    song = {"type": things.type, "id": str(things.add("Catalyst"))}
    profile = await _new(db)
    was = {
        "line": "MC",
        "bio": "Writes at night.",
        "badge": "Solo work",
        "disciplines": [poet],
        "photo_id": str(photo),
        "links": ["https://soundcloud.com/jtone"],
        "work": [song],
        "shown": True,
    }
    profile = await _save(db, profile, STAFF, **was)
    old = profile.slug
    later(11)
    new = slug()
    await _save(
        db,
        profile,
        ana,
        name="J. Tone",
        slug=new,
        line="MC and producer",
        bio="",
        badge="",
        disciplines=[dj, poet],
        photo_id=None,
        links=[],
        work=[{"type": things.type, "id": str(things.add("Embers"))}, song],
        user_id=str(petro),
        on_ring=False,
    )
    first = 2  # the first is the profile as it was made, hidden: showing it is a version of its own
    _, changes, live = await revisions.shown(db, ana, await _version(db, profile.id, first))
    assert live
    assert [(each.label, each.then, each.now) for each in changes] == [
        ("Photo", "A member (photo.png)", ""),
        ("Name", "J Tone", "J. Tone"),
        ("Address", f"/collective/{old}", f"/collective/{new}"),
        ("What they do", "MC", "MC and producer"),
        ("Disciplines", "Poets", "DJs\nPoets"),
        ("Bio", "Writes at night.", ""),
        ("Badge", "Solo work", ""),
        ("On this page", "Catalyst", "Embers\nCatalyst"),
        ("Account", "", "petro"),
        ("Show on the homepage ring", "On", "Off"),
        ("Links", "https://soundcloud.com/jtone", ""),
    ]
    back, left = await _bring_back(db, ana, profile.id, first)
    assert left == []
    shown = await service.one(db, back)
    assert {key: shown[key] for key in ("name", "slug", "line", "bio", "badge", "photo_id")} == {
        "name": "J Tone",
        "slug": old,
        "line": "MC",
        "bio": "Writes at night.",
        "badge": "Solo work",
        "photo_id": str(photo),
    }
    assert [each["slug"] for each in shown["disciplines"]] == [poet]
    assert [each["title"] for each in shown["work"]] == ["Catalyst"]
    assert (back.links, back.user_id, back.on_ring) == (was["links"], None, True)
    assert back.shown, "a version never hides a member, nor shows one"
    assert await db.get(SlugMove, new) is not None, "shown, so the newer address leads here"


async def test_what_cant_come_stays_as_it_is_and_is_named(
    db: AsyncSession, later: Any, things: Things
) -> None:
    ana, petro = await _editor(db), await _member(db)
    kept_term, gone_term, gone_too = [await new_discipline(db) for _ in range(3)]
    photo = await make_image(db)
    stays, goes = things.add("Catalyst"), things.add("Embers")
    profile = await _new(db, user_id=str(petro))
    profile = await _save(
        db,
        profile,
        STAFF,
        disciplines=[kept_term, gone_term, gone_too],
        photo_id=str(photo),
        work=[{"type": things.type, "id": str(each)} for each in (goes, stays)],
        bio="Before.",
    )
    old = profile.slug
    later(11)
    now = slug()
    profile = await _save(
        db, profile, ana, slug=now, disciplines=[], photo_id=None, work=[], user_id=None, bio=""
    )
    await _new(db, slug=old, user_id=str(petro))
    await _drop_term(db, gone_term)
    await _drop_term(db, gone_too)
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": photo})
    await db.commit()
    del things.held[goes]

    _, changes, _ = await revisions.shown(db, ana, await _version(db, profile.id, 1))
    then = {each.label: each.then for each in changes}
    assert then["Photo"] == "A deleted picture"
    assert then["Disciplines"].count("A deleted discipline") == 2
    assert then["On this page"] == "Something that's gone\nCatalyst"
    back, left = await _bring_back(db, ana, profile.id, 1)
    assert left == [
        f"the address /collective/{old}",
        "the account",
        "the photo",
        "2 disciplines",
        "something from their page",
    ]
    assert (back.bio, back.slug, back.user_id, back.photo_id) == ("Before.", now, None, None)
    shown = await service.one(db, back)
    assert [each["slug"] for each in shown["disciplines"]] == [kept_term]
    assert [each["title"] for each in shown["work"]] == ["Catalyst"]


async def test_a_member_brings_back_their_own_words_and_leaves_what_only_staff_change(
    db: AsyncSession, later: Any
) -> None:
    ana, petro, other = await _editor(db), await _member(db), await _member(db, "Lil' Ma")
    profile = await _new(db, name="Petro", user_id=str(petro))
    profile = await _save(db, profile, petro, manages=False, bio="Mine, before.")
    later(11)
    now = slug()
    profile = await _save(
        db, profile, ana, name="petro", slug=now, badge="Solo work", on_ring=False, bio="Staff's."
    )
    version = await _version(db, profile.id, 2)
    back, left = await _bring_back(db, petro, profile.id, 2)
    assert left == [
        "the name",
        "the address",
        "the badge",
        "their place on the homepage ring",
    ]
    assert (back.bio, back.name, back.slug, back.badge, back.on_ring, back.user_id) == (
        "Mine, before.",
        "petro",
        now,
        "Solo work",
        False,
        petro,
    )
    for ask in (
        revisions.shown(db, other, version),
        revisions.bring_back(db, other, version, version=back.version),
    ):
        with pytest.raises(Problem) as refused:
            await ask
        assert refused.value.status == 403


# --- the trash -------------------------------------------------------------------------------


async def test_a_deleted_profile_comes_back_as_it_was_hidden(
    db: AsyncSession, things: Things, said: list[tuple[str, Any]]
) -> None:
    ana, petro = await _editor(db), await _member(db)
    term, photo = await new_discipline(db), await make_image(db)
    goes = things.add("Embers")
    profile = await _new(db, name="Petro", user_id=str(petro))
    old = profile.slug
    profile = await _save(db, profile, ana, shown=True, bio="Paints.", badge="Solo work")
    profile = await _save(
        db,
        profile,
        ana,
        slug=slug(),
        disciplines=[term],
        photo_id=str(photo),
        links=["https://petro.test/"],
        work=[{"type": things.type, "id": str(each)} for each in (things.add("Catalyst"), goes)],
    )
    was = await service.one(db, profile)
    trashed = await _delete(db, ana, profile.id)
    assert await service.shown_at(db, was["slug"]) is None
    assert await service.shown_at(db, old) is None
    assert await _uses(db, profile.id) == [photo], "the library keeps the photo meanwhile"
    del things.held[goes]

    back, left = await _restore(db, ana, trashed)
    assert left == []
    now = await service.one(db, back)
    moved = {"shown", "version", "updated_at", "path", "work"}
    assert {key: now[key] for key in now if key not in moved} == {
        key: was[key] for key in was if key not in moved
    }
    assert (now["shown"], now["path"], now["version"]) == (False, None, was["version"] + 1)
    # A thing gone meanwhile stays listed for staff to take off, as on any profile.
    assert [(each["title"], each["gone"]) for each in now["work"]] == [
        ("Catalyst", False),
        ("", True),
    ]
    assert await _uses(db, back.id) == [photo]
    move = await db.get(SlugMove, old)
    assert move is not None
    assert move.profile_id == back.id
    assert said == [], "nobody was told to let go of it"


async def test_a_restored_profile_takes_the_next_address_and_goes_without_what_left(
    db: AsyncSession,
) -> None:
    ana, petro = await _editor(db), await _member(db)
    term, photo = await new_discipline(db), await make_image(db)
    profile = await _new(db, user_id=str(petro))
    old = profile.slug
    profile = await _save(db, profile, ana, disciplines=[term], photo_id=str(photo))
    trashed = await _delete(db, ana, profile.id)
    # Another member takes the address and leaves it: it leads to them now.
    other = await _new(db, slug=old, user_id=str(petro))
    other = await _save(db, other, ana, shown=True)
    await _save(db, other, ana, slug=slug())
    await _drop_term(db, term)
    await db.execute(text("DELETE FROM media_use WHERE image_id = :id"), {"id": photo})
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": photo})
    await db.commit()
    back, left = await _restore(db, ana, trashed)
    assert back.slug == f"{old}-2"
    assert left == [f"the address /collective/{old}", "the account", "the photo", "a discipline"]
    assert (back.user_id, back.photo_id) == (None, None)


async def test_a_full_roster_keeps_the_profile_in_the_trash(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana = await _editor(db)
    profile = await _new(db)
    trashed = await _delete(db, ana, profile.id)
    held = await db.scalar(select(func.count()).select_from(Profile)) or 0
    monkeypatch.setattr(service, "MAX_PROFILES", held)
    with pytest.raises(Problem) as refused:
        await revisions.restore(db, ana, trashed)
    assert refused.value.code == "roster.too_many_profiles"
    await db.rollback()
    assert await db.scalar(select(Trash.id).where(Trash.id == trashed)) == trashed


async def test_let_go_the_photo_is_free_and_others_are_told(
    db: AsyncSession, said: list[tuple[str, Any]]
) -> None:
    ana = await _editor(db)
    profile = await _save(db, await _new(db), ana, photo_id=str(await make_image(db)))
    trashed = await _delete(db, ana, profile.id)
    assert said == []
    await revisions.delete_forever(db, ana, trashed)
    await db.commit()
    assert await _uses(db, profile.id) == []
    assert [(name, payload.id) for name, payload in said] == [
        ("roster.profile.deleted", profile.id)
    ]


async def test_an_erased_member_is_in_no_version_and_not_in_the_trash(db: AsyncSession) -> None:
    ana, petro, other = await _editor(db), await _member(db), await _member(db, "Lil' Ma")
    page = await _new(db, name="Petro", user_id=str(petro))
    gone = await _new(db, user_id=str(other))
    trashed = await _delete(db, ana, gone.id)
    for person in (petro, other):
        await revisions.forget_person(db, person)
    await db.commit()
    kept = list(await db.scalars(select(Revision).where(Revision.thing_id.in_([page.id, gone.id]))))
    assert kept == []
    assert await db.scalar(select(Trash.id).where(Trash.id == trashed)) is None
    assert (await service.get(db, page.id)).name == "Petro", "their page is the collective's"
