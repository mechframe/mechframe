"""An episode's versions and the trash (`episodes.revisions`, hook 15, decision
0134): a version brought back whole and what stays when it can't come, what an
episode is about among them, and a deleted episode back as it was, a draft."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from episodes import service
from episodes.models import Episode
from episodes.options import Options
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, revisions
from kernel.models import Revision, Trash

from ..conftest import make_image, make_person, make_role, slug
from .conftest import Pantry

pytestmark = pytest.mark.db

TYPE = service.CONTENT_TYPE
FIRST = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
SECOND = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"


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
    return await make_person(db, "Ana Editor", role=await make_role(db, service.MANAGE))


def _dish(ident: uuid.UUID) -> dict[str, str]:
    return {"type": "pantry.dish", "id": str(ident)}


async def _new(db: AsyncSession, by: uuid.UUID, **fields: Any) -> Episode:
    sent = {"title": "Banana bread", "slug": slug(), "video_url": FIRST, "date": "2026-11-02"}
    episode = await service.create(db, {**sent, **fields}, by=by)
    await db.commit()
    return episode


async def _save(db: AsyncSession, episode: Episode, by: uuid.UUID, **fields: Any) -> Episode:
    saved = await service.change(db, episode.id, episode.version, fields, by=by)
    await db.commit()
    return saved


async def _version(db: AsyncSession, episode_id: uuid.UUID, number: int) -> uuid.UUID:
    found = await db.scalar(
        select(Revision.id).where(
            Revision.type == TYPE, Revision.thing_id == episode_id, Revision.number == number
        )
    )
    assert found is not None
    return found


async def _bring_back(
    db: AsyncSession, by: uuid.UUID, episode_id: uuid.UUID, number: int
) -> tuple[Episode, list[str]]:
    now = await service.get(db, episode_id)
    restored = await revisions.bring_back(
        db, by, await _version(db, episode_id, number), version=now.version
    )
    await db.commit()
    episode = await service.get(db, episode_id)
    assert restored.version == episode.version
    return episode, list(restored.left_out)


async def _delete(db: AsyncSession, by: uuid.UUID, episode_id: uuid.UUID) -> uuid.UUID:
    """Deletes the episode, and gives its row in the trash."""
    await service.remove(db, episode_id, by=by)
    await db.commit()
    found = await db.scalar(
        select(Trash.id).where(Trash.type == TYPE, Trash.thing_id == episode_id)
    )
    assert found is not None
    return found


async def _restore(
    db: AsyncSession, by: uuid.UUID, trash_id: uuid.UUID
) -> tuple[Episode, list[str]]:
    row, _, restored = await revisions.restore(db, by, trash_id)
    await db.commit()
    return await service.get(db, row.thing_id), list(restored.left_out)


async def _uses(db: AsyncSession, episode_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        await db.scalars(
            text("SELECT image_id FROM media_use WHERE owner = :owner"),
            {"owner": service.owner(episode_id)},
        )
    )


async def _lose(db: AsyncSession, image: uuid.UUID) -> None:
    await db.execute(text("DELETE FROM media_use WHERE image_id = :id"), {"id": image})
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": image})
    await db.commit()


# --- a version -------------------------------------------------------------------------------


async def test_a_version_shows_what_changed_and_comes_back_whole(
    db: AsyncSession, later: Any, pantry: Pantry
) -> None:
    ana = await _editor(db)
    bread, pie = pantry.dishes.add("Banana bread"), pantry.dishes.add("Pie", live=False)
    picture = await make_image(db)
    episode = await _new(db, ana, summary="One bowl.", about=_dish(bread), image_id=str(picture))
    old, new = episode.slug, slug()
    later(11)
    image = await make_image(db, "A pie")
    await _save(
        db,
        episode,
        ana,
        title="Pie",
        slug=new,
        video_url="https://youtu.be/aqz-KE-bpKQ",
        date="2026-12-14",
        summary="",
        about=_dish(pie),
        image_id=str(image),
    )
    _, changes, _ = await revisions.shown(db, ana, await _version(db, episode.id, 1))
    assert [(each.label, each.then, each.now) for each in changes] == [
        ("YouTube link", FIRST, SECOND),
        ("Title", "Banana bread", "Pie"),
        ("Date", "November 2, 2026", "December 14, 2026"),
        ("Summary", "One bowl.", ""),
        ("About", "Banana bread", "Pie"),
        ("Picture", "A slice on a plate (episode.png)", "A pie (episode.png)"),
        ("Address", f"/episodes/{old}", f"/episodes/{new}"),
    ]
    back, left = await _bring_back(db, ana, episode.id, 1)
    assert left == []
    assert (back.title, back.slug, back.video_id, back.date.isoformat(), back.summary) == (
        "Banana bread",
        old,
        "dQw4w9WgXcQ",
        "2026-11-02",
        "One bowl.",
    )
    assert (service.thing_of(back), back.image_id) == (("pantry.dish", bread), picture)
    assert await _uses(db, episode.id) == [picture]


async def test_what_cant_come_stays_as_it_is_and_is_named(
    db: AsyncSession, later: Any, pantry: Pantry
) -> None:
    ana = await _editor(db)
    bread, pie = pantry.dishes.add("Banana bread"), pantry.dishes.add("Pie")
    first, image, now = await make_image(db), await make_image(db), slug()
    episode = await _new(db, ana, about=_dish(bread), image_id=str(first))
    old = episode.slug
    later(11)
    await _save(db, episode, ana, title="Pie", slug=now, about=_dish(pie), image_id=str(image))
    await _new(db, ana, slug=old)
    del pantry.dishes.rows[bread]
    await _lose(db, first)

    _, changes, _ = await revisions.shown(db, ana, await _version(db, episode.id, 1))
    then = {each.label: each.then for each in changes}
    assert (then["About"], then["Picture"]) == (
        "Something that's been deleted",
        "A deleted picture",
    )
    back, left = await _bring_back(db, ana, episode.id, 1)
    assert left == [f"the address /episodes/{old}", "what it's about", "the picture"]
    assert (back.title, back.slug, service.thing_of(back), back.image_id) == (
        "Banana bread",
        now,
        ("pantry.dish", pie),
        image,
    )


async def test_an_episode_isnt_about_what_its_site_no_longer_offers(
    db: AsyncSession, later: Any, pantry: Pantry, site_options: Any
) -> None:
    """The thing's module off, then on with its type no longer named by the
    site's code: a save couldn't choose it, so a version doesn't bring it."""
    ana = await _editor(db)
    bread, jar = pantry.dishes.add("Banana bread"), pantry.jars.add("Honey")
    episode = await _new(db, ana, about=_dish(bread))
    later(11)
    await _save(db, episode, ana, about={"type": "pantry.jar", "id": str(jar)})
    pantry.off()
    _, changes, _ = await revisions.shown(db, ana, await _version(db, episode.id, 1))
    assert [each.then for each in changes] == ["Something from a feature that's off"]
    back, left = await _bring_back(db, ana, episode.id, 1)
    assert (service.thing_of(back), left) == (("pantry.jar", jar), ["what it's about"])

    pantry.switches.now.add("pantry")
    site_options(Options(about=("pantry.jar",)))
    back, left = await _bring_back(db, ana, episode.id, 1)
    assert (service.thing_of(back), left) == (("pantry.jar", jar), ["what it's about"])


