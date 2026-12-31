"""galleries' routes over HTTP only (`dev plans/contracts/galleries.md` §2,
§7): who may call each, an editor making an album of uploaded photos and
putting it live, a visitor going through it past its first page, site search,
the server copy, and the refusals. Nothing here imports galleries."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

import pytest

from .conftest import Browser, slug, unique_image

pytestmark = pytest.mark.db

ADMIN = "/api/galleries/admin/albums"
PUBLIC = "/api/galleries/albums"
NOBODY = "00000000-0000-0000-0000-000000000001"


async def _album(browser: Browser, **fields: Any) -> dict[str, Any]:
    made = await browser.http.post(ADMIN, json={"title": "Open day", "slug": slug(), **fields})
    assert made.status_code == 201, made.text
    album: dict[str, Any] = made.json()
    return album


async def _uploaded(browser: Browser, count: int = 1) -> list[str]:
    found = []
    for number in range(count):
        size = (480, 320) if number % 2 else (320, 480)
        uploaded = await browser.upload(unique_image(size=size), f"photo-{number}.png")
        assert uploaded.status_code == 201, uploaded.text
        found.append(uploaded.json()["id"])
    return found


async def _photos(browser: Browser, album: str, count: int) -> list[dict[str, Any]]:
    """So many new photos on the album's end: its photos now."""
    added = await browser.http.post(
        f"{ADMIN}/{album}/photos", json={"image_ids": await _uploaded(browser, count)}
    )
    assert added.status_code == 200, added.text
    photos: list[dict[str, Any]] = added.json()["photos"]
    return photos


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", ADMIN, None),
        ("POST", ADMIN, {"title": "x"}),
        ("GET", f"{ADMIN}/{NOBODY}", None),
        ("PATCH", f"{ADMIN}/{NOBODY}", {"version": 1}),
        ("POST", f"{ADMIN}/{NOBODY}/publish", {}),
        ("POST", f"{ADMIN}/{NOBODY}/unpublish", None),
        ("DELETE", f"{ADMIN}/{NOBODY}", None),
        ("POST", f"{ADMIN}/{NOBODY}/photos", {"image_ids": [NOBODY]}),
        ("POST", f"{ADMIN}/{NOBODY}/photos/move", {"ids": [NOBODY], "before": None}),
        ("POST", f"{ADMIN}/{NOBODY}/photos/remove", {"ids": [NOBODY]}),
        ("PATCH", f"{ADMIN}/{NOBODY}/photos/{NOBODY}", {"caption": "x"}),
        ("PUT", f"{ADMIN}/{NOBODY}/cover", {"photo_id": None}),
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
    await browser.as_new("editor")
    if NOBODY in path:
        missing = await browser.http.request(method, path, json=body)
        assert (missing.status_code, missing.json()["code"]) == (404, "galleries.album_not_found")


async def test_an_editor_puts_up_an_album_and_a_visitor_goes_through_it(browser: Browser) -> None:
    await browser.as_new("editor")
    word = uuid.uuid4().hex[:10]
    draft = await _album(
        browser,
        title=f"Harvest {word}",
        date="2026-10-03",
        place="The north field",
        credit="Sam",
        about="Four hundred people.\n\nOne goat.",
    )
    assert (draft["status"], draft["path"], draft["count"]) == ("draft", None, 0)
    empty = await browser.http.post(f"{ADMIN}/{draft['id']}/publish", json={})
    assert (empty.status_code, empty.json()["code"]) == (422, "galleries.no_photos")
    photos = await _photos(browser, draft["id"], 3)
    where = f"{ADMIN}/{draft['id']}/photos"
    captioned = await browser.http.patch(
        f"{where}/{photos[2]['id']}", json={"caption": f"The goat {word}y"}
    )
    assert captioned.status_code == 200, captioned.text
    moved = await browser.http.post(
        f"{where}/move", json={"ids": [photos[2]["id"]], "before": photos[0]["id"]}
    )
    assert [each["id"] for each in moved.json()["photos"]] == [
        photos[2]["id"],
        photos[0]["id"],
        photos[1]["id"],
    ]
    covered = await browser.http.put(
        f"{ADMIN}/{draft['id']}/cover", json={"photo_id": photos[1]["id"]}
    )
    assert covered.json()["cover_id"] == photos[1]["id"]

    path, visitor = f"/photos/{draft['slug']}", browser.stranger()
    hidden = await visitor.http.get(f"{PUBLIC}/{draft['slug']}")
    assert (hidden.status_code, hidden.json()["code"]) == (404, "galleries.album_not_found")
    assert (await visitor.http.get(f"{PUBLIC}/{draft['slug']}/photos")).status_code == 404
    assert (await visitor.http.get(path)).status_code == 404
    assert word not in (await visitor.http.get("/sitemap.xml")).text

    published = await browser.http.post(f"{ADMIN}/{draft['id']}/publish", json={})
    assert published.status_code == 200, published.text
    await browser.run_jobs()
    assert published.json()["path"] == path

    live = (await visitor.http.get(f"{PUBLIC}/{draft['slug']}")).json()
    assert set(live) == {
        "id", "slug", "title", "date", "place", "count", "cover", "path", "about", "credit",
        "photos",
    }  # fmt: skip
    assert (live["count"], live["cover"]["id"]) == (3, photos[1]["image_id"])
    assert [each["number"] for each in live["photos"]["items"]] == [1, 2, 3]
    assert live["photos"]["items"][0]["caption"] == f"The goat {word}y"
    assert live["photos"]["items"][0]["picture"]["url"].startswith("https://files.mechframe.test/")
    assert live["photos"]["next_cursor"] is None
    listed = (await visitor.http.get(PUBLIC, params={"limit": 60})).json()
    card = next(each for each in listed["items"] if each["id"] == live["id"])
    assert "photos" not in card

    for words in (word, f"{word}y"):  # by its title, and by a caption
        found = await visitor.http.get("/api/kernel/search", params={"q": words})
        assert [each["path"] for each in found.json()["items"]] == [path], words
    assert path in (await visitor.http.get("/sitemap.xml")).text
    page = await visitor.http.get(f"{path}?photo={photos[0]['id']}")
    assert page.status_code == 200
    assert f"<h1>Harvest {word}</h1>" in page.text
    (canonical,) = re.findall(r'<link rel="canonical" href="([^"]+)"', page.text)
    assert canonical.endswith(path), "the album's own address, with no photo in it"
    data = page.text.split('<script type="application/ld+json">', 1)[1].split("</script>", 1)[0]
    gallery = json.loads(data)
    assert (gallery["@type"], len(gallery["image"])) == ("ImageGallery", 3)

    kept = await browser.http.delete(f"/api/media/admin/images/{photos[0]['image_id']}")
    assert (kept.status_code, kept.json()["code"]) == (409, "media.in_use")
    gone = await browser.http.delete(f"{ADMIN}/{draft['id']}")
    assert gone.status_code == 204, gone.text
    await browser.run_jobs()
    assert (await visitor.http.get(path)).status_code == 404
    again = await visitor.http.get("/api/kernel/search", params={"q": word})
    assert again.json()["items"] == []


