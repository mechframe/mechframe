"""Players the site names, over HTTP (featured 0.2.0, `dev plans/contracts/video-and-players.md`
§2 G and §7): the harness's test app started as VM Website's would be, its
three players named in code (`spotlight`, `releases`, `videos`), on this
run's database with no seed. They exist at Players' first read, the public
read answers each before then, and while the site names them Players makes
no new one and keeps their `accepts`, `kinds` and removal for the code.

The options are given as a site's `app/site/options.py` gives them, the one
thing here imported from featured, as a site's own code imports it. No other
suite in this run uses these three keys."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import pytest_asyncio

from .conftest import Browser

pytestmark = pytest.mark.db

API = "/api/featured"
SLOTS = f"{API}/admin/slots"
KINDS = (("music-video", "Music video"), ("rap-battle", "Rap battle"), ("poetry", "Poetry"))
SHOWS = {
    "spotlight": "the homepage, in the Spotlight bar",
    "releases": "the homepage, in the Releases deck",
    "videos": "the homepage's Videos player and the Videos page",
}


def _options() -> dict[str, object]:
    """VM Website's three, as its `app/site/options.py` names them (its ask P2)."""
    from featured.public import Player, Players

    return {
        "featured": Players(
            (
                Player(
                    "spotlight",
                    "Spotlight",
                    ("discography.track",),
                    SHOWS["spotlight"],
                    on_dashboard=True,
                ),
                Player("releases", "Releases", ("discography.release",), SHOWS["releases"]),
                Player(
                    "videos", "Videos", ("youtube", "media.video"), SHOWS["videos"], kinds=KINDS
                ),
            )
        )
    }


@pytest_asyncio.fixture(scope="module", loop_scope="session")
async def named_server(migrated_url: str) -> AsyncIterator[httpx.AsyncBaseTransport]:
    from harness.testing import build_test_app
    from kernel.config import reset_config
    from kernel.options import install

    before = os.environ.get("HARNESS_TEST_SUPPORT")
    os.environ["HARNESS_TEST_SUPPORT"] = "1"
    reset_config()
    try:
        app = build_test_app(migrated_url, options=_options())
    finally:
        if before is None:
            os.environ.pop("HARNESS_TEST_SUPPORT", None)
        else:
            os.environ["HARNESS_TEST_SUPPORT"] = before
        reset_config()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        try:
            yield transport
        finally:
            # The options are the process's: the suites after this one name none,
            # and meet none of these rows. Unnamed, an admin may remove them.
            install({})
            owner = Browser(transport)
            await owner.as_new("member", "admin")
            for slot_key in SHOWS:
                gone = await owner.http.delete(f"{SLOTS}/{slot_key}")
                assert gone.status_code in (204, 404), gone.text
            await owner.http.aclose()


@pytest_asyncio.fixture(loop_scope="session")
async def admin(named_server: httpx.AsyncBaseTransport) -> AsyncIterator[Browser]:
    client = Browser(named_server)
    await client.as_new("member", "admin")
    yield client
    await client.http.aclose()


async def test_the_sites_three_players_exist_with_no_seed(
    named_server: httpx.AsyncBaseTransport, admin: Browser
) -> None:
    stranger = Browser(named_server)
    # Before anyone opens Players: each answers, empty, and nothing is written.
    early = await stranger.http.get(f"{API}/slots/videos")
    assert early.status_code == 200, early.text
    assert early.json() == {
        "key": "videos",
        "label": "Videos",
        "kinds": [{"key": key, "label": label} for key, label in KINDS],
        "items": [],
    }
    listed = await admin.http.get(SLOTS)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["site_names"] is True
    named = [each for each in body["items"] if each["key"] in SHOWS]
    assert [each["key"] for each in named] == ["spotlight", "releases", "videos"]
    for each in named:
        assert each["shows_on"] == SHOWS[each["key"]]
    by_key = {each["key"]: each for each in named}
    assert by_key["spotlight"]["accepts"] == ["discography.track"]
    assert by_key["spotlight"]["on_dashboard"] is True
    assert by_key["videos"]["accepts"] == ["youtube", "media.video"]
    assert [kind["key"] for kind in by_key["videos"]["kinds"]] == [k for k, _ in KINDS]
    # Made once: a second read is the same version.
    again = (await admin.http.get(f"{SLOTS}/videos")).json()
    assert again["version"] == by_key["videos"]["version"]
    await stranger.http.aclose()


async def test_a_named_player_is_filled_and_read_live(
    named_server: httpx.AsyncBaseTransport, admin: Browser
) -> None:
    slot = (await admin.http.get(f"{SLOTS}/videos")).json()
    saved = await admin.http.put(
        f"{SLOTS}/videos/placements",
        json={
            "version": slot["version"],
            "items": [
                {
                    "link": {
                        "url": "https://youtu.be/aBcDeFgHiJk",
                        "title": "Hook It Up",
                        "kind": "poetry",
                    }
                }
            ],
        },
    )
    assert saved.status_code == 200, saved.text
    live = await Browser(named_server).http.get(f"{API}/slots/videos")
    assert [each["link"]["title"] for each in live.json()["items"]] == ["Hook It Up"]


async def test_while_the_site_names_its_players_the_code_keeps_what_its_own(
    admin: Browser,
) -> None:
    made = await admin.http.post(
        SLOTS, json={"key": "another", "label": "Another", "accepts": ["youtube"]}
    )
    assert made.status_code == 409, made.text
    assert made.json()["code"] == "featured.site_names_players"
    slot = (await admin.http.get(f"{SLOTS}/spotlight")).json()
    for change in (
        {"accepts": ["discography.track", "youtube"]},
        {"kinds": [{"key": "poetry", "label": "Poetry"}]},
    ):
        refused = await admin.http.patch(
            f"{SLOTS}/spotlight", json={"version": slot["version"], **change}
        )
        assert refused.status_code == 409, refused.text
        assert refused.json()["code"] == "featured.site_named"
    removed = await admin.http.delete(f"{SLOTS}/spotlight")
    assert removed.status_code == 409, removed.text
    assert removed.json()["code"] == "featured.site_named"
    # Its name and its Dashboard mark stay the owner's.
    renamed = await admin.http.patch(
        f"{SLOTS}/spotlight",
        json={"version": slot["version"], "label": "Front page", "on_dashboard": False},
    )
    assert renamed.status_code == 200, renamed.text
    shown: dict[str, Any] = renamed.json()
    assert (shown["label"], shown["on_dashboard"], shown["shows_on"]) == (
        "Front page",
        False,
        SHOWS["spotlight"],
    )
