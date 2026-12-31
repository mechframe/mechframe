"""An album's versions and the trash (`galleries.revisions`, hook 15, decision
0134): its photos, their order and their captions brought back, what stays
when it can't come, and a deleted album back as it was, a draft."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from galleries import service
from galleries.models import Album
from media import service as media_service
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, revisions
from kernel.models import Revision, Trash

from ..conftest import make_image, make_person, make_role, slug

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
    return await make_person(db, "Ana Editor", role=await make_role(db, service.MANAGE))


async def _new(
    db: AsyncSession, by: uuid.UUID, *captions: str, **fields: Any
) -> tuple[Album, list[str]]:
    """An album with a photo a caption, and the photos' images."""
    sent = {"title": "Open day", "slug": slug(), "date": "2026-07-04", **fields}
    album = await service.create(db, sent, by=by)
    images = [str(await make_image(db, f"Photo {n}")) for n, _ in enumerate(captions, 1)]
    if images:
        await service.add_photos(db, album.id, images, by=by)
    for photo, caption in zip(await service.photos_of(db, album.id), captions, strict=True):
        if caption:
            await service.caption_photo(db, album.id, photo.id, caption, by=by)
    await db.commit()
    return album, images


async def _version(db: AsyncSession, album_id: uuid.UUID, number: int) -> uuid.UUID:
    found = await db.scalar(
        select(Revision.id).where(
            Revision.type == TYPE, Revision.thing_id == album_id, Revision.number == number
        )
    )
    assert found is not None
    return found


async def _bring_back(
    db: AsyncSession, by: uuid.UUID, album_id: uuid.UUID, number: int
) -> tuple[Album, list[str]]:
    now = await service.get(db, album_id)
    restored = await revisions.bring_back(
        db, by, await _version(db, album_id, number), version=now.version
    )
    await db.commit()
    album = await service.get(db, album_id)
    assert restored.version == album.version
    return album, list(restored.left_out)


async def _trash(db: AsyncSession, by: uuid.UUID, album_id: uuid.UUID) -> uuid.UUID:
    """Deletes the album, and gives its row in the trash."""
    await service.remove(db, album_id, by=by)
    await db.commit()
    found = await db.scalar(select(Trash.id).where(Trash.type == TYPE, Trash.thing_id == album_id))
    assert found is not None
    return found


async def _photos(db: AsyncSession, album_id: uuid.UUID) -> list[tuple[str, str, int]]:
    return [
        (str(each.image_id), each.caption, each.position)
        for each in await service.photos_of(db, album_id)
    ]


async def _uses(db: AsyncSession, album_id: uuid.UUID) -> set[str]:
    found = await db.scalars(
        text("SELECT image_id FROM media_use WHERE owner = :owner"),
        {"owner": service.owner(album_id)},
    )
    return {str(each) for each in found}


async def _lose(db: AsyncSession, image: str) -> None:
    await db.execute(text("DELETE FROM media_use WHERE image_id = :id"), {"id": uuid.UUID(image)})
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": uuid.UUID(image)})
    await db.commit()


async def test_a_version_brings_back_the_photos_their_order_and_captions(
    db: AsyncSession, later: Any
) -> None:
    ana = await _editor(db)
    album, (one, two, three) = await _new(db, ana, "The gate", "", "Last one out", place="A field")
    before = [str(each.id) for each in await service.photos_of(db, album.id)]
    await service.choose_cover(db, album.id, before[1], by=ana)
    await db.commit()
    later(11)
    four = str(await make_image(db, "Photo 4"))
    await service.remove_photos(db, album.id, before[:1], by=ana)
    await service.add_photos(db, album.id, [four], by=ana)
    # The one taken off, put on again: a photo of another id for the same image.
    await service.add_photos(db, album.id, [one], by=ana)
    await service.choose_cover(db, album.id, None, by=ana)
    await service.change(db, album.id, album.version, {"place": ""}, by=ana)
    await db.commit()
    assert [each[0] for each in await _photos(db, album.id)] == [two, three, four, one]

    _, changes, _ = await revisions.shown(db, ana, await _version(db, album.id, 1))
    said = {each.label: (each.then, each.now) for each in changes}
    assert set(said) == {"Place", "Photos", "Cover"}
    assert said["Photos"][0] == (
        "Photo 1 (photo.png): The gate\nPhoto 2 (photo.png)\nPhoto 3 (photo.png): Last one out"
    )
    assert said["Cover"] == ("Photo 2 (photo.png)", "The first photo")

    back, left = await _bring_back(db, ana, album.id, 1)
    assert left == []
    assert await _photos(db, album.id) == [
        (one, "The gate", 1),
        (two, "", 2),
        (three, "Last one out", 3),
    ]
    assert [str(each.id) for each in await service.photos_of(db, album.id)] == before
    assert (str(back.cover_id), back.place) == (before[1], "A field")
    assert await _uses(db, album.id) == {one, two, three}, "the one it hasn't is let go"