async def test_a_visitor_reads_the_photos_a_page_at_a_time(browser: Browser) -> None:
    await browser.as_new("editor")
    album = await _album(browser)
    await _photos(browser, album["id"], 5)
    await browser.http.post(f"{ADMIN}/{album['id']}/publish", json={})
    visitor, where = browser.stranger(), f"{PUBLIC}/{album['slug']}/photos"
    seen, cursor = [], None
    while True:
        asked = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = (await visitor.http.get(where, params=asked)).json()
        seen += [each["number"] for each in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == [1, 2, 3, 4, 5]
    for wrong in ({"limit": 0}, {"limit": 101}, {"cursor": "x"}):
        refused = await visitor.http.get(where, params=wrong)
        assert refused.status_code == 422, refused.text


async def test_two_saves_that_cross_and_the_refusals(browser: Browser) -> None:
    await browser.as_new("editor")
    album = await _album(browser)
    where = f"{ADMIN}/{album['id']}"
    photos = await _photos(browser, album["id"], 2)
    saved = await browser.http.patch(where, json={"version": 1, "title": "Harvest"})
    assert (saved.status_code, saved.json()["version"]) == (200, 2)
    crossed = await browser.http.patch(where, json={"version": 1, "title": "Mine"})
    assert (crossed.status_code, crossed.json()["code"]) == (409, "galleries.changed")
    assert crossed.json()["album"]["title"] == "Harvest"
    taken = (await _album(browser))["slug"]
    for method, path, body, status, code in (
        ("PATCH", "", {"version": 2, "slug": taken}, 409, "galleries.slug_taken"),
        ("PATCH", "", {"version": 2, "date": "07/04/2026"}, 422, "kernel.invalid_request"),
        ("PATCH", "", {"version": 2, "photos": []}, 422, "kernel.invalid_request"),
        ("POST", "/photos", {"image_ids": [NOBODY]}, 422, "galleries.image_not_found"),
        ("POST", "/photos", {"image_ids": []}, 422, "kernel.invalid_request"),
        ("POST", "/photos", {"image_ids": ["x"]}, 422, "kernel.invalid_request"),
        (
            "POST",
            "/photos/move",
            {"ids": [photos[0]["id"]], "before": NOBODY},
            422,
            "galleries.photo_not_found",
        ),
        ("PATCH", f"/photos/{NOBODY}", {"caption": "x"}, 404, "galleries.photo_not_found"),
        ("PATCH", f"/photos/{photos[0]['id']}", {"caption": "a\nb"}, 422, "kernel.invalid_request"),
        ("PUT", "/cover", {"photo_id": NOBODY}, 422, "galleries.photo_not_found"),
        ("PUT", "/cover", {}, 422, "kernel.invalid_request"),
    ):
        refused = await browser.http.request(method, f"{where}{path}", json=body)
        assert (refused.status_code, refused.json()["code"]) == (status, code), refused.text
    scheduled = await browser.http.post(
        f"{where}/publish", json={"at": "2099-01-01T09:00:00-05:00"}
    )
    assert scheduled.json()["status"] == "scheduled"
    every = {"ids": [each["id"] for each in photos]}
    held = await browser.http.post(f"{where}/photos/remove", json=every)
    assert (held.status_code, held.json()["code"]) == (422, "galleries.last_photos")
    back = await browser.http.post(f"{where}/unpublish")
    assert (back.json()["status"], back.json()["publish_at"]) == ("draft", None)
    emptied = await browser.http.post(f"{where}/photos/remove", json=every)
    assert (emptied.status_code, emptied.json()["photos"]) == (200, [])
