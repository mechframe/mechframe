"""episodes' routes over HTTP only (`dev plans/contracts/episodes.md` §2, §7):
who may call each, an editor adding and publishing an episode about a thing,
the public reads by date and by what they're about, site search, and what the
site's server copy says of one. Nothing here imports episodes. The thing it's
about is the harness's own, a probe note."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest

from .conftest import Browser, slug, unique_image

pytestmark = pytest.mark.db

ADMIN = "/api/episodes/admin/episodes"
PUBLIC = "/api/episodes/episodes"
ABOUT = "/api/episodes/admin/about"
NOBODY = "00000000-0000-0000-0000-000000000001"
VIDEO = "aqz-KE-bpKQ"


async def _note(browser: Browser, title: str = "Banana bread", *, live: bool = True) -> str:
    """A probe note, live unless it's a draft: its id."""
    made = await browser.http.post(
        "/api/probe/notes", json={"slug": slug(), "title": title, "body": "Ripe ones."}
    )
    assert made.status_code == 201, made.text
    note = str(made.json()["id"])
    if live:
        shown = await browser.http.post(f"/api/probe/notes/{note}/publish")
        assert shown.status_code == 204, shown.text
    return note


async def _episode(browser: Browser, *, live: bool = False, **fields: Any) -> dict[str, Any]:
    made = await browser.http.post(
        ADMIN,
        json={
            "title": "Banana bread, three ways",
            "slug": slug(),
            "video_url": f"https://youtu.be/{VIDEO}",
            **fields,
        },
    )
    assert made.status_code == 201, made.text
    episode: dict[str, Any] = made.json()
    if live:
        shown = await browser.http.post(f"{ADMIN}/{episode['id']}/publish")
        assert shown.status_code == 200, shown.text
        episode = shown.json()
    return episode


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", ADMIN, None),
        ("POST", ADMIN, {"title": "x", "video_url": "x"}),
        ("GET", f"{ADMIN}/{NOBODY}", None),
        ("PATCH", f"{ADMIN}/{NOBODY}", {"version": 1}),
        ("POST", f"{ADMIN}/{NOBODY}/publish", {}),
        ("POST", f"{ADMIN}/{NOBODY}/unpublish", None),
        ("DELETE", f"{ADMIN}/{NOBODY}", None),
        ("GET", ABOUT, None),
    ],
)
async def test_signed_out_is_401_and_a_member_is_403(
    browser: Browser, method: str, path: str, body: Any
) -> None:
    signed_out = await browser.http.request(method, path, json=body)
    assert signed_out.status_code == 401, signed_out.text
    await browser.as_new("member")
    member = await browser.http.request(method, path, json=body)
    assert member.status_code == 403, member.text
    assert member.json()["code"] == "kernel.forbidden"


async def test_an_editor_adds_an_episode_and_a_visitor_reads_it(browser: Browser) -> None:
    note = await _note(browser)
    await browser.as_new("editor")
    uploaded = await browser.upload(unique_image())
    assert uploaded.status_code == 201, uploaded.text
    word = uuid.uuid4().hex[:10]
    draft = await _episode(
        browser,
        title=f"Walnut {word}",
        date="2026-12-14",
        summary="Ripe ones.\n\nThen bake.",
        about={"type": "probe.note", "id": note},
        image_id=uploaded.json()["id"],
    )
    assert (draft["status"], draft["path"], draft["version"]) == ("draft", None, 1)
    assert draft["about"]["state"] == "live"

    visitor = browser.stranger()
    hidden = await visitor.http.get(f"{PUBLIC}/{draft['slug']}")
    assert (hidden.status_code, hidden.json()["code"]) == (404, "episodes.episode_not_found")
    crawled = await visitor.http.get(f"/episodes/{draft['slug']}")
    assert crawled.status_code == 404
    assert word not in (await visitor.http.get("/sitemap.xml")).text

    published = await browser.http.post(f"{ADMIN}/{draft['id']}/publish", json={})
    assert published.status_code == 200, published.text
    await browser.run_jobs()
    path = f"/episodes/{draft['slug']}"
    assert published.json()["path"] == path

    read = await visitor.http.get(f"{PUBLIC}/{draft['slug']}")
    assert read.status_code == 200, read.text
    live = read.json()
    assert set(live) == {
        "id", "slug", "title", "date", "summary", "video", "picture", "about", "path",
    }  # fmt: skip
    assert live["video"] == {
        "url": f"https://www.youtube.com/watch?v={VIDEO}",
        "video_id": VIDEO,
    }
    assert live["about"]["title"] == "Banana bread"
    assert live["about"]["path"].startswith("/probe/notes/")
    assert live["picture"]["url"].startswith("https://files.mechframe.test/")

    found = await visitor.http.get("/api/kernel/search", params={"q": word})
    assert [each["path"] for each in found.json()["items"]] == [path]
    assert path in (await visitor.http.get("/sitemap.xml")).text
    page = await visitor.http.get(path)
    assert page.status_code == 200
    assert f"<h1>Walnut {word}</h1>" in page.text
    data = page.text.split('<script type="application/ld+json">', 1)[1].split("</script>", 1)[0]
    video = json.loads(data)
    assert (video["@type"], video["uploadDate"]) == ("VideoObject", "2026-12-14")
    assert video["thumbnailUrl"][0].startswith("https://files.mechframe.test/")

    gone = await browser.http.delete(f"{ADMIN}/{draft['id']}")
    assert gone.status_code == 204, gone.text
    await browser.run_jobs()
    assert (await visitor.http.get(path)).status_code == 404
    again = await visitor.http.get("/api/kernel/search", params={"q": word})
    assert again.json()["items"] == []


