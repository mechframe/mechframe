"""galleries' hooks and public surface (`dev plans/contracts/galleries.md` §2,
§7): item references, `public.py`, search, the server copy and the seed."""

from __future__ import annotations

import io
import json
import random
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from galleries import public, service
from galleries import refs as galleries_refs
from galleries import seed as seeds
from galleries.models import Album, Photo
from galleries.search import SEARCH
from galleries.server_copy import PAGES
from media import public as media
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import load_module, refs, search, server_copy

from ..conftest import make_image, make_person
from .test_service import make

pytestmark = pytest.mark.db

(ALBUMS,) = galleries_refs.REFS
(INDEXED,) = SEARCH


async def _captioned(db: AsyncSession, album: Album, *captions: str) -> None:
    by = await make_person(db)
    for photo, caption in zip(await service.photos_of(db, album.id), captions, strict=True):
        await service.caption_photo(db, album.id, photo.id, caption, by=by)
    await db.commit()


# --- item references (hook 11) ---------------------------------------------------------------


async def test_an_album_is_referred_to_by_its_day_its_photos_and_its_page(
    db: AsyncSession,
) -> None:
    live = await make(db, photos=2, live=True)
    draft = await make(db, photos=1, title="Not yet")
    found = await ALBUMS.find(db, [live.id, draft.id, uuid.uuid4()])
    assert set(found) == {live.id, draft.id}
    shown = found[live.id]
    assert (shown.line, shown.live, shown.path) == (
        "July 4, 2026, 2 photos",
        True,
        f"/photos/{live.slug}",
    )
    assert shown.image is not None
    assert shown.image.startswith("https://files.galleries.test/")
    hidden = found[draft.id]
    assert (hidden.line, hidden.live, hidden.path) == ("July 4, 2026, 1 photo", False, None)
    empty = await make(db)
    assert (await ALBUMS.find(db, [empty.id]))[empty.id].image is None


async def test_the_picker_finds_by_title_drafts_too_newest_edit_first(db: AsyncSession) -> None:
    word = uuid.uuid4().hex[:10]
    first = await make(db, title=f"{word} one")
    second = await make(db, title=f"{word} two", photos=1, live=True)
    page = await ALBUMS.pick(db, word, cursor=None, limit=1)
    assert [each.id for each in page["items"]] == [second.id]
    after = await ALBUMS.pick(db, word, cursor=page["next_cursor"], limit=1)
    assert [each.id for each in after["items"]] == [first.id]
    assert after["next_cursor"] is None
    everything = await ALBUMS.pick(db, None, cursor=None, limit=1)
    assert len(everything["items"]) == 1
    for wrong in ("nonsense", f"2026-12-14T00:00:00~{first.id}"):
        with pytest.raises(ValueError, match="page of albums"):
            await ALBUMS.pick(db, word, cursor=wrong, limit=1)


def test_the_kernel_takes_galleries_one_type() -> None:
    module = load_module(Path(__file__).resolve().parents[2] / "module.json")
    assert refs.build([module]).keys() == {"galleries.album"}


# --- public.py -------------------------------------------------------------------------------


async def test_public_answers_the_latest_live_albums(db: AsyncSession) -> None:
    future = await make(db, photos=1, live=True, date="2099-12-31")
    await make(db, photos=1, date="2099-12-31")
    (found,) = await public.latest(db, limit=1)
    assert (found.id, found.count) == (str(future.id), 1)
    await service.unpublish(db, future.id, by=await make_person(db))
    await db.commit()


# --- search (hook 3) -------------------------------------------------------------------------


