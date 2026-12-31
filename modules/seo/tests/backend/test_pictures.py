"""The share pictures (contract §2 and §6): what one says and how it's set, when
one's made, redrawn, taken off and let go, and what a visitor's page then says."""

from __future__ import annotations

import io
from datetime import timedelta
from typing import Any

import pytest
from PIL import Image
from seo import pictures, service
from seo.models import SeoPicture
from seo.schemas import Colours
from sqlalchemy import func, select, text

from kernel import Problem, audit, clock, storage
from kernel import settings as kernel_settings
from kernel.server_copy import h1

from .conftest import CDN, DARK, Site, page

URL = "https://studio.test"


# --- what it says ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "says"),
    [
        ("About · Example Studio", "About\nExample Studio"),
        ("About | Example Studio", "About\nExample Studio"),
        ("About", "About\nExample Studio"),
        ("Example Studio", "Example Studio\nstudio.test"),
        ("The Example Studio", "The Example Studio\nExample Studio"),
        ("New  menu 🎉\nout now", "New menu out now\nExample Studio"),
        ("Čo je nové © 2027", "Čo je nové © 2027\nExample Studio"),
        ("日本の本", None),
        ("🎉", None),
        ("", None),
    ],
)
def test_a_picture_says_the_title_and_whose_it_is(title: str, says: str | None) -> None:
    assert pictures.says(title, "Example Studio", URL) == says


def test_a_site_named_in_letters_it_hasnt_gives_its_address() -> None:
    assert pictures.says("About", "日本", URL) == "About\nstudio.test"


@pytest.mark.parametrize(
    ("title", "lines"),
    [("About", 1), ("How we cook the best sourdough in a small kitchen", 3), ("long " * 60, 6)],
)
def test_a_title_is_set_in_lines_that_fit(title: str, lines: int) -> None:
    held, size = pictures.lines(title)
    assert len(held) == lines
    assert pictures.SMALLEST <= size <= pictures.LARGEST
    assert all(pictures._advance(line) * size <= pictures.ROOM for line in held)
    assert len(held) * size * pictures.LEADING <= pictures.DEPTH


def test_a_word_longer_than_a_line_is_broken_and_too_many_lines_are_cut() -> None:
    held, size = pictures.lines("w" * 90)
    assert (len(held), size) == (4, pictures.SMALLEST)
    assert "".join(held) == "w" * 90
    assert pictures.lines("long " * 60)[0][-1].endswith("…")


async def test_it_is_a_png_of_the_size_shares_take_in_the_colours_given() -> None:
    drawn = await pictures.png("Salt & <pepper>\nExample Studio", DARK)
    with Image.open(io.BytesIO(drawn)) as made:
        assert (made.format, made.size) == ("PNG", (1200, 630))
        plain = made.convert("RGB")
        assert plain.getpixel((1190, 620)) == (13, 13, 16)
        assert plain.getpixel((5, 300)) == (255, 176, 0)


def test_a_foot_too_long_is_cut() -> None:
    assert "…" in pictures.drawing(f"About\n{'Name ' * 30}", DARK)


# --- one for one page -----------------------------------------------------------------------------


async def _make(site: Site, path: str, colours: Colours = DARK) -> dict[str, Any]:
    async with site.database.sessions() as db:
        found = await service.make(db, path, colours, by=None)  # type: ignore[arg-type]
        await db.commit()
        return found


async def _off(site: Site, path: str) -> dict[str, Any]:
    async with site.database.sessions() as db:
        found = await service.take_off(db, path, by=None)  # type: ignore[arg-type]
        await db.commit()
        return found


@pytest.mark.db
async def test_one_is_made_shown_to_visitors_and_taken_off(site: Site) -> None:
    site.held["/about"] = page(image=None)
    await site.look()
    found = await _make(site, "/about")
    assert (found["image_from"], found["faults"]) == ("made", [])
    made = await site.made("/about")
    assert made is not None
    assert found["image"] == f"{CDN}/{made.storage_key}"
    assert (made.says, made.by_rule) == ("About us\nExample Studio", False)
    head = await site.head("/about")
    assert f'<meta property="og:image" content="{found["image"]}" data-made />' in head
    assert 'og:image:width" content="1200"' in head

    off = await _off(site, "/about")
    assert (off["image_from"], off["faults"]) == (None, ["picture"])
    assert "data-made" not in await site.head("/about")
    assert made.storage_key in site.bucket.files  # links shared already still show it
    async with site.database.sessions() as db:
        actions = await db.scalars(
            select(audit.AuditEvent.action)
            .where(audit.AuditEvent.target_id == str(made.id))
            .order_by(audit.AuditEvent.id)
        )
        assert list(actions) == ["seo.picture.made", "seo.picture.removed"]