async def test_what_cant_come_is_named(db: AsyncSession, later: Any) -> None:
    ana = await _editor(db)
    album, (one, two) = await _new(db, ana, "The gate", "")
    old = album.slug
    first = await service.photos_of(db, album.id)
    await service.choose_cover(db, album.id, str(first[0].id), by=ana)
    await db.commit()
    later(11)
    await service.remove_photos(db, album.id, [str(first[0].id)], by=ana)
    now = slug()
    await service.change(db, album.id, album.version, {"slug": now}, by=ana)
    await db.commit()
    await _new(db, ana, slug=old)
    await _lose(db, one)
    _, changes, _ = await revisions.shown(db, ana, await _version(db, album.id, 1))
    then = {each.label: each.then for each in changes}
    assert then["Cover"] == "A deleted picture"
    back, left = await _bring_back(db, ana, album.id, 1)
    assert left == [f"the address /photos/{old}", "a photo"]
    assert (back.slug, back.cover_id) == (now, None)
    assert await _photos(db, album.id) == [(two, "", 1)]


async def test_a_live_album_isnt_emptied_by_a_version_from_before_its_photos(
    db: AsyncSession, later: Any
) -> None:
    ana = await _editor(db)
    album, _ = await _new(db, ana)
    later(11)
    image = str(await make_image(db))
    await service.add_photos(db, album.id, [image], by=ana)
    await service.change(db, album.id, album.version, {"title": "Harvest"}, by=ana)
    await service.publish(db, album.id, None, by=ana)
    await db.commit()
    back, left = await _bring_back(db, ana, album.id, 1)
    assert left == ["its photos, which an album on the site can't be without"]
    assert (back.title, back.status) == ("Open day", "published")
    assert await _photos(db, album.id) == [(image, "", 1)]
    await service.unpublish(db, album.id, by=ana)
    await db.commit()
    back, left = await _bring_back(db, ana, album.id, 1)
    assert (left, await _photos(db, album.id)) == ([], [])


async def test_a_deleted_album_comes_back_as_it_was_a_draft(db: AsyncSession) -> None:
    ana = await _editor(db)
    album, images = await _new(db, ana, "The gate", "", about="Four hundred.", credit="Sam")
    cover = str((await service.photos_of(db, album.id))[1].id)
    await service.choose_cover(db, album.id, cover, by=ana)
    await service.publish(db, album.id, None, by=ana)
    await db.commit()
    was = await service.one_page(db, album)
    trashed = await _trash(db, ana, album.id)
    assert await service.live(db, was["slug"]) is None

    # While it's in the trash the library keeps its photos, and says why.
    assert await _uses(db, album.id) == set(images)
    with pytest.raises(Problem) as held:
        await media_service.delete(db, uuid.UUID(images[0]), by=None)
    assert held.value.code == "media.in_use"
    await db.rollback()

    row, _, restored = await revisions.restore(db, ana, trashed)
    await db.commit()
    assert list(restored.left_out) == []
    now = await service.one_page(db, await service.get(db, row.thing_id))
    moved = {"status", "version", "updated_at", "path"}
    assert {key: now[key] for key in now if key not in moved} == {
        key: was[key] for key in was if key not in moved
    }
    assert (now["status"], now["version"]) == ("draft", was["version"] + 1)
    assert await _uses(db, album.id) == set(images)


async def test_a_restored_album_goes_without_what_left_and_let_go_frees_the_rest(
    db: AsyncSession,
) -> None:
    ana = await _editor(db)
    album, (one, two, three) = await _new(db, ana, "", "", "")
    old = album.slug
    trashed = await _trash(db, ana, album.id)
    await _new(db, ana, slug=old)
    await _lose(db, one)
    await _lose(db, two)
    _, _, restored = await revisions.restore(db, ana, trashed)
    await db.commit()
    assert list(restored.left_out) == [f"the address /photos/{old}", "2 photos"]
    assert await _photos(db, album.id) == [(three, "", 1)]
    trashed = await _trash(db, ana, album.id)
    await revisions.delete_forever(db, ana, trashed)
    await db.commit()
    assert await _uses(db, album.id) == set()


async def test_only_someone_who_manages_albums_sees_a_version(db: AsyncSession) -> None:
    ana = await _editor(db)
    nobody = await make_person(db, role=await make_role(db))
    album, _ = await _new(db, ana)
    with pytest.raises(Problem) as refused:
        await revisions.shown(db, nobody, await _version(db, album.id, 1))
    assert refused.value.status == 403