async def test_search_reads_a_live_albums_words_and_captions(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    live = await make(db, photos=2, live=True, place="A field", about="Four hundred people.")
    indexed: list[search.Document] = []

    async def index(db: Any, document: search.Document) -> None:
        indexed.append(document)

    monkeypatch.setattr(service.search, "index", index)
    await _captioned(db, live, "The gate", "")
    draft = await make(db, photos=1)
    await _captioned(db, draft, "Not yet")
    found = await INDEXED.document(db, live.id)
    assert found is not None
    assert (found.title, found.body, found.path) == (
        "Open day",
        "A field\nFour hundred people.\nThe gate",
        f"/photos/{live.slug}",
    )
    assert {each.id for each in indexed} == {live.id}, "a caption on a live album is found at once"
    assert indexed[0].body.endswith("The gate")
    assert await INDEXED.document(db, draft.id) is None


async def test_a_reindex_reads_every_page(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from galleries import search as galleries_search

    made = {(await make(db, photos=1, live=True)).id for _ in range(3)}
    draft = await make(db, photos=1)
    monkeypatch.setattr(galleries_search, "PAGE", 2)
    every = {each.id async for each in INDEXED.documents(db)}
    assert made <= every
    assert draft.id not in every


# --- the server copy (SPEC 9) ----------------------------------------------------------------


async def _page(db: AsyncSession, album: Album) -> server_copy.Page:
    assert PAGES is not None
    found = await PAGES.page(db, f"/photos/{album.slug}", {"slug": album.slug})
    assert isinstance(found, server_copy.Page)
    return found


async def test_an_albums_page_has_its_words_and_each_photo_in_words(db: AsyncSession) -> None:
    album = await make(
        db,
        title="Open <day>",
        place="The north field",
        credit="Sam",
        about="Four hundred people.\n<i>Two</i> bands.\n\nOne goat.",
    )
    by = await make_person(db)
    images = [
        str(await make_image(db, 'A "red" barn')),
        str(await make_image(db, "")),
        str(await make_image(db, "")),
    ]
    await service.add_photos(db, album.id, images, by=by)
    await service.publish(db, album.id, None, by=by)
    await _captioned(db, album, "The barn, <early>", "The gate", "")
    page = await _page(db, album)
    words = str(page.words)
    assert "<h1>Open &lt;day&gt;</h1>" in words
    assert (
        '<p><time datetime="2026-07-04">July 4, 2026</time> · The north field · 3 photos</p>'
        in words
    )
    assert (
        "<p>Four hundred people.<br>&lt;i&gt;Two&lt;/i&gt; bands.</p>"
        "<p>One goat.</p><p>Photos by Sam</p>" in words
    )
    assert words.count("<img ") == 3
    assert 'alt="A &quot;red&quot; barn"' in words
    assert "<figcaption>The barn, &lt;early&gt;</figcaption>" in words
    assert 'alt="The gate"' in words, "a photo with no alt text is said by its caption"
    assert 'alt="Photo 3 of 3"' in words, "and one with neither by its place, as on the page"
    assert page.description == "Four hundred people. <i>Two</i> bands. One goat."
    assert page.image is not None
    (gallery,) = page.data
    assert gallery["@type"] == "ImageGallery"
    assert gallery["contentLocation"]["name"] == "The north field"
    first, second, third = gallery["image"]
    assert (first["@type"], first["name"], first["caption"], first["creditText"]) == (
        "ImageObject",
        'A "red" barn',
        "The barn, <early>",
        "Sam",
    )
    assert second["name"] == "The gate"
    assert "name" not in third
    json.dumps(gallery)


async def test_an_album_with_no_words_is_described_by_its_day(db: AsyncSession) -> None:
    album = await make(db, photos=1, live=True)
    page = await _page(db, album)
    assert page.description == "Open day: 1 photo, July 4, 2026."
    assert "contentLocation" not in page.data[0]
    long = await make(db, photos=1, live=True, about="walnut " * 60)
    description = (await _page(db, long)).description
    assert len(description) <= 160
    assert description.endswith("walnut…")


async def test_a_draft_has_no_page_and_isnt_in_the_list_or_the_sitemap(db: AsyncSession) -> None:
    assert PAGES is not None
    live = await make(db, photos=1, live=True, date="2099-12-30", title="Live and listed")
    draft = await make(db, photos=1, date="2099-12-31")
    assert await PAGES.page(db, f"/photos/{draft.slug}", {"slug": draft.slug}) is None
    assert await PAGES.page(db, "/photos/No", {"slug": "No"}) is None
    listed = await PAGES.page(db, "/photos", {})
    assert isinstance(listed, server_copy.Page)
    assert f'<a href="/photos/{live.slug}">Live and listed</a>' in str(listed.words)
    assert draft.slug not in str(listed.words)
    assert listed.data[0]["@type"] == "CollectionPage"
    paths = {each.path for each in await PAGES.sitemap(db)}
    assert {"/photos", f"/photos/{live.slug}"} <= paths
    assert f"/photos/{draft.slug}" not in paths
    await service.unpublish(db, live.id, by=await make_person(db))
    await db.commit()


# --- the seed (hook 4) -----------------------------------------------------------------------


async def test_the_seed_makes_its_albums_once_and_none_with_no_storage(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    editor = await make_person(db)

    class Context:
        now = datetime(2026, 1, 1, 12, tzinfo=UTC)
        random = random.Random(1)

        async def user(self, name: str) -> uuid.UUID:
            return editor

    sizes: list[tuple[int, int]] = []
    kept: dict[str, media.Picture] = {}

    async def store(db: Any, data: bytes, *, filename: str, alt: str, by: Any) -> media.Picture:
        if filename not in kept:
            sizes.append(Image.open(io.BytesIO(data)).size)
            found = await media.picture(db, await make_image(db, alt))
            assert found is not None
            kept[filename] = found
        return kept[filename]

    ctx: Any = Context()
    slugs = [each[0] for each in seeds.ALBUMS]
    made = select(func.count()).select_from(Album).where(Album.slug.in_(slugs))
    monkeypatch.setattr(seeds.media, "storage_on", lambda: False)
    await seeds.seed(db, ctx)
    assert await db.scalar(made) == 0
    monkeypatch.setattr(seeds.media, "storage_on", lambda: True)
    monkeypatch.setattr(seeds.media, "store", store)
    await seeds.seed(db, ctx)
    await seeds.seed(db, ctx)
    found = list(await db.scalars(select(Album).where(Album.slug.in_(slugs))))
    assert {each.slug: each.status for each in found} == {
        slugs[0]: "published",
        slugs[1]: "draft",
    }
    photos = [each.id for each in found]
    count = await db.scalar(
        select(func.count()).select_from(Photo).where(Photo.album_id.in_(photos))
    )
    assert count == sum(len(each[-1]) for each in seeds.ALBUMS) == len(sizes)
    assert len({width / height for width, height in sizes}) >= 4, "wide, tall, square and long"
    for each in found:
        await db.delete(each)
    await db.commit()
