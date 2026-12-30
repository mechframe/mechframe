"""episodes' logic (`dev plans/contracts/episodes.md` §2): the video read from
its link, the address, the day, what it's about, the picture's use, saves that
cross, and the lists' order and pages."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from episodes import service
from episodes.models import Episode
from episodes.options import Options
from episodes.schemas import EpisodeChange, NewEpisode
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock

from ..conftest import make_image, make_person, slug
from .conftest import Pantry

pytestmark = pytest.mark.db

VIDEO = "dQw4w9WgXcQ"
URL = f"https://youtu.be/{VIDEO}?si=shared"


async def make(db: AsyncSession, *, live: bool = False, **fields: Any) -> Episode:
    by = await make_person(db)
    sent = {"title": "Banana bread, three ways", "slug": slug(), "video_url": URL, **fields}
    episode = await service.create(db, sent, by=by)
    if live:
        await service.publish(db, episode.id, None, by=by)
    await db.commit()
    return episode


async def save(db: AsyncSession, episode: Episode, **fields: Any) -> Episode:
    by = await make_person(db)
    changed = await service.change(db, episode.id, episode.version, fields, by=by)
    await db.commit()
    return changed


def refused(caught: pytest.ExceptionInfo[Problem]) -> tuple[int, str]:
    return caught.value.status, caught.value.code


# --- the video -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        URL,
        f"https://www.youtube.com/watch?v={VIDEO}&t=42s",
        f"https://m.youtube.com/watch?v={VIDEO}",
        f"https://www.youtube.com/shorts/{VIDEO}",
        f"https://www.youtube.com/live/{VIDEO}",
    ],
)
async def test_any_link_to_one_video_is_kept_as_its_id(db: AsyncSession, url: str) -> None:
    episode = await make(db, video_url=url)
    shown = await service.one(db, episode)
    assert shown["video"] == {
        "url": f"https://www.youtube.com/watch?v={VIDEO}",
        "video_id": VIDEO,
    }


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/playlist?list=PLrAXtmErZgOeiKm4sgNOknGvNjby9efdf",
        "https://vimeo.com/76979871",
        "https://www.youtube.com/@somebody",
        f"https://notyoutube.com/watch?v={VIDEO}",
        "banana bread",
    ],
)
async def test_a_playlist_or_another_sites_link_is_refused(db: AsyncSession, url: str) -> None:
    with pytest.raises(Problem) as caught:
        await make(db, video_url=url)
    assert refused(caught) == (422, "episodes.not_youtube")


# --- the address and the day -----------------------------------------------------------------


def test_a_title_spells_its_address() -> None:
    assert service.slug_for("Don't stop: Crème brûlée!") == "dont-stop-creme-brulee"
    assert service.slug_for("???") == ""
    assert len(service.slug_for("a very long title " * 20)) <= 120


async def test_an_address_left_out_comes_from_the_title_numbered_when_taken(
    db: AsyncSession,
) -> None:
    word = uuid.uuid4().hex[:10]
    first = await make(db, title=f"Pie {word}", slug=None)
    second = await make(db, title=f"Pie {word}", slug=None)
    assert (first.slug, second.slug) == (f"pie-{word}", f"pie-{word}-2")


async def test_an_address_another_episode_has_is_409(db: AsyncSession) -> None:
    held = (await make(db)).slug
    with pytest.raises(Problem) as caught:
        await make(db, slug=held)
    assert refused(caught) == (409, "episodes.slug_taken")
    await db.rollback()
    other = await make(db)
    with pytest.raises(Problem) as caught:
        await save(db, other, slug=held)
    assert refused(caught) == (409, "episodes.slug_taken")


async def test_the_day_is_todays_unless_its_given(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 14, 18, tzinfo=UTC))
    assert (await make(db)).date == date(2026, 12, 14)
    assert (await make(db, date="2026-11-02")).date == date(2026, 11, 2)
    assert service.day_words(date(2026, 11, 2)) == "November 2, 2026"


@pytest.mark.parametrize("day", ["2026-02-30", "02/14/2026", "20261214", "0026-12-14", ""])
def test_what_isnt_a_day_is_refused(day: str) -> None:
    with pytest.raises(ValidationError):
        NewEpisode(title="Pie", video_url=URL, date=day)


def test_a_title_is_one_line_with_words_and_a_summary_keeps_its_lines() -> None:
    for title in ("", "   ", "Two\nlines", "Two\u2028lines"):
        with pytest.raises(ValidationError):
            NewEpisode(title=title, video_url=URL)
    kept = NewEpisode(title=" Pie ", video_url=URL, summary="One.\r\n\r\nTwo.\u0085Three.\n")
    assert (kept.title, kept.summary) == ("Pie", "One.\n\nTwo.\nThree.")
    with pytest.raises(ValidationError):
        NewEpisode(title="Pie", video_url=URL, summary="A bell \x07")
    with pytest.raises(ValidationError):
        EpisodeChange(version=1, title="")


# --- what it's about -------------------------------------------------------------------------


async def test_an_episode_is_about_another_modules_thing(db: AsyncSession, pantry: Pantry) -> None:
    dish = pantry.dishes.add("Banana bread")
    episode = await make(db, live=True, about={"type": "pantry.dish", "id": str(dish)})
    (seen,) = await service.shown(db, [episode])
    assert seen["about"] == {
        "type": "pantry.dish",
        "id": str(dish),
        "title": "Banana bread",
        "path": "/dishes/tart",
    }
    about = (await service.one(db, episode))["about"]
    assert (about["state"], about["title"], about["line"]) == ("live", "Banana bread", "A dish")


async def test_a_visitor_never_hears_of_a_draft_a_deleted_thing_or_an_off_modules(
    db: AsyncSession, pantry: Pantry
) -> None:
    draft = pantry.dishes.add("Not ready", live=False)
    gone = pantry.dishes.add("Going")
    first = await make(db, live=True, about={"type": "pantry.dish", "id": str(draft)})
    second = await make(db, live=True, about={"type": "pantry.dish", "id": str(gone)})
    del pantry.dishes.rows[gone]
    assert [each["about"] for each in await service.shown(db, [first, second])] == [None, None]
    said = [(await service.one(db, each))["about"] for each in (first, second)]
    assert [(each["state"], each["title"], each["path"]) for each in said] == [
        ("hidden", "Not ready", None),
        ("gone", None, None),
    ]
    pantry.off()
    assert (await service.shown(db, [first]))[0]["about"] is None
    off = (await service.one(db, first))["about"]
    assert (off["state"], off["title"]) == ("hidden", None)


async def test_a_thing_that_isnt_there_or_isnt_offered_is_422(
    db: AsyncSession, pantry: Pantry, site_options: Any
) -> None:
    dish, jar = pantry.dishes.add("Tart"), pantry.jars.add("Jam")
    for about, code in (
        ({"type": "pantry.dish", "id": str(uuid.uuid4())}, "episodes.about_not_found"),
        ({"type": "pantry.dish", "id": "not-an-id"}, "kernel.invalid_request"),
        ({"type": "shed.rake", "id": str(dish)}, "episodes.about_not_allowed"),
        ({"type": "episodes.episode", "id": str(dish)}, "episodes.about_not_allowed"),
    ):
        with pytest.raises(Problem) as caught:
            await make(db, about=about)
        assert refused(caught) == (422, code)
    site_options(Options(about=("pantry.dish",)))
    await make(db, about={"type": "pantry.dish", "id": str(dish)})
    with pytest.raises(Problem) as caught:
        await make(db, about={"type": "pantry.jar", "id": str(jar)})
    assert refused(caught) == (422, "episodes.about_not_allowed")


async def test_a_save_keeps_a_thing_that_went_since_and_null_clears_it(
    db: AsyncSession, pantry: Pantry
) -> None:
    dish = pantry.dishes.add("Going")
    about = {"type": "pantry.dish", "id": str(dish)}
    episode = await make(db, about=about)
    del pantry.dishes.rows[dish]
    episode = await save(db, episode, title="Still here", about=about)
    assert (episode.title, episode.about_id) == ("Still here", dish)
    episode = await save(db, episode, about=None)
    assert (episode.about_type, episode.about_id) == (None, None)


async def test_the_choices_are_the_types_on_offer_and_a_page_of_things(
    db: AsyncSession, pantry: Pantry, site_options: Any
) -> None:
    pantry.dishes.add("Apple tart")
    pantry.dishes.add("Pear tart", live=False)
    found = await service.choices(db, None, None, None)
    assert found["types"] == [
        {"type": "pantry.dish", "label": "Dishes"},
        {"type": "pantry.jar", "label": "Jars"},
    ]
    assert found["items"] == []
    page = await service.choices(db, "pantry.dish", "pear", None)
    assert [(each["title"], each["live"]) for each in page["items"]] == [("Pear tart", False)]
    for kind, cursor, code in (
        ("shed.rake", None, "episodes.about_not_allowed"),
        ("pantry.dish", "nonsense", "kernel.invalid_request"),
    ):
        with pytest.raises(Problem) as caught:
            await service.choices(db, kind, None, cursor)
        assert refused(caught) == (422, code)
    site_options(Options(about=("shed.rake", "pantry.jar")))
    assert (await service.choices(db, None, None, None))["types"] == [
        {"type": "pantry.jar", "label": "Jars"}
    ]
    site_options(Options(about=()))
    assert (await service.choices(db, None, None, None))["types"] == []


@pytest.mark.parametrize(
    "about", [["dishes.dish"], ("Dishes",), ("dishes.dish", "dishes.dish"), ("dishes",), (7,)]
)
def test_options_that_name_no_type_stop_the_start(about: Any) -> None:
    with pytest.raises(ValueError, match="about"):
        Options(about=about)


# --- the picture -----------------------------------------------------------------------------


async def _uses(db: AsyncSession, episode: Episode) -> list[tuple[uuid.UUID, str, str]]:
    found = await db.execute(
        text("SELECT image_id, label, link FROM media_use WHERE owner = :owner"),
        {"owner": f"episodes.episode:{episode.id}"},
    )
    return [(row.image_id, row.label, row.link) for row in found]


async def test_a_picture_is_placed_replaced_and_let_go(db: AsyncSession) -> None:
    first, second = await make_image(db), await make_image(db)
    episode = await make(db, title="Pie", image_id=str(first))
    link = f"/admin/episodes/{episode.id}"
    assert await _uses(db, episode) == [(first, "Pie", link)]
    shown = (await service.one(db, episode))["picture"]
    assert shown["url"].startswith("https://files.episodes.test/")
    episode = await save(db, episode, image_id=str(second), title="Better pie")
    assert await _uses(db, episode) == [(second, "Better pie", link)]
    episode = await save(db, episode, image_id=None)
    assert await _uses(db, episode) == []
    assert (await service.one(db, episode))["picture"] is None
    with pytest.raises(Problem) as caught:
        await save(db, episode, image_id=str(uuid.uuid4()))
    assert refused(caught) == (422, "episodes.image_not_found")


# --- saves, publishing and deleting ----------------------------------------------------------


async def test_a_stale_save_is_409_with_the_episode_now(db: AsyncSession) -> None:
    episode = await make(db, title="First")
    await save(db, episode, title="Second")
    with pytest.raises(Problem) as caught:
        await service.change(db, episode.id, 1, {"title": "Third"}, by=uuid.uuid4())
    assert refused(caught) == (409, "episodes.changed")
    assert caught.value.extra["episode"]["title"] == "Second"
    assert caught.value.extra["episode"]["version"] == 2


async def test_a_field_sent_as_null_is_left_as_it_is(db: AsyncSession) -> None:
    episode = await make(db, title="Pie", summary="Good.", date="2026-11-02")
    episode = await save(
        db, episode, title=None, summary=None, date=None, slug=None, video_url=None
    )
    assert (episode.title, episode.summary, episode.date, episode.video_id) == (
        "Pie",
        "Good.",
        date(2026, 11, 2),
        VIDEO,
    )
    episode = await save(db, episode, summary="", video_url="https://youtu.be/aqz-KE-bpKQ")
    assert (episode.summary, episode.video_id) == ("", "aqz-KE-bpKQ")


async def _document(db: AsyncSession, episode: Episode) -> str | None:
    found: str | None = await db.scalar(
        text("SELECT title FROM kernel_search_document WHERE content_id = :id"),
        {"id": episode.id},
    )
    return found


async def test_publishing_shows_it_a_save_updates_it_and_a_delete_takes_it_down(
    db: AsyncSession,
) -> None:
    """The kernel indexes it as it's published and unpublished (the contract
    suite's to see); a save and a delete are the module's. A deleted one's
    picture stays placed while it may come back from the trash (hook 15,
    `test_revisions.py`)."""
    image = await make_image(db)
    episode = await make(db, title="Pie", image_id=str(image))
    by = await make_person(db)
    assert await service.live(db, episode.slug) is None
    await service.publish(db, episode.id, None, by=by)
    await db.commit()
    assert await service.live(db, episode.slug) is not None
    episode = await save(db, episode, title="Better pie")
    assert await _document(db, episode) == "Better pie"
    assert (await service.one(db, episode))["path"] == f"/episodes/{episode.slug}"
    await service.unpublish(db, episode.id, by=by)
    await db.commit()
    assert await service.live(db, episode.slug) is None
    await service.publish(db, episode.id, None, by=by)
    await service.remove(db, episode.id, by=by)
    await db.commit()
    assert await _document(db, episode) is None
    assert [each[0] for each in await _uses(db, episode)] == [image]
    with pytest.raises(Problem) as caught:
        await service.get(db, episode.id)
    assert refused(caught) == (404, "episodes.episode_not_found")


async def test_an_episode_is_scheduled_for_a_time_with_its_zone(db: AsyncSession) -> None:
    episode, by = await make(db), await make_person(db)
    for wrong in ("tomorrow", "2099-01-01T09:00:00"):
        with pytest.raises(Problem) as caught:
            await service.publish(db, episode.id, wrong, by=by)
        assert refused(caught) == (422, "kernel.invalid_request")
    at = clock.now() + timedelta(days=3)
    await service.publish(db, episode.id, at.isoformat(), by=by)
    shown = await service.one(db, episode)
    assert (shown["status"], shown["publish_at"], shown["path"]) == (
        "scheduled",
        at.isoformat(),
        None,
    )


# --- the lists -------------------------------------------------------------------------------


async def test_the_lists_run_newest_date_first_a_page_at_a_time(
    db: AsyncSession, pantry: Pantry
) -> None:
    dish = pantry.dishes.add("Tart")
    about = {"type": "pantry.dish", "id": str(dish)}
    days = ("2026-11-02", "2026-12-14", "2026-12-14", "2026-10-01")
    made = [await make(db, live=True, about=about, date=day) for day in days]
    await make(db, about=about)  # a draft
    await make(db, live=True, about={"type": "pantry.dish", "id": str(pantry.dishes.add("Pie"))})
    same_day = sorted((made[1].id, made[2].id), reverse=True)
    expected = [str(each) for each in (*same_day, made[0].id, made[3].id)]

    seen: list[str] = []
    cursor = None
    while True:
        page = await service.page_of(db, about=("pantry.dish", dish), cursor=cursor, limit=3)
        seen.extend(each["id"] for each in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == expected
    newest = await service.newest(db, about=("pantry.dish", dish), limit=2)
    assert [str(each.id) for each in newest] == expected[:2]
    for wrong in ("nonsense", "2026-12-14", "2026-12-14~not-an-id", "x~" + expected[0]):
        with pytest.raises(Problem) as caught:
            await service.page_of(db, cursor=wrong)
        assert refused(caught) == (422, "kernel.invalid_request")


async def test_a_page_asks_for_its_things_once_a_type(db: AsyncSession, pantry: Pantry) -> None:
    dishes = [pantry.dishes.add(f"Dish {n}") for n in range(3)]
    made = [
        await make(db, live=True, about={"type": "pantry.dish", "id": str(each)}) for each in dishes
    ]
    pantry.dishes.asked.clear()
    await service.shown(db, made)
    assert [set(each) for each in pantry.dishes.asked] == [set(dishes)]


async def test_the_admins_search_takes_its_words_as_typed(db: AsyncSession) -> None:
    word = uuid.uuid4().hex[:10]
    sure = await make(db, title=f"100% {word}")
    await make(db, title=f"1000 {word}")
    page = await service.every(db, q=f"100% {word}", cursor=None)
    assert [each["id"] for each in page["items"]] == [str(sure.id)]
    page = await service.every(db, q=f" {word} ", cursor=None, limit=1)
    assert len(page["items"]) == 1
    rest = await service.every(db, q=word, cursor=page["next_cursor"], limit=1)
    assert len(rest["items"]) == 1
    assert rest["next_cursor"] is None
