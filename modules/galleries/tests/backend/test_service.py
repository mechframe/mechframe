"""galleries' service (`dev plans/contracts/galleries.md` §2, §7): an album
added, saved, published and deleted; its photos added, put in order, captioned
and taken off, two people at once among them; and what the reads answer."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from galleries import service
from galleries.models import MAX_PHOTOS, Album, Photo
from galleries.schemas import AlbumChange, NewAlbum, PhotoChange
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, Problem

from ..conftest import make_image, make_person, slug

pytestmark = pytest.mark.db

NOBODY = uuid.UUID("00000000-0000-0000-0000-000000000001")


async def make(db: AsyncSession, *, photos: int = 0, live: bool = False, **fields: Any) -> Album:
    """An album with so many photos of its own, committed."""
    by = await make_person(db)
    sent = {"title": "Open day", "slug": slug(), "date": "2026-07-04", **fields}
    album = await service.create(db, sent, by=by)
    await db.commit()
    if photos:
        images = [str(await make_image(db)) for _ in range(photos)]
        await service.add_photos(db, album.id, images, by=by)
    if live:
        await service.publish(db, album.id, None, by=by)
    await db.commit()
    return album


async def problem(asked: Awaitable[Any]) -> Problem:
    with pytest.raises(Problem) as found:
        await asked
    return found.value


async def ids(db: AsyncSession, album: Album) -> list[str]:
    return [str(photo.id) for photo in await service.photos_of(db, album.id)]


async def places(db: AsyncSession, album: Album) -> list[int]:
    return [photo.position for photo in await service.photos_of(db, album.id)]


async def uses(db: AsyncSession, album: Album) -> list[tuple[str, str]]:
    rows = await db.execute(
        text("SELECT label, link FROM media_use WHERE owner = :owner"),
        {"owner": service.owner(album.id)},
    )
    return [(row.label, row.link) for row in rows]


# --- the words -------------------------------------------------------------------------------


async def test_a_new_album_is_a_draft_at_an_address_from_its_title(db: AsyncSession) -> None:
    by, word = await make_person(db), uuid.uuid4().hex[:8]
    first = await service.create(db, {"title": f"Haas' {word} Día!"}, by=by)
    second = await service.create(db, {"title": f"Haas {word} dia"}, by=by)
    assert (first.slug, second.slug) == (f"haas-{word}-dia", f"haas-{word}-dia-2")
    assert (first.status, first.date) == ("draft", datetime.now(UTC).date())
    assert (first.place, first.credit, first.about) == ("", "", "")
    assert (await service.create(db, {"title": "!!"}, by=by)).slug.startswith("album")
    taken = await problem(service.create(db, {"title": "x", "slug": first.slug}, by=by))
    assert (taken.code, taken.status) == ("galleries.slug_taken", 409)


async def test_a_save_changes_what_it_sends_and_a_stale_one_is_409(db: AsyncSession) -> None:
    album, by = await make(db, photos=1, place="A field"), await make_person(db)
    was = album.version
    saved = await service.change(
        db, album.id, was, {"title": "Harvest", "date": "2026-10-03"}, by=by
    )
    assert (saved.title, saved.date, saved.place) == ("Harvest", date(2026, 10, 3), "A field")
    assert saved.version == was + 1
    assert await uses(db, album) == [("Harvest", f"/admin/galleries/{album.id}")]
    await db.commit()
    stale = await problem(service.change(db, album.id, was, {"title": "Mine"}, by=by))
    assert (stale.code, stale.status) == ("galleries.changed", 409)
    assert stale.extra["album"]["title"] == "Harvest"
    other = await make(db)
    taken = await problem(service.change(db, album.id, saved.version, {"slug": other.slug}, by=by))
    assert taken.code == "galleries.slug_taken"
    gone = await problem(service.get(db, uuid.uuid4()))
    assert (gone.code, gone.status) == ("galleries.album_not_found", 404)


async def test_a_photo_doesnt_make_an_open_save_stale(db: AsyncSession) -> None:
    album, by = await make(db, photos=1), await make_person(db)
    opened = album.version
    await service.add_photos(db, album.id, [str(await make_image(db))], by=by)
    await db.commit()
    saved = await service.change(db, album.id, opened, {"about": "Four hundred people."}, by=by)
    assert saved.about == "Four hundred people."


def test_bodies_keep_their_shape() -> None:
    kept = NewAlbum(title="  Open day ", about="One.\r\n\r\nTwo.  ", place=" A field ")
    assert (kept.title, kept.about, kept.place) == ("Open day", "One.\n\nTwo.", "A field")
    assert NewAlbum(title="x", about=f"a{chr(0x2028)}b").about == "a\nb"
    assert AlbumChange(version=1).model_dump(exclude_unset=True) == {"version": 1}
    empty = AlbumChange(version=1, title=None, about=None, date=None, place=None, credit=None)
    assert empty.title is None
    assert PhotoChange(caption=" The gate ").caption == "The gate"
    for wrong in (
        {"title": "  "},
        {"title": "a\nb"},
        {"title": "x", "date": "07/04/2026"},
        {"title": "x", "date": "1700-01-01"},
        {"title": "x", "slug": "Not a slug"},
        {"title": "x", "about": "a\x00b"},
        {"title": "x", "credit": "a\nb"},
        {"title": "x", "photos": []},
    ):
        with pytest.raises(ValidationError):
            NewAlbum.model_validate(wrong)


# --- its photos ------------------------------------------------------------------------------


async def test_photos_go_on_the_end_in_the_order_given_each_once(db: AsyncSession) -> None:
    album, by = await make(db), await make_person(db)
    one, two, three = [str(await make_image(db)) for _ in range(3)]
    first = await service.add_photos(db, album.id, [two, one], by=by)
    await db.commit()
    assert ([each["image_id"] for each in first["photos"]], first["already"]) == ([two, one], 0)
    again = await service.add_photos(db, album.id, [one, three, three], by=by)
    await db.commit()
    assert [each["image_id"] for each in again["photos"]] == [two, one, three]
    assert [each["number"] for each in again["photos"]] == [1, 2, 3]
    assert again["already"] == 1
    assert again["photos"][0]["picture"]["url"].startswith("https://files.galleries.test/")
    assert len(await uses(db, album)) == 3


async def test_an_image_deleted_while_its_added_is_said_as_one_the_library_lacks(
    db: AsyncSession, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    album, by = await make(db), await make_person(db)
    going = await make_image(db)
    await db.commit()
    look = service.media.pictures

    async def then_deleted(session: AsyncSession, image_ids: Any) -> Any:
        found = await look(session, image_ids)
        async with database.sessions() as other:
            await other.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": going})
            await other.commit()
        return found

    monkeypatch.setattr(service.media, "pictures", then_deleted)
    said = await problem(service.add_photos(db, album.id, [str(going)], by=by))
    assert (said.code, said.status) == ("galleries.image_not_found", 422)


async def test_an_image_the_library_lacks_adds_nothing(db: AsyncSession) -> None:
    album, by = await make(db), await make_person(db)
    held = str(await make_image(db))
    one = await problem(service.add_photos(db, album.id, [held, str(NOBODY)], by=by))
    assert (one.code, one.status) == ("galleries.image_not_found", 422)
    two = await problem(service.add_photos(db, album.id, [str(uuid.uuid4()), str(NOBODY)], by=by))
    assert "2 of those" in two.detail
    wrong = await problem(service.add_photos(db, album.id, ["x"], by=by))
    assert wrong.code == "kernel.invalid_request"
    assert await ids(db, album) == []


async def test_an_album_holds_so_many(db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    assert MAX_PHOTOS == 500
    monkeypatch.setattr(service, "MAX_PHOTOS", 2)
    album, by = await make(db, photos=2), await make_person(db)
    full = await problem(service.add_photos(db, album.id, [str(await make_image(db))], by=by))
    assert (full.code, full.status) == ("galleries.too_many_photos", 422)
    assert "this one has 2" in full.detail


async def test_two_people_adding_at_once_both_land(db: AsyncSession, database: Database) -> None:
    album, by = await make(db, photos=1), await make_person(db)
    sets = [[str(await make_image(db)) for _ in range(4)] for _ in range(2)]

    async def add(images: list[str]) -> None:
        async with database.sessions() as other:
            for image in images:
                await service.add_photos(other, album.id, [image], by=by)
                await other.commit()

    await asyncio.gather(*(add(images) for images in sets))
    assert await places(db, album) == list(range(1, 10))
    order = [str(photo.image_id) for photo in await service.photos_of(db, album.id)]
    for images in sets:
        assert [each for each in order if each in images] == images


async def test_photos_move_together_and_keep_their_own_order(db: AsyncSession) -> None:
    album, by = await make(db, photos=5), await make_person(db)
    a, b, c, d, e = await ids(db, album)
    await service.move_photos(db, album.id, [d, b], a, by=by)
    await db.commit()
    assert await ids(db, album) == [b, d, a, c, e]
    await service.move_photos(db, album.id, [d, b], None, by=by)
    await db.commit()
    assert await ids(db, album) == [a, c, e, b, d]
    await service.move_photos(db, album.id, [d, str(NOBODY)], c, by=by)
    await db.commit()
    assert await ids(db, album) == [a, d, c, e, b]
    assert await places(db, album) == [1, 2, 3, 4, 5]
    for before in (str(NOBODY), a):  # not in the album, and one of those moving
        refused = await problem(service.move_photos(db, album.id, [a], before, by=by))
        assert (refused.code, refused.status) == ("galleries.photo_not_found", 422)


async def test_a_photo_taken_off_leaves_no_gap_and_frees_its_image(db: AsyncSession) -> None:
    album, by = await make(db, photos=4), await make_person(db)
    a, b, c, d = await ids(db, album)
    await service.choose_cover(db, album.id, b, by=by)
    answer = await service.remove_photos(db, album.id, [b, a, str(NOBODY)], by=by)
    await db.commit()
    assert [(each["id"], each["number"]) for each in answer["photos"]] == [(c, 1), (d, 2)]
    assert answer["cover_id"] is None
    assert len(await uses(db, album)) == 2


async def test_a_live_album_keeps_a_photo_and_an_empty_one_isnt_put_live(
    db: AsyncSession,
) -> None:
    by = await make_person(db)
    empty = await make(db)
    refused = await problem(service.publish(db, empty.id, None, by=by))
    assert (refused.code, refused.status) == ("galleries.no_photos", 422)
    later = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    assert (await problem(service.publish(db, empty.id, later, by=by))).code == refused.code

    live = await make(db, photos=2, live=True)
    every = await ids(db, live)
    held = await problem(service.remove_photos(db, live.id, every, by=by))
    assert (held.code, held.status) == ("galleries.last_photos", 422)
    await service.unpublish(db, live.id, by=by)
    assert (await service.remove_photos(db, live.id, every, by=by))["photos"] == []
    # Taken off already by someone else: nothing to do, and nothing to refuse.
    assert (await service.remove_photos(db, live.id, every, by=by))["photos"] == []
    await db.commit()


async def test_a_caption_is_kept_and_a_photo_thats_gone_is_404(db: AsyncSession) -> None:
    album, by = await make(db, photos=2), await make_person(db)
    first, second = await ids(db, album)
    answer = await service.caption_photo(db, album.id, uuid.UUID(second), "The gate", by=by)
    assert [each["caption"] for each in answer["photos"]] == ["", "The gate"]
    gone = await problem(service.caption_photo(db, album.id, NOBODY, "x", by=by))
    assert (gone.code, gone.status) == ("galleries.photo_not_found", 404)
    assert first != second


async def test_the_cover_is_the_one_chosen_or_the_first(db: AsyncSession) -> None:
    album, by = await make(db, photos=3), await make_person(db)
    images = [str(photo.image_id) for photo in await service.photos_of(db, album.id)]
    assert (await service.one(db, album))["cover"]["id"] == images[0]
    third = (await ids(db, album))[2]
    await service.choose_cover(db, album.id, third, by=by)
    await db.commit()
    now = await service.one(db, album)
    assert (now["cover"]["id"], now["cover_id"], now["count"]) == (images[2], third, 3)
    await service.choose_cover(db, album.id, None, by=by)
    assert (await service.one(db, album))["cover"]["id"] == images[0]
    refused = await problem(service.choose_cover(db, album.id, str(NOBODY), by=by))
    assert (refused.code, refused.status) == ("galleries.photo_not_found", 422)


# --- the site's reads ------------------------------------------------------------------------


async def test_only_a_live_album_is_read_with_its_first_photos_then_the_rest(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "FIRST_PHOTOS", 2)
    album = await make(db, photos=5, live=True, credit="Sam", about="One.\n\nTwo.")
    draft = await make(db, photos=1)
    assert await service.live(db, draft.slug) is None
    assert await service.live(db, "Not a slug") is None
    found = await service.live(db, album.slug)
    assert found is not None
    page = await service.shown_page(db, found)
    assert (page["count"], page["credit"], page["about"]) == (5, "Sam", "One.\n\nTwo.")
    seen = [each["number"] for each in page["photos"]["items"]]
    cursor = page["photos"]["next_cursor"]
    while cursor is not None:
        rest = await service.photo_page(db, found, cursor=cursor, limit=2)
        seen += [each["number"] for each in rest["items"]]
        cursor = rest["next_cursor"]
    assert seen == [1, 2, 3, 4, 5]
    for wrong in ("x", "-1", "99999", "²"):
        refused = await problem(service.photo_page(db, found, cursor=wrong, limit=2))
        assert refused.code == "kernel.invalid_request"


async def test_albums_run_newest_day_first_and_the_admin_finds_by_title_or_place(
    db: AsyncSession,
) -> None:
    word = uuid.uuid4().hex[:10]
    old = await make(db, photos=1, live=True, title=f"{word} one", date="2098-01-01")
    new = await make(db, photos=1, live=True, title="Two", place=f"The {word}", date="2098-06-01")
    draft = await make(db, title=f"{word} three", date="2098-03-01")
    first = await service.page_of(db, limit=1)
    assert [each["id"] for each in first["items"]] == [str(new.id)]
    second = await service.page_of(db, cursor=first["next_cursor"], limit=1)
    assert [each["id"] for each in second["items"]] == [str(old.id)]
    page = await service.every(db, q=word, cursor=None, limit=2)
    assert [each["id"] for each in page["items"]] == [str(new.id), str(draft.id)]
    rest = await service.every(db, q=word, cursor=page["next_cursor"], limit=2)
    assert ([each["id"] for each in rest["items"]], rest["next_cursor"]) == ([str(old.id)], None)
    assert (await service.every(db, q="%", cursor=None, limit=100))["items"] == []
    wrong = await problem(service.page_of(db, cursor="nonsense"))
    assert wrong.code == "kernel.invalid_request"
    for each in (old, new):
        await service.unpublish(db, each.id, by=await make_person(db))
    await db.commit()


# --- going live ------------------------------------------------------------------------------


async def test_scheduled_then_a_draft_again_and_deleted(db: AsyncSession) -> None:
    album, by = await make(db, photos=1), await make_person(db)
    at = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    assert (await service.publish(db, album.id, at, by=by)).status == "scheduled"
    for wrong in ("tomorrow", "2099-01-01T09:00:00"):
        assert (await problem(service.publish(db, album.id, wrong, by=by))).status == 422
    assert (await service.unpublish(db, album.id, by=by)).publish_at is None
    await service.remove(db, album.id, by=by)
    await db.commit()
    assert await db.scalar(select(Album.id).where(Album.id == album.id)) is None
    assert await db.scalar(select(Photo.id).where(Photo.album_id == album.id)) is None
