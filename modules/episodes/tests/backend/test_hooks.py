"""episodes' hooks and public surface (`dev plans/contracts/episodes.md` §2,
§7): item references, `public.py`, search, the server copy and the seed."""

from __future__ import annotations

import json
import random
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from episodes import public, service
from episodes import refs as episodes_refs
from episodes.models import Episode
from episodes.search import SEARCH
from episodes.seed import EPISODES, seed
from episodes.server_copy import PAGES
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import load_module, refs, server_copy

from ..conftest import make_image
from .conftest import Pantry
from .test_service import VIDEO, make

pytestmark = pytest.mark.db

(EPISODES_REF,) = episodes_refs.REFS
(INDEXED,) = SEARCH


# --- item references (hook 11) -----------------------------------------------------------------


async def test_an_episode_is_referred_to_by_its_date_picture_and_page(db: AsyncSession) -> None:
    live = await make(db, live=True, date="2026-12-14", image_id=str(await make_image(db)))
    draft = await make(db, title="Not yet")
    found = await EPISODES_REF.find(db, [live.id, draft.id, uuid.uuid4()])
    assert set(found) == {live.id, draft.id}
    shown = found[live.id]
    assert (shown.line, shown.live, shown.path) == (
        "December 14, 2026",
        True,
        f"/episodes/{live.slug}",
    )
    assert shown.image is not None
    assert shown.image.startswith("https://files.episodes.test/")
    hidden = found[draft.id]
    assert (hidden.live, hidden.path, hidden.image) == (False, None, None)


async def test_the_picker_finds_by_title_drafts_too_newest_edit_first(db: AsyncSession) -> None:
    word = uuid.uuid4().hex[:10]
    first = await make(db, title=f"{word} one")
    second = await make(db, title=f"{word} two", live=True)
    page = await EPISODES_REF.pick(db, word, cursor=None, limit=1)
    assert [each.id for each in page["items"]] == [second.id]
    after = await EPISODES_REF.pick(db, word, cursor=page["next_cursor"], limit=1)
    assert [each.id for each in after["items"]] == [first.id]
    assert after["next_cursor"] is None
    everything = await EPISODES_REF.pick(db, None, cursor=None, limit=1)
    assert len(everything["items"]) == 1
    for wrong in ("nonsense", f"2026-12-14T00:00:00~{first.id}"):
        with pytest.raises(ValueError, match="page of episodes"):
            await EPISODES_REF.pick(db, word, cursor=wrong, limit=1)


def test_the_kernel_takes_episodes_one_type_and_its_options() -> None:
    from episodes.options import Options

    module = load_module(Path(__file__).resolve().parents[2] / "module.json")
    assert refs.build([module]).keys() == {"episodes.episode"}
    assert module.site_options is Options


# --- public.py -------------------------------------------------------------------------------


async def test_public_answers_a_things_live_episodes_and_the_latest(
    db: AsyncSession, pantry: Pantry
) -> None:
    dish = pantry.dishes.add("Tart")
    about = {"type": "pantry.dish", "id": str(dish)}
    old = await make(db, live=True, about=about, date="2026-11-02")
    new = await make(db, live=True, about=about, date="2026-12-14")
    await make(db, about=about)
    found = await public.episodes_about(db, "pantry.dish", dish)
    assert [each.id for each in found] == [str(new.id), str(old.id)]
    assert found[0].about is not None
    assert found[0].about.title == "Tart"
    assert await public.episodes_about(db, "pantry.dish", uuid.uuid4()) == []
    future = await make(db, live=True, date="2099-12-31")
    assert (await public.latest(db, limit=1))[0].id == str(future.id)


# --- search (hook 3) -------------------------------------------------------------------------


async def test_search_reads_live_episodes_by_title_and_summary(db: AsyncSession) -> None:
    live = await make(db, live=True, summary="With walnuts.")
    draft = await make(db)
    found = await INDEXED.document(db, live.id)
    assert found is not None
    assert (found.title, found.body, found.path) == (
        live.title,
        "With walnuts.",
        f"/episodes/{live.slug}",
    )
    assert await INDEXED.document(db, draft.id) is None
    every = {each.id async for each in INDEXED.documents(db)}
    assert live.id in every
    assert draft.id not in every