@pytest.mark.db
async def test_one_isnt_made_over_a_pages_own(site: Site) -> None:
    await site.look()
    with pytest.raises(Problem) as refused:
        await _make(site, "/about")
    assert refused.value.code == "seo.has_picture"
    # And one made before the page had its own steps aside.
    site.held["/about"] = page(image=None)
    await _make(site, "/about")
    site.held["/about"] = page()
    assert "/own.png" in await site.head("/about")


@pytest.mark.db
@pytest.mark.parametrize(
    ("state", "code"),
    [
        ("off", "seo.storage_off"),
        ("fails", "seo.picture_failed"),
        ("letters", "seo.cannot_draw"),
        ("closed", "seo.cannot_draw"),
        ("unknown", "seo.page_not_found"),
    ],
)
async def test_one_that_cant_be_made_says_why_and_leaves_nothing(
    site: Site, state: str, code: str
) -> None:
    site.held["/about"] = page("日本" if state == "letters" else "About us", image=None)
    await site.look()
    if state == "closed":
        site.held["/about"] = None
    site.bucket.on, site.bucket.fails = state != "off", state == "fails"
    with pytest.raises(Problem) as refused:
        await _make(site, "/nowhere" if state == "unknown" else "/about")
    assert refused.value.code == code
    assert await site.made("/about") is None
    assert site.bucket.files == {}


@pytest.mark.db
async def test_taking_off_one_that_isnt_there_is_a_404(site: Site) -> None:
    await site.look()
    with pytest.raises(Problem) as refused:
        await _off(site, "/about")
    assert refused.value.code == "seo.no_picture"


# --- the rule ----------------------------------------------------------------------------------------


@pytest.mark.db
async def test_the_rule_makes_one_for_each_page_with_none(site: Site) -> None:
    site.held |= {"/about": page(image=None), "/more/new": page("日本", image=None)}
    await site.look()
    assert await site.made("/about") is None  # off until somebody turns it on
    await site.rule(True)
    assert (await site.site())["pictures"] | {"colours": None} == {
        "on": True,
        "colours": None,
        "made": 0,
        "waiting": 1,
        "can": True,
    }
    await site.work()
    made = await site.made("/about")
    assert made is not None
    assert (made.by_rule, made.colours) == (True, DARK.model_dump())
    assert await site.made("/") is None  # it has its own
    assert await site.made("/more/new") is None  # letters the typeface hasn't
    pictured = (await site.site())["pictures"]
    assert (pictured["made"], pictured["waiting"]) == (1, 0)
    assert await site.faults("/about") == []


@pytest.mark.db
async def test_a_title_that_changes_is_drawn_again_in_its_own_colours(site: Site) -> None:
    site.held["/about"] = page(image=None)
    await site.look()
    await _make(site, "/about", Colours())
    first = await site.made("/about")
    site.held["/about"] = page("About the studio", image=None)
    await site.look()
    second = await site.made("/about")
    assert first is not None
    assert second is not None
    assert second.says == "About the studio\nExample Studio"
    assert (second.by_rule, second.colours) == (False, Colours().model_dump())
    assert second.storage_key != first.storage_key
    assert set(site.bucket.files) == {first.storage_key, second.storage_key}


@pytest.mark.db
async def test_new_colours_redraw_the_rules_own_and_no_other(site: Site) -> None:
    site.held |= {"/about": page(image=None), "/more/mine": page("Mine", image=None)}
    await site.look()
    await _make(site, "/more/mine", Colours())
    await site.rule(True, Colours())
    await site.work()
    await site.rule(True, DARK)
    await site.work()
    theirs, mine = await site.made("/about"), await site.made("/more/mine")
    assert theirs is not None
    assert mine is not None
    assert (theirs.colours, mine.colours) == (DARK.model_dump(), Colours().model_dump())


@pytest.mark.db
async def test_off_takes_the_rules_pictures_off_and_leaves_the_others(site: Site) -> None:
    site.held |= {"/about": page(image=None), "/more/mine": page("Mine", image=None)}
    await site.look()
    await _make(site, "/more/mine")
    await site.rule(True)
    await site.work()
    await site.rule(False)
    assert await site.made("/about") is None
    assert await site.made("/more/mine") is not None
    await site.work()
    assert await site.faults("/about") == ["picture"]