async def test_a_things_own_episodes_are_listed_by_it_newest_date_first(browser: Browser) -> None:
    note, other = await _note(browser), await _note(browser, "Something else")
    await browser.as_new("editor")
    about = {"type": "probe.note", "id": note}
    old = await _episode(browser, live=True, about=about, date="2026-10-01")
    new = await _episode(browser, live=True, about=about, date="2026-12-01")
    await _episode(browser, live=True, about={"type": "probe.note", "id": other})
    await _episode(browser, about=about)
    visitor = browser.stranger()
    asked = {"about_type": "probe.note", "about_id": note}
    first = (await visitor.http.get(PUBLIC, params={**asked, "limit": 1})).json()
    assert [each["id"] for each in first["items"]] == [new["id"]]
    rest = (
        await visitor.http.get(PUBLIC, params={**asked, "limit": 1, "cursor": first["next_cursor"]})
    ).json()
    assert [each["id"] for each in rest["items"]] == [old["id"]]
    assert rest["next_cursor"] is None

    half = await visitor.http.get(PUBLIC, params={"about_type": "probe.note"})
    assert half.status_code == 422, half.text
    assert "about_id" in half.json()["errors"]
    for wrong in ({"about_type": "Notes", "about_id": note}, {"limit": 0}, {"cursor": "x"}):
        refused = await visitor.http.get(PUBLIC, params=wrong)
        assert refused.status_code == 422, refused.text


async def test_what_a_draft_note_is_isnt_said_until_its_live(browser: Browser) -> None:
    note = await _note(browser, "A secret recipe", live=False)
    await browser.as_new("editor")
    episode = await _episode(browser, live=True, about={"type": "probe.note", "id": note})
    assert (episode["about"]["state"], episode["about"]["title"]) == ("hidden", "A secret recipe")
    visitor = browser.stranger()
    assert (await visitor.http.get(f"{PUBLIC}/{episode['slug']}")).json()["about"] is None
    assert "secret" not in (await visitor.http.get(f"/episodes/{episode['slug']}")).text
    await browser.http.post(f"/api/probe/notes/{note}/publish")
    read = (await visitor.http.get(f"{PUBLIC}/{episode['slug']}")).json()
    assert read["about"]["title"] == "A secret recipe"


async def test_the_editor_chooses_among_the_sites_things(browser: Browser) -> None:
    word = uuid.uuid4().hex[:10]
    note = await _note(browser, f"Pie {word}", live=False)
    await browser.as_new("editor")
    types = (await browser.http.get(ABOUT)).json()
    assert {"type": "probe.note", "label": "Notes"} in types["types"]
    assert "episodes.episode" not in {each["type"] for each in types["types"]}
    page = (await browser.http.get(ABOUT, params={"type": "probe.note", "q": word})).json()
    assert [(each["id"], each["live"]) for each in page["items"]] == [(note, False)]
    refused = await browser.http.get(ABOUT, params={"type": "shed.rake"})
    assert refused.json()["code"] == "episodes.about_not_allowed"


async def test_two_saves_that_cross_and_the_refusals(browser: Browser) -> None:
    await browser.as_new("editor")
    episode = await _episode(browser)
    where = f"{ADMIN}/{episode['id']}"
    saved = await browser.http.patch(where, json={"version": 1, "title": "Pie"})
    assert (saved.status_code, saved.json()["version"]) == (200, 2)
    crossed = await browser.http.patch(where, json={"version": 1, "title": "Tart"})
    assert (crossed.status_code, crossed.json()["code"]) == (409, "episodes.changed")
    assert crossed.json()["episode"]["title"] == "Pie"
    for body, status, code in (
        ({"video_url": "https://vimeo.com/76979871"}, 422, "episodes.not_youtube"),
        ({"image_id": NOBODY}, 422, "episodes.image_not_found"),
        ({"about": {"type": "probe.note", "id": NOBODY}}, 422, "episodes.about_not_found"),
        ({"about": {"type": "shed.rake", "id": NOBODY}}, 422, "episodes.about_not_allowed"),
        ({"slug": (await _episode(browser))["slug"]}, 409, "episodes.slug_taken"),
        ({"date": "12/14/2026"}, 422, "kernel.invalid_request"),
        ({"recipe": "2 bananas"}, 422, "kernel.invalid_request"),
    ):
        refused = await browser.http.patch(where, json={"version": 2, **body})
        assert (refused.status_code, refused.json()["code"]) == (status, code), refused.text
    scheduled = await browser.http.post(
        f"{where}/publish", json={"at": "2099-01-01T09:00:00-05:00"}
    )
    assert scheduled.json()["status"] == "scheduled"
    back = await browser.http.post(f"{where}/unpublish")
    assert (back.json()["status"], back.json()["publish_at"]) == ("draft", None)
