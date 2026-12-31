"""A look and the asks after it, on a small site of its own (contract §2, §3 and §6): what
each address comes out as, when it's believed, and what the page then has to say."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

import pytest
from link_check import asking, service
from link_check.models import Link, Look
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import OperationalError

from harness.fake_outside import Says
from kernel import Problem, clock, jobs, server_copy
from kernel.server_copy import Moved

from .conftest import DAY, Site, a, at, img, page

pytestmark = pytest.mark.db


async def _due(site: Site, address: str) -> timedelta:
    async with site.database.sessions() as db:
        when = await db.scalar(select(Link.due_at).where(Link.address == address))
    assert when is not None
    found: timedelta = when - clock.now()
    return found


async def _jobs(site: Site, name: str) -> int:
    async with site.database.sessions() as db:
        return await db.scalar(  # type: ignore[no-any-return]
            text("SELECT count(*) FROM kernel_job WHERE name = :n AND state = 'queued'"),
            {"n": name},
        )


# --- this site's own --------------------------------------------------------------------------


async def test_this_site_s_own_addresses_are_read_with_no_request(site: Site) -> None:
    site.held |= {
        "/": page(
            a("/about"),
            a("/nowhere"),
            a("/more/old"),
            a("/more/round"),
            a("/more/broken"),
            a("/admin/links"),
            a("/sign-in"),
            a("/more/hidden"),
            title="Home",
        ),
        "/more/old": Moved("/about?from=old#team"),
        "/more/round": Moved("/more/round-again"),
        "/more/round-again": Moved("/more/round"),
        "/more/broken": RuntimeError("no"),
        "/more/hidden": page(),
    }
    site.unlisted |= {
        "/more/old",
        "/more/round",
        "/more/round-again",
        "/more/broken",
        "/more/hidden",
    }
    await site.look()
    assert await site.stands() == {
        "/nowhere": ("broken", "no_page"),
        "/more/round": ("broken", "loops"),
        "/more/broken": ("broken", "breaks"),
        "/about": ("good", None),
        "/more/old": ("good", None),
        "/more/hidden": ("good", None),
        "/admin/links": ("good", None),
        "/sign-in": ("good", None),
    }
    assert site.web.asked == []


async def test_a_move_to_an_address_as_it_s_spelled_in_a_link_is_followed(site: Site) -> None:
    site.held |= {
        "/about": page(a("/more/old"), a("/more/odd"), a("/more/100%2525/"), a("/more/a%2520b")),
        "/more/old": Moved("/more/caf%C3%A9?from=old"),
        "/more/a%20b": Moved("/more/a%20b"),  # to "/more/a b", which it only looks like
        "/more/a b": page(),
        "/more/odd": Moved("/more/100%2525"),  # decoded once
        "/more/café": page(),
        "/more/100%25": page(),
    }
    site.unlisted |= set(site.held) - {"/", "/about"}
    await site.look()
    assert await site.stands() == dict.fromkeys(
        ("/more/old", "/more/odd", "/more/100%25/", "/more/a%20b"), ("good", None)
    )


async def test_an_old_address_that_was_sent_on_is_no_broken_link(site: Site) -> None:
    site.held |= {
        "/": page(a("/more/tickets"), title="Home"),
        "/more/tickets": Moved("https://tickets.example/studio", away=True),
    }
    site.unlisted.add("/more/tickets")
    await site.look()
    assert await site.stands() == {"/more/tickets": ("good", None)}
    assert site.web.asked == []


async def test_a_picture_on_this_site_has_to_be_one(site: Site) -> None:
    site.held["/about"] = page(img("/about"), img("/gone.png"), image="/shared.png")
    await site.look()
    assert await site.stands() == {
        "/about": ("broken", "not_picture"),
        "/gone.png": ("broken", "no_page"),
        "/shared.png": ("broken", "no_page"),
    }
    assert [use["kind"] for use in (await site.one("/shared.png"))["uses"]] == ["share"]


async def test_a_link_fixed_on_its_page_goes_from_the_list(site: Site) -> None:
    site.held |= {"/": page(a("/nowhere")), "/about": page(a("/nowhere"))}
    await site.look()
    assert (await site.one("/nowhere"))["pages"] == 2
    site.held["/"] = page(a("/about"))
    await site.look()
    assert (await site.one("/nowhere"))["pages"] == 1
    del site.held["/about"]  # a page that's gone takes its links with it
    await site.look()
    assert await site.stands() == {"/about": ("broken", "no_page")}


async def test_a_page_that_breaks_for_a_moment_keeps_its_links(site: Site) -> None:
    site.held["/about"] = page(a("/nowhere"))
    await site.look()
    await site.fine("/nowhere")
    site.held["/about"] = OperationalError("select", {}, Exception("gone away"))
    await site.look()
    assert (await site.one("/nowhere"))["fine"] is True


async def test_a_link_says_each_page_it_s_on_once(site: Site) -> None:
    site.held |= {
        "/": page(a("/nowhere", "Our hours"), title="Home"),
        "/about": page(a("/nowhere", "When?"), a("/nowhere"), img("/nowhere", "A clock")),
    }
    await site.look()
    found = await site.one("/nowhere")
    assert found["pages"] == 2
    assert (found["on"], found["says"]) == ("Home", "Our hours")
    assert [(use["path"], use["title"], use["kind"], use["says"]) for use in found["uses"]] == [
        ("/", "Home", "link", "Our hours"),
        ("/about", "About us", "link", "When?"),
        ("/about", "About us", "picture", "A clock"),
    ]


# --- other sites ------------------------------------------------------------------------------


async def test_each_kind_of_trouble_comes_out_as_the_contract_says(site: Site) -> None:
    video = "https://youtu.be/dQw4w9WgXcQ"
    song = "https://soundcloud.com/somebody/a-song"
    names = ("good", "gone", "no_site", "expired", "round", "turned", "trouble", "slow", "down")
    site.held["/about"] = page(
        *(a(at(name)) for name in names),
        a("http://192.168.1.4/cam"),
        a(video),
        a(song),
        img("https://pictures.example/loaf.png"),
    )
    site.says(
        gone=404,
        no_site=Says(error="no_host"),
        expired=Says(error="certificate"),
        round=Says(to=at("round")),
        turned=403,
        trouble=502,
        slow=Says(error="slow"),
        down=Says(error="refused"),
    )
    youtube = (
        "https://www.youtube.com/oembed?format=json"
        "&url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3DdQw4w9WgXcQ"
    )
    soundcloud = (
        "https://soundcloud.com/oembed?format=json"
        "&url=https%3A%2F%2Fsoundcloud.com%2Fsomebody%2Fa-song"
    )
    site.web.answers |= {
        youtube: Says(status=404),
        soundcloud: Says(status=403),
        "https://pictures.example/loaf.png": Says(kind="text/html"),
    }
    await site.checked()
    assert await site.stands() == {
        at("gone"): ("broken", "gone"),
        at("no_site"): ("broken", "no_site"),
        at("expired"): ("broken", "certificate"),
        at("round"): ("broken", "loops"),
        "http://192.168.1.4/cam": ("broken", "private"),
        video: ("broken", "unplayable"),
        song: ("broken", "kept"),
        "https://pictures.example/loaf.png": ("broken", "not_picture"),
        at("turned"): ("unsure", "turned_away"),
        at("trouble"): ("unsure", "their_trouble"),
        at("slow"): ("unsure", "unclear"),
        at("down"): ("unsure", "down"),
        at("good"): ("good", None),
    }
    counts = await site.summary()
    assert (counts["links"], counts["broken"], counts["unsure"]) == (13, 8, 4)
    assert (counts["pages"], counts["fine"], counts["waiting"]) == (2, 0, 0)


async def test_a_page_that_s_gone_is_asked_twice_before_anyone_hears(site: Site) -> None:
    site.held["/about"] = page(a(at("gone")))
    site.says(gone=404)
    await site.look()
    assert await site.stands() == {at("gone"): ("new", None)}
    await site.ask()
    assert await site.stands() == {at("gone"): ("new", None)}
    assert await _due(site, at("gone")) == pytest.approx(
        timedelta(minutes=1), abs=timedelta(seconds=5)
    )
    assert await _jobs(site, service.ASK) == 2  # the look's own call, and the next in a minute
    asked = len(site.web.asked)
    await site.ask()
    assert len(site.web.asked) == asked  # not before its minute
    site.says(gone=200)
    clock.advance(61)
    await site.ask()
    assert await site.stands() == {at("gone"): ("good", None)}


async def test_a_name_with_an_emoji_in_it_stops_nothing(site: Site) -> None:
    emoji = "https://xn--ls8h.example/"
    site.held["/about"] = page(a(emoji), a(at("shop")))
    await site.checked()
    assert await site.stands() == {emoji: ("good", None), at("shop"): ("good", None)}


async def test_only_what_s_sure_counts_towards_broken(site: Site) -> None:
    round_ = at("round")
    site.held["/about"] = page(a(round_))
    site.says(round=Says(to=round_, cookie=True))  # a browser may well get in
    await site.look()
    await site.ask()
    assert await site.stands() == {round_: ("unsure", "loops")}
    clock.advance(2 * DAY)
    site.says(round=Says(to=round_))
    await site.ask()  # the first time it's sure
    assert await site.stands() == {round_: ("unsure", "loops")}
    assert timedelta(0) < await _due(site, round_) <= service.AGAIN
    clock.advance(61)
    await site.ask()
    assert await site.stands() == {round_: ("broken", "loops")}


async def test_a_site_that_s_down_has_two_days(site: Site) -> None:
    site.held["/about"] = page(a(at("down")), a(at("good")))
    site.says(down=Says(error="refused"))
    stood = []
    for _ in range(4):
        await site.checked()
        stood.append((await site.stands())[at("down")][0])
        clock.advance(DAY)
    assert stood == ["unsure", "unsure", "broken", "broken"]
    # Another trouble starts from the beginning, and says since when.
    site.says(down=503)
    await site.checked()
    found = await site.one(at("down"))
    assert (found["state"], found["why"]) == ("unsure", "their_trouble")


async def test_with_no_network_here_no_other_site_is_called_down(site: Site) -> None:
    site.held["/about"] = page(a(at("one")), a(at("two")))
    site.says(one=Says(error="refused"), two=Says(error="no_host"))
    for _ in range(4):
        await site.checked()
        clock.advance(DAY)
    assert await site.stands() == {at("one"): ("unsure", "down"), at("two"): ("unsure", "no_site")}
    site.held["/"] = page(a(at("three")))  # one that answers says the network is here
    await site.checked()
    clock.advance(DAY)
    await site.checked()
    assert await site.stands() == {
        at("one"): ("broken", "down"),
        at("two"): ("broken", "no_site"),
        at("three"): ("good", None),
    }


async def test_a_network_that_went_since_calls_no_other_site_down(site: Site) -> None:
    """The good one answered after the first trouble, and nothing has since: what's
    asked first is one that was good, so days with no network here prove nothing."""
    site.held["/about"] = page(a(at("one")), a(at("two")), a(at("good")))
    site.says(one=Says(error="refused"))
    await site.checked()
    assert (await site.stands())[at("one")] == ("unsure", "down")
    site.says(good=Says(error="refused"), two=Says(error="refused"))
    for _ in range(4):
        clock.advance(DAY)
        await site.checked()
    assert (await site.stands())[at("one")] == ("unsure", "down")
    site.says(good=200)
    clock.advance(DAY)
    await site.checked()
    assert (await site.stands())[at("one")] == ("broken", "down")
    # Said already, it stays said through another day with none.
    site.says(good=Says(error="refused"))
    clock.advance(DAY)
    await site.checked()
    assert (await site.stands())[at("one")] == ("broken", "down")


async def test_only_a_site_that_seems_down_has_a_good_one_asked_first(site: Site) -> None:
    site.held["/about"] = page(a(at("gone")), a(at("down")), a(at("good")), a(at("better")))
    site.says(gone=404, down=Says(error="refused"))
    await site.checked()
    site.web.asked.clear()
    clock.advance(DAY)
    await site.checked()
    asked = [each.split()[1] for each in site.web.asked]
    assert asked[0] in (at("good"), at("better"))  # one that answers is enough
    assert set(asked[1:]) == {at("down"), at("gone")}
    site.held["/about"] = page(a(at("gone")), a(at("good")), a(at("better")))
    clock.advance(DAY)
    site.web.asked.clear()
    await site.checked()
    assert {each.split()[1] for each in site.web.asked} == {at("gone")}


async def test_a_good_link_waits_a_week_and_trouble_a_day(site: Site) -> None:
    site.held["/about"] = page(a(at("good")), a(at("turned")), a(at("gone")))
    site.says(turned=403, gone=404)
    await site.checked()
    near = timedelta(hours=2)
    assert await _due(site, at("good")) == pytest.approx(timedelta(days=7), abs=near)
    assert await _due(site, at("turned")) == pytest.approx(timedelta(days=1), abs=near)
    assert await _due(site, at("gone")) == pytest.approx(timedelta(days=1), abs=near)
    site.web.asked.clear()
    clock.advance(DAY)  # the next day's look finds the troubled ones due
    await site.checked()
    assert {each.split()[1] for each in site.web.asked} == {at("turned"), at("gone")}


async def test_more_than_a_job_takes_are_the_next_ones(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "BATCH", 2)
    names = ["a", "b", "c", "d", "e"]
    site.held["/about"] = page(*(a(at(name)) for name in names))
    await site.look()
    assert (await site.summary())["waiting"] == 5
    left = []
    for _ in range(3):
        await site.ask()
        left.append((await site.summary())["waiting"])
    assert left == [3, 1, 0]
    assert sorted(site.web.asked) == [f"HEAD {at(name)}" for name in names]


async def test_only_one_job_asks_at_a_time(site: Site) -> None:
    site.held["/about"] = page(a(at("good")))
    await site.look()
    async with site.database.sessions() as db:
        await db.execute(update(Look).values(asking_at=clock.now()))
        await db.commit()
    await site.ask()
    assert site.web.asked == []
    clock.advance(service.ASK_TIMEOUT + 1)  # one that never said it ended is let go
    await site.ask()
    assert len(site.web.asked) == 1


async def test_a_job_that_runs_out_of_time_leaves_the_rest_due(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "ASKS_FOR", -1.0)
    site.held["/about"] = page(a(at("good")))
    await site.look()
    await site.ask()
    assert await site.stands() == {at("good"): ("new", None)}
    assert await _jobs(site, service.ASK) == 2


async def test_a_link_whose_last_page_went_while_it_was_asked(site: Site) -> None:
    site.held["/about"] = page(a(at("good")))
    await site.look()
    real = asking.ask

    async def and_its_page_goes(*args: Any, **kwargs: Any) -> asking.Finding:
        site.held["/about"] = page()
        await site.look()
        return await real(*args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(asking, "ask", and_its_page_goes)
        await site.ask()
    assert await site.stands() == {}


async def test_too_many_addresses_are_counted_not_kept(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "MAX_OUTSIDE", 2)
    monkeypatch.setattr(service, "MAX_PAGES", 2)
    site.held |= {
        "/": page(a(at("a")), a(at("b")), a(at("c")), a("/about")),
        "/about": page(a(at("a")), a(at("d"))),
        "/more/x": page(a(at("e"))),
    }
    await site.look()
    assert set(await site.stands()) == {at("a"), at("b"), "/about"}
    looked = (await site.summary())["looked"]
    assert (looked["pages_over"], looked["links_over"]) == (1, 2)


# --- what somebody does -----------------------------------------------------------------------


async def test_checked_again_once_its_page_is_fixed_it_s_off_the_list(site: Site) -> None:
    site.held |= {"/": page(a("/nowhere")), "/about": page(a("/nowhere"), a(at("gone")))}
    site.says(gone=404)
    await site.checked()
    site.held["/"] = page()
    found = await site.check("/nowhere")
    assert found is not None
    assert [use["path"] for use in found["uses"]] == ["/about"]
    site.held["/about"] = page(a(at("new")))
    assert await site.check("/nowhere") is None
    # What the page points at instead is kept, and asked soon.
    assert await site.stands() == {at("new"): ("new", None)}


async def test_checked_again_it_s_asked_now(site: Site) -> None:
    site.held["/about"] = page(a(at("gone")), a("/more/late"))
    site.says(gone=404)
    await site.checked()
    site.says(gone=200)
    found = await site.check(at("gone"))
    assert found is not None
    assert (found["state"], found["why"], found["since"]) == ("good", None, None)
    site.held["/more/late"] = page()
    inside = await site.check("/more/late")
    assert inside is not None
    assert inside["state"] == "good"
    async with site.database.sessions() as db:
        with pytest.raises(Problem) as refused:
            await service.check(db, (await db.scalars(select(Look.id))).one())
    assert (refused.value.code, refused.value.status) == ("link-check.link_not_found", 404)


async def test_checked_again_at_once_isn_t_the_second_time(site: Site) -> None:
    """A minute has to pass between the two, however often somebody presses."""
    site.held["/about"] = page(a(at("gone")))
    site.says(gone=404)
    await site.look()
    await site.ask()
    for _ in range(3):
        clock.advance(5)
        found = await site.check(at("gone"))
        assert found is not None
        assert found["state"] == "new"
    # The minute is the first one's: pressing doesn't put it off.
    assert await _due(site, at("gone")) == pytest.approx(
        timedelta(seconds=45), abs=timedelta(seconds=5)
    )
    clock.advance(50)
    found = await site.check(at("gone"))
    assert found is not None
    assert (found["state"], found["why"]) == ("broken", "gone")


async def test_fine_holds_until_the_trouble_changes(site: Site) -> None:
    site.held["/about"] = page(a(at("shop")), a(at("good")))
    site.says(shop=403)
    await site.checked()
    await site.fine(at("shop"))
    assert [each["address"] for each in await site.links(show="fine")] == [at("shop")]
    assert await site.links(show="unsure") == []
    for trouble in (Says(status=403), Says(status=500), Says(status=403)):  # no worse than it was
        site.says(shop=trouble)
        clock.advance(8 * DAY)
        await site.checked()
        assert (await site.one(at("shop")))["fine"] is True
    site.says(shop=404)
    clock.advance(8 * DAY)
    await site.checked()
    found = await site.one(at("shop"))
    assert (found["state"], found["fine"]) == ("broken", False)
    await site.fine(at("shop"))
    site.says(shop=200)
    clock.advance(8 * DAY)
    await site.checked()
    site.says(shop=404)  # it came back, then went again
    clock.advance(8 * DAY)
    await site.checked()
    assert (await site.one(at("shop")))["fine"] is False


async def test_fine_can_be_taken_back_and_needs_something_wrong(site: Site) -> None:
    site.held["/about"] = page(a("/nowhere"), a("/"))
    await site.look()
    ident = (await site.one("/nowhere"))["id"]
    await site.fine("/nowhere")
    assert (await site.summary())["broken"] == 0
    await site.fine("/nowhere", False)
    assert (await site.summary())["broken"] == 1
    with pytest.raises(Problem) as refused:
        await site.fine("/")
    assert (refused.value.code, refused.value.status) == ("link-check.nothing_wrong", 409)
    async with site.database.sessions() as db:
        said = await db.scalars(
            text(
                "SELECT details FROM kernel_audit_event"
                " WHERE action = 'link-check.link.fine' AND target_id = :ident ORDER BY id"
            ),
            {"ident": ident},
        )
    assert [each["fine"] for each in said] == [True, False]


async def test_check_now_asks_all_but_what_was_just_asked(site: Site) -> None:
    site.held["/about"] = page(a(at("good")))
    await site.checked()

    async def pressed() -> int:
        site.web.asked.clear()
        async with site.database.sessions() as db:
            await service.check_all(db)
            await db.commit()
        assert (await site.summary())["looked"]["running"] is True
        await site.checked()
        assert (await site.summary())["looked"]["running"] is False
        return len(site.web.asked)

    assert await pressed() == 0
    clock.advance(3 * 60 * 60)
    assert await pressed() == 1


# --- how a look goes --------------------------------------------------------------------------


async def test_what_changed_during_a_look_has_another_after_it(site: Site) -> None:
    real, meanwhile = server_copy.read, False

    async def read(db: Any, path: str) -> server_copy.Read:
        nonlocal meanwhile
        if not meanwhile:
            meanwhile = True
            clock.advance(1)
            async with site.database.sessions() as other:
                await service.call_for_look(other)
                await other.commit()
        return await real(db, path)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(server_copy, "read", read)
        await site.look()
    assert await _jobs(site, service.LOOK) == 2  # its own call, and the one after this look


async def test_a_look_that_fails_says_so_and_a_worker_with_no_pages(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def breaks(db: Any) -> Any:
        raise RuntimeError("no")

    async def not_served(db: Any) -> Any:
        raise server_copy.NotServed("no pages here")

    monkeypatch.setattr(server_copy, "listed", breaks)
    with pytest.raises(RuntimeError):
        await site.look()
    assert (await site.summary())["looked"]["failed"] == "error"
    monkeypatch.setattr(server_copy, "listed", not_served)
    await site.look()
    looked = (await site.summary())["looked"]
    assert (looked["failed"], looked["running"], looked["at"]) == ("not_served", False, None)


async def test_two_looks_at_once_leave_the_same_list(site: Site) -> None:
    site.held |= {
        "/": page(a("/nowhere"), a(at("a")), a(at("b"))),
        "/about": page(a(at("b")), a("/nowhere"), a(at("a"))),
    }
    await asyncio.gather(site.look(), site.look())
    assert set(await site.stands()) == {"/nowhere", at("a"), at("b")}
    async with site.database.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Link)) == 3


async def test_what_goes_live_is_looked_at_a_minute_later(site: Site) -> None:
    from kernel import events

    async with site.database.sessions() as db:
        await service.call_for_look(db, soon=True)
        await service.call_for_look(db, soon=True)
        await db.commit()
        run_at = await db.scalar(
            text("SELECT min(run_at) FROM kernel_job WHERE name = 'link-check.look'")
        )
        assert await jobs.oldest(db, service.LOOK) is not None
    assert await _jobs(site, service.LOOK) == 1
    assert run_at - clock.now() > timedelta(seconds=50)
    # Nobody waits on it meanwhile: staff may still ask for one now.
    assert (await site.summary())["looked"]["running"] is False
    assert "link-check" in events.listeners("kernel.content.published")
    assert "link-check" in events.listeners("kernel.content.unpublished")


# --- the page ---------------------------------------------------------------------------------


async def test_the_list_has_what_needs_a_look_first_a_page_at_a_time(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    site.held["/about"] = page(
        a("/z-nowhere"), a("/nowhere"), a("/fine"), a(at("turned")), a(at("good")), a("/")
    )
    site.says(turned=403)
    await site.checked()
    await site.fine("/fine")
    wanted = ["/nowhere", "/z-nowhere", at("turned"), "/fine", "/", at("good")]
    assert [each["address"] for each in await site.links()] == wanted
    monkeypatch.setattr(service, "PAGE_SIZE", 2)
    found: list[str] = []
    cursor = None
    async with site.database.sessions() as db:
        while True:
            got = await service.links(db, show=None, q=None, cursor=cursor)
            found += [each["address"] for each in got["items"]]
            cursor = got["next_cursor"]
            if cursor is None:
                break
    assert found == wanted
    assert [each["address"] for each in await site.links(q="  NOWHERE ")] == [
        "/nowhere",
        "/z-nowhere",
    ]
    assert await site.links(q="100%") == []
    for wrong in ("9~/x", "~/x", "0~", "x"):
        with pytest.raises(Problem) as refused:
            await site.links(cursor=wrong)
        assert refused.value.status == 422


async def test_the_dashboard_says_what_s_broken_and_nothing_else(site: Site) -> None:
    site.held["/about"] = page(a(at("turned")), a("/nowhere"))
    site.says(turned=403)
    await site.checked()

    async def cards() -> list[tuple[str, str]]:
        async with site.database.sessions() as db:
            return [(item.what, item.to) for item in await service.items(db)]

    assert await cards() == [("A link goes nowhere", "/admin/links?show=broken")]
    site.held["/"] = page(a("/nor-here"))
    await site.look()
    assert (await cards())[0][0] == "2 links go nowhere"
    await site.fine("/nowhere")
    await site.fine("/nor-here")
    assert await cards() == []