@pytest.mark.db
async def test_turned_off_while_a_picture_is_on_its_way_none_is_put_in_use(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    site.held |= {"/about": page(image=None)}
    await site.look()
    await site.rule(True)
    keep = storage.put

    async def turned_off_meanwhile(key: str, data: bytes, **how: Any) -> storage.StoredFile:
        await site.rule(False)
        return await keep(key, data, **how)

    monkeypatch.setattr(storage, "put", turned_off_meanwhile)
    await site.work()
    assert await site.made("/about") is None
    assert site.bucket.files == {}


@pytest.mark.db
async def test_a_page_whose_picture_was_taken_off_is_left_alone_by_the_rule(site: Site) -> None:
    site.held["/about"] = page(image=None)
    await site.look()
    await site.rule(True)
    await site.work()
    await _off(site, "/about")
    await site.look()
    assert await site.made("/about") is None
    await _make(site, "/about")  # until somebody asks for one
    assert await site.made("/about") is not None


@pytest.mark.db
async def test_the_rule_needs_a_bucket_and_its_form_is_its_own(site: Site) -> None:
    site.bucket.on = False
    assert (await site.site())["pictures"]["can"] is False
    with pytest.raises(Problem) as refused:
        await site.rule(True)
    assert refused.value.code == "seo.storage_off"
    async with site.database.sessions() as db:
        with pytest.raises(Problem) as elsewhere:
            await kernel_settings.save(db, "seo", {"make_pictures": True}, version=0)
        assert elsewhere.value.errors == {"make_pictures": ["Change it on SEO."]}


@pytest.mark.db
async def test_a_store_that_fails_leaves_the_page_for_the_next_look(site: Site) -> None:
    site.held["/about"] = page(image=None)
    await site.look()
    await site.rule(True)
    site.bucket.fails = True
    await site.work()
    assert await site.made("/about") is None
    site.bucket.fails = False
    await site.look()
    assert await site.made("/about") is not None


@pytest.mark.db
async def test_drawing_hands_on_when_its_time_is_up_and_stops_when_its_turned_off(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    site.held["/about"] = page(image=None)
    await site.look()
    await site.rule(True)
    monkeypatch.setattr(service, "DRAWS_FOR", -1.0)
    await service.draw(site.database.sessions)
    assert await site.made("/about") is None
    async with site.database.sessions() as db:
        left = await db.scalar(
            text(
                "SELECT count(*) FROM kernel_job WHERE name = 'seo.draw' AND state = 'queued' "
                "AND key LIKE 'draw after %'"
            )
        )
    assert left == 1

    monkeypatch.setattr(service, "DRAWS_FOR", 600.0)
    real = service._wants

    def turned_off_since(rule: Any) -> Any:
        return real(rule.model_copy(update={"make_pictures": True}))

    monkeypatch.setattr(service, "_wants", turned_off_since)
    await site.rule(False)
    await service.draw(site.database.sessions)
    assert await site.made("/about") is None


@pytest.mark.db
async def test_a_page_gone_as_its_drawn_leaves_no_file(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    site.held["/about"] = page(image=None)
    await site.look()
    await site.rule(True)

    async def gone(db: object, path: str) -> dict[str, Any]:
        raise Problem("seo.page_not_found", 404, "It's gone.")

    monkeypatch.setattr(service, "look_at", gone)
    await service.draw(site.database.sessions)
    assert await site.made("/about") is None
    assert site.bucket.files == {}


# --- letting go --------------------------------------------------------------------------------------


@pytest.mark.db
async def test_old_files_go_after_their_time_and_a_page_back_soon_keeps_its_own(
    site: Site,
) -> None:
    site.held |= {"/about": page(image=None), "/more/gone": page("Gone", image=None)}
    await site.look()
    await _make(site, "/about", Colours())
    await _make(site, "/about", DARK)
    await _make(site, "/more/gone")
    held = site.held.pop("/more/gone")
    await site.look()

    async def later(days: int) -> int:
        clock.advance(timedelta(days=days).total_seconds())
        try:
            await service.clear(site.database.sessions)
        finally:
            clock.reset()
        return len(site.bucket.files)

    assert await later(29) == 3
    site.held["/more/gone"] = held
    await site.look()
    assert (await site.row("/more/gone"))["image_from"] == "made"  # as it was before
    async with site.database.sessions() as db:
        await db.execute(text("UPDATE seo_picture SET seen_at = now() + interval '1 year'"))
        await db.commit()
    assert await later(89) == 3
    site.bucket.fails = True
    assert await later(91) == 3  # the store said no: tried again tomorrow
    site.bucket.fails = False
    assert await later(91) == 2
    async with site.database.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(SeoPicture)) == 2


@pytest.mark.db
async def test_a_picture_in_use_with_storage_off_leaves_the_page_its_card(site: Site) -> None:
    site.held["/about"] = page(image=None, words=[h1("About")])
    await site.look()
    await _make(site, "/about")
    site.bucket.on = False
    assert "og:image" not in await site.head("/about")