async def test_a_reindex_reads_every_page(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from episodes import search

    made = {(await make(db, live=True)).id for _ in range(3)}
    monkeypatch.setattr(search, "PAGE", 2)
    assert made <= {each.id async for each in INDEXED.documents(db)}


# --- the server copy (SPEC 9) ----------------------------------------------------------------


async def _page(db: AsyncSession, episode: Episode) -> server_copy.Page:
    assert PAGES is not None
    found = await PAGES.page(db, f"/episodes/{episode.slug}", {"slug": episode.slug})
    assert isinstance(found, server_copy.Page)
    return found


async def test_an_episodes_page_says_what_a_visitor_reads_and_googles_three(
    db: AsyncSession, pantry: Pantry
) -> None:
    dish = pantry.dishes.add("Banana bread")
    episode = await make(
        db,
        live=True,
        title="Banana <bread>",
        date="2026-12-14",
        summary="Ripe ones.\n\nThen bake.",
        about={"type": "pantry.dish", "id": str(dish)},
        image_id=str(await make_image(db)),
    )
    page = await _page(db, episode)
    words = str(page.words)
    assert "<h1>Banana &lt;bread&gt;</h1>" in words
    assert '<time datetime="2026-12-14">December 14, 2026</time>' in words
    assert "<p>Ripe ones.</p><p>Then bake.</p>" in words
    assert f'href="https://www.youtube.com/watch?v={VIDEO}"' in words
    assert '<a href="/dishes/tart">Banana bread</a>' in words
    assert page.image is not None
    assert page.description == "Ripe ones. Then bake."
    (video,) = page.data
    assert video["@type"] == "VideoObject"
    assert (video["name"], video["uploadDate"]) == ("Banana <bread>", "2026-12-14")
    assert video["thumbnailUrl"][0].startswith("https://files.episodes.test/")
    assert video["embedUrl"] == f"https://www.youtube.com/embed/{VIDEO}"
    assert video["about"]["name"] == "Banana bread"
    json.dumps(video)


async def test_with_no_picture_only_the_machine_reads_of_youtubes_thumbnail(
    db: AsyncSession, pantry: Pantry
) -> None:
    jar = pantry.jars.add("Jam", path=None)
    episode = await make(db, live=True, about={"type": "pantry.jar", "id": str(jar)})
    page = await _page(db, episode)
    assert "ytimg" not in str(page.words)
    assert page.image is None
    assert page.data[0]["thumbnailUrl"] == [f"https://i.ytimg.com/vi/{VIDEO}/hqdefault.jpg"]
    assert "<p>About: Jam</p>" in str(page.words)
    assert page.data[0]["description"] == episode.title


async def test_a_long_summary_is_cut_at_a_words_end(db: AsyncSession) -> None:
    long = await make(db, live=True, summary="walnut " * 60)
    description = (await _page(db, long)).description
    assert len(description) <= 160
    assert description.endswith("walnut…")
    unbroken = await make(db, live=True, summary="w" * 400)
    assert (await _page(db, unbroken)).description == "w" * 159 + "…"


async def test_a_draft_has_no_page_and_isnt_in_the_list_or_the_sitemap(db: AsyncSession) -> None:
    assert PAGES is not None
    live = await make(db, live=True, date="2099-12-30", title="Live and listed")
    draft = await make(db, date="2099-12-31")
    assert await PAGES.page(db, f"/episodes/{draft.slug}", {"slug": draft.slug}) is None
    assert await PAGES.page(db, "/episodes/No", {"slug": "No"}) is None
    listed = await PAGES.page(db, "/episodes", {})
    assert isinstance(listed, server_copy.Page)
    assert f'<a href="/episodes/{live.slug}">Live and listed</a>' in str(listed.words)
    assert draft.slug not in str(listed.words)
    assert listed.data[0]["@type"] == "CollectionPage"
    paths = {each.path for each in await PAGES.sitemap(db)}
    assert {"/episodes", f"/episodes/{live.slug}"} <= paths
    assert f"/episodes/{draft.slug}" not in paths


# --- the seed (hook 4) -----------------------------------------------------------------------


async def test_the_seed_makes_its_episodes_once(db: AsyncSession) -> None:
    class Context:
        now = datetime(2026, 1, 1, 12, tzinfo=UTC)
        random = random.Random(1)

    ctx: Any = Context()
    await seed(db, ctx)
    await seed(db, ctx)
    slugs = [each[0] for each in EPISODES]
    found = list(await db.scalars(select(Episode).where(Episode.slug.in_(slugs))))
    assert len(found) == len(EPISODES)
    assert {each.slug for each in found if each.status == "published"} == set(slugs[:2])
    assert await db.scalar(
        select(func.count()).select_from(Episode).where(Episode.slug.in_(slugs))
    ) == len(EPISODES)
    for each in EPISODES:
        assert service.video_id(service.watch(each[2])) == each[2]
    await db.rollback()


def test_a_video_id_that_isnt_one_makes_no_address() -> None:
    with pytest.raises(ValueError, match="YouTube video's id"):
        service.watch("short")