async def test_what_its_about_now_stays_though_its_gone(
    db: AsyncSession, later: Any, pantry: Pantry
) -> None:
    """As a save does: the words of before come back, and nothing is said of
    a thing that was the same then as now."""
    ana, bread = await _editor(db), pantry.dishes.add("Banana bread")
    episode = await _new(db, ana, about=_dish(bread))
    later(11)
    await _save(db, episode, ana, title="Pie")
    del pantry.dishes.rows[bread]
    back, left = await _bring_back(db, ana, episode.id, 1)
    assert (back.title, service.thing_of(back), left) == (
        "Banana bread",
        ("pantry.dish", bread),
        [],
    )


# --- the trash -------------------------------------------------------------------------------


async def test_a_deleted_episode_comes_back_as_it_was_a_draft(
    db: AsyncSession, pantry: Pantry
) -> None:
    ana, image = await _editor(db), await make_image(db)
    bread = pantry.dishes.add("Banana bread")
    episode = await _new(
        db, ana, summary="One bowl.\n\nOne pan.", about=_dish(bread), image_id=str(image)
    )
    await service.publish(db, episode.id, None, by=ana)
    await db.commit()
    was = await service.one(db, episode)
    trashed = await _delete(db, ana, episode.id)
    assert await service.live(db, was["slug"]) is None
    assert await _uses(db, episode.id) == [image], "the library keeps its picture meanwhile"

    back, left = await _restore(db, ana, trashed)
    assert left == []
    now = await service.one(db, back)
    moved = {"status", "version", "updated_at", "path"}
    assert {key: now[key] for key in now if key not in moved} == {
        key: was[key] for key in was if key not in moved
    }
    assert (now["status"], now["version"]) == ("draft", was["version"] + 1)
    assert await _uses(db, back.id) == [image]


async def test_a_restored_episode_takes_the_next_address_and_goes_without_what_left(
    db: AsyncSession, pantry: Pantry
) -> None:
    ana, image = await _editor(db), await make_image(db)
    bread = pantry.dishes.add("Banana bread")
    episode = await _new(db, ana, about=_dish(bread), image_id=str(image))
    old = episode.slug
    trashed = await _delete(db, ana, episode.id)
    await _new(db, ana, slug=old)
    del pantry.dishes.rows[bread]
    await _lose(db, image)
    back, left = await _restore(db, ana, trashed)
    assert left == [f"the address /episodes/{old}", "what it's about", "the picture"]
    assert (back.slug, service.thing_of(back), back.image_id) == (f"{old}-2", None, None)


async def test_a_restored_episode_keeps_what_its_about_while_that_module_is_off(
    db: AsyncSession, pantry: Pantry
) -> None:
    ana, bread = await _editor(db), pantry.dishes.add("Banana bread")
    episode = await _new(db, ana, about=_dish(bread))
    trashed = await _delete(db, ana, episode.id)
    pantry.off()
    back, left = await _restore(db, ana, trashed)
    assert (service.thing_of(back), left) == (("pantry.dish", bread), [])


async def test_let_go_the_picture_is_free(db: AsyncSession) -> None:
    ana, image = await _editor(db), await make_image(db)
    episode = await _new(db, ana, image_id=str(image))
    trashed = await _delete(db, ana, episode.id)
    await revisions.delete_forever(db, ana, trashed)
    await db.commit()
    assert await _uses(db, episode.id) == []


async def test_only_someone_who_manages_episodes_sees_a_version_or_restores_one(
    db: AsyncSession,
) -> None:
    ana = await _editor(db)
    nobody = await make_person(db, role=await make_role(db))
    episode = await _new(db, ana)
    version = await _version(db, episode.id, 1)
    trashed = await _delete(db, ana, (await _new(db, ana)).id)
    for ask in (
        revisions.shown(db, nobody, version),
        revisions.bring_back(db, nobody, version, version=episode.version),
        revisions.restore(db, nobody, trashed),
    ):
        with pytest.raises(Problem) as refused:
            await ask
        assert refused.value.status == 403
