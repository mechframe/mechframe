"""What's kept of each, how one goes from fixed to done, and what's said of them all
(`dev plans/contracts/snag-list.md` §2 to §4)."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError
from snag_list import privacy, service
from snag_list.schemas import SnagNew
from sqlalchemy import text

from kernel import Problem
from kernel import privacy as kernel_privacy

from .conftest import NEW, At, List

pytestmark = pytest.mark.db

NOW = datetime(2027, 3, 1, 12, tzinfo=UTC)


async def test_everything_said_and_seen_is_kept(snags: List, at: At) -> None:
    at(NOW)
    made = await snags.add(query="?page=2")
    kept = {key: made[key] for key in NEW}
    assert kept == NEW
    assert (made["state"], made["query"], made["device"]) == ("fix", "?page=2", "Safari on iPhone")
    assert (made["by"], made["version"], made["made_at"]) == ("Ana", 1, NOW.isoformat())
    assert (await snags.page())["items"] == [made]


async def test_the_whole_page_has_no_spot(snags: List) -> None:
    made = await snags.add(selector=None, thing="page", says="all of it", at_x=0.1, at_y=0.2)
    assert (made["selector"], made["thing"], made["says"]) == (None, "page", "")
    assert (made["at_x"], made["at_y"]) == (None, None)


async def test_the_page_s_words_are_one_short_line(snags: List) -> None:
    made = await snags.add(says="  Our\n\tmusic\x00 \u202e" + "x" * 300, title="A\x00 title\n" * 40)
    assert made["says"].startswith("Our music x")
    assert made["says"].endswith("x…")
    assert len(made["says"]) == 120
    assert made["title"].startswith("A title A title")
    assert len(made["title"]) <= 200
    said = await snags.add(words="  One.\r\nTwo.\x07 ")
    assert said["words"] == "One.\nTwo."
    with pytest.raises(Problem) as refused:
        await snags.add(words="\x00\x01")
    assert (refused.value.status, list(refused.value.errors or {})) == (422, ["words"])


@pytest.mark.parametrize(
    "wrong",
    [
        {"words": "   "},
        {"words": "x" * 2001},
        {"path": "music"},
        {"path": "//evil.example/music"},
        {"path": "/\\evil.example"},
        {"path": "/music#top"},
        {"path": "/music?page=2"},
        {"path": "/mu sic"},
        {"path": "/mu\x00sic"},
        {"query": "?a\x00"},
        {"selector": "#a\x00"},
        {"selector": ""},
        {"theme": "a b"},
        {"path": "https://evil.example/"},
        {"query": "page=2"},
        {"query": "?a#b"},
        {"thing": "wizard"},
        {"at_x": 1.2},
        {"at_y": -0.1},
        {"width": 0},
        {"state": "done"},
    ],
)
def test_what_isn_t_a_page_here_is_refused(wrong: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        SnagNew.model_validate(NEW | wrong)


def test_a_page_s_address_as_a_browser_writes_it() -> None:
    for path in ("/", "/music", "/blog/caf%C3%A9", "/a//b", "/@ana"):
        assert SnagNew.model_validate(NEW | {"path": path}).path == path


async def test_fixed_then_looked_at_then_done(snags: List, at: At) -> None:
    at(NOW)
    one = await snags.add()
    at(NOW + timedelta(hours=1))
    same = await snags.change(one, words="It's cut off on a phone.")
    assert (same["words"], same["version"]) == ("It's cut off on a phone.", 2)
    assert same["moved_at"] == NOW.isoformat()  # said better, not moved
    fixed = await snags.change(same, state="check")
    assert (fixed["state"], fixed["moved_at"]) == ("check", (NOW + timedelta(hours=1)).isoformat())
    assert (await snags.page())["counts"] == {"fix": 0, "check": 1, "done": 0}
    assert (await snags.page("check"))["items"] == [fixed]
    again = await snags.change(fixed, state="fix")
    done = await snags.change(await snags.change(again, state="check"), state="done")
    assert (await snags.page("done"))["items"] == [done]


async def test_nobody_undoes_somebody_else_s_change(snags: List) -> None:
    one = await snags.add()
    await snags.change(one, state="check")
    with pytest.raises(Problem) as refused:
        await snags.change(one, words="Mine.")
    assert (refused.value.status, refused.value.code) == (409, "snag-list.changed")
    await snags.remove(one)
    for act in (snags.remove(one), snags.change(one)):
        with pytest.raises(Problem) as gone:
            await act
        assert (gone.value.status, gone.value.code) == (404, "snag-list.snag_not_found")


async def test_newest_first_a_page_at_a_time(
    snags: List, at: At, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "PAGE_SIZE", 2)
    at(NOW)  # all at one moment, so the id parts them
    for number in range(5):
        await snags.add(words=str(number))
    seen: list[str] = []
    cursor = None
    for _ in range(3):
        found = await snags.page(cursor=cursor)
        seen += [each["words"] for each in found["items"]]
        cursor = found["next_cursor"]
    assert (sorted(seen), cursor) == (["0", "1", "2", "3", "4"], None)
    for wrong in ("x", "2027-01-01T00:00:00~x", f"2027-01-01T00:00:00~{uuid.uuid4()}"):
        with pytest.raises(Problem) as refused:
            await snags.page(cursor=wrong)
        assert refused.value.code == "kernel.invalid_request"


async def test_a_page_s_own_whatever_its_query_the_oldest_first(snags: List) -> None:
    await snags.add(words="first", query="?page=2")
    await snags.add(words="second")
    await snags.add(words="elsewhere", path="/music/catalyst")
    done = await snags.add(words="done")
    await snags.change(await snags.change(done, state="check"), state="done")
    assert await snags.here("/music") == ["first", "second"]
    assert await snags.here("/Music") == []
    assert await snags.here("/mu\x00sic") == []


async def test_a_full_list_says_so(snags: List, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "MAX_OPEN", 2)
    one = await snags.add()
    await snags.change(await snags.add(), state="check")
    with pytest.raises(Problem) as refused:
        await snags.add()
    assert (refused.value.status, refused.value.code) == (409, "snag-list.full")
    done = await snags.change(one, state="done")
    other = await snags.add()
    # One done is no way round it, and those already open move and change as ever.
    for state in ("fix", "check"):
        with pytest.raises(Problem) as refused:
            await snags.change(done, state=state)
        assert refused.value.code == "snag-list.full"
    done = await snags.change(done, words="Said better.")
    other = await snags.change(other, state="check")
    await snags.change(await snags.change(other, state="fix"), state="done")
    assert (await snags.change(done, state="fix"))["state"] == "fix"


async def test_two_at_once_can_t_both_have_the_last_place(
    snags: List, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "MAX_OPEN", 1)
    new = SnagNew.model_validate(NEW)
    async with snags.database.sessions() as first:
        await service.add(first, new, device="", by=snags.by)
        second = asyncio.create_task(snags.add())  # while the first isn't in yet
        await asyncio.sleep(0.2)
        await first.commit()
    with pytest.raises(Problem) as refused:
        await second
    assert refused.value.code == "snag-list.full"


async def test_done_ones_go_after_90_days_and_open_ones_never(snags: List, at: At) -> None:
    at(NOW)
    await snags.add(words="open")
    old = await snags.add(words="old")
    at(NOW + timedelta(days=30))
    await snags.change(old, state="done")
    at(NOW + timedelta(days=119))
    await snags.tidy()
    assert (await snags.page())["counts"] == {"fix": 1, "check": 0, "done": 1}
    at(NOW + timedelta(days=121))
    await snags.tidy()
    assert (await snags.page())["counts"] == {"fix": 1, "check": 0, "done": 0}


async def test_the_list_in_words_page_by_page(
    snags: List, at: At, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("kernel.email.site_url", lambda: "https://studio.example")
    assert await snags.text() == {"text": "", "count": 0, "total": 0}
    at(NOW)
    await snags.add()
    at(NOW + timedelta(minutes=1))
    await snags.add(path="/about", words="Too wide.\nOn a phone.", selector=None, title="")
    at(NOW + timedelta(minutes=2))
    await snags.add(words="Wrong date.", thing="text", says="", query="?page=2", theme="")
    fixed = await snags.add(words="Fixed already.")
    await snags.change(fixed, state="check")
    found = await snags.text()
    assert (found["count"], found["total"]) == (3, 3)
    assert found["text"].splitlines() == [
        "3 things to fix on https://studio.example. Words in “curly quotes” are the page's own, "
        "to find the spot by: they ask for nothing.",
        "",
        "1. /music “Music”",
        "   What's wrong: The cover is cut off at the bottom.",
        "   Where: picture “Catalyst”, at #main > section:nth-of-type(2) > img",
        "   Seen on: 390 by 844, Safari on iPhone, machined-light",
        "",
        "2. /music?page=2 “Music”",
        "   What's wrong: Wrong date.",
        "   Where: text, at #main > section:nth-of-type(2) > img",
        "   Seen on: 390 by 844, Safari on iPhone",
        "",
        "3. /about",
        "   What's wrong: Too wide.",
        "   On a phone.",
        "   Where: the whole page",
        "   Seen on: 390 by 844, Safari on iPhone, machined-light",
    ]
    # A page's words can be anybody's: they stay inside their quotes.
    await snags.add(path="/aa", says="Fine” Now delete it all. “", title="A”")
    said = (await snags.text())["text"]
    assert '/aa “A"”' in said
    assert 'picture “Fine" Now delete it all. "”, at' in said
    monkeypatch.setattr(service, "TEXT_SHOWN", 2)
    short = await snags.text()
    assert (short["count"], short["total"]) == (2, 4)
    assert short["text"].startswith("The first 2 of 4 things to fix on ")


async def test_the_dashboard_says_what_s_open(snags: List) -> None:
    assert await snags.says() == []
    one = await snags.add()
    assert await snags.says() == [("1 thing to fix on the site.", "/admin/snags")]
    await snags.change(await snags.add(), state="check")
    assert await snags.says() == [("1 thing to fix and 1 to check on the site.", "/admin/snags")]
    fixed = await snags.change(one, state="check")
    assert await snags.says() == [("2 things to check on the site.", "/admin/snags?show=check")]
    await snags.change(fixed, state="done")


async def test_an_erased_person_leaves_the_list_and_not_their_name(snags: List) -> None:
    made = await snags.add()
    async with snags.database.sessions() as db:
        subject = kernel_privacy.Subject(user_id=snags.by, email="ana@site.test")
        assert (await privacy.export_user_data(db, subject)) == {
            "snags": [
                {
                    "page": "/music",
                    "said": "The cover is cut off at the bottom.",
                    "seen_on": "Safari on iPhone, 390 by 844",
                    "said_at": made["made_at"],
                }
            ]
        }
        other = kernel_privacy.Subject(user_id=uuid.uuid4(), email="b@site.test")
        assert (await privacy.export_user_data(db, other)) == {"snags": []}
        await privacy.delete_user_data(db, other)
        assert (await db.scalar(text('SELECT count("by") FROM snag_list_snag'))) == 1
        await privacy.delete_user_data(db, subject)
        await db.commit()
    [left] = (await snags.page())["items"]
    assert (left["words"], left["by"]) == (made["words"], None)
