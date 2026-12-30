"""discography's routes over HTTP only (`dev plans/contracts/discography.md`
§2, §7): who may call each, what each answers, drafts, release day and moved
addresses, an upload made into a stream file by the job, the refusals and
the body limits, covers from the media library, credits, links, lyrics under
the setting, and what the site's server copy says of a release. Nothing here
imports discography."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from ..conftest import master
from .conftest import FILES, MASTERS, Browser, masters, put, silence, slug, unique_image

pytestmark = pytest.mark.db

API = "/api/discography"
ADMIN = f"{API}/admin/releases"
NOBODY = "00000000-0000-0000-0000-000000000001"
UNCHECKED = {"mechframe_unchecked": True}
SETTINGS = "/api/kernel/admin/settings/discography"
TRACK_LINK = "https://soundcloud.com/petrodestroys/catalyst"
SET_LINK = "https://soundcloud.com/petrodestroys/sets/catalyst"
MB = 1024 * 1024


async def _release(browser: Browser, **fields: Any) -> dict[str, Any]:
    made = await browser.http.post(
        ADMIN, json={"title": "An album", "slug": slug(), "artist_line": "The band", **fields}
    )
    assert made.status_code == 201, made.text
    release: dict[str, Any] = made.json()
    return release


async def _publish(browser: Browser, release_id: str, **body: Any) -> dict[str, Any]:
    published = await browser.http.post(f"{ADMIN}/{release_id}/publish", json=body)
    assert published.status_code == 200, published.text
    release: dict[str, Any] = published.json()
    return release


async def _linked(browser: Browser, release_id: str, title: str = "A track", **body: Any) -> Any:
    made = await browser.http.post(
        f"{ADMIN}/{release_id}/tracks",
        json={"title": title, "soundcloud_url": TRACK_LINK, **body},
    )
    assert made.status_code == 201, made.text
    return made.json()


async def _read(browser: Browser, at: str) -> tuple[int, dict[str, Any]]:
    answer = await browser.http.get(f"{API}/releases/{at}")
    return answer.status_code, answer.json()


async def _settings(browser: Browser, **changes: Any) -> None:
    form = await browser.http.get(SETTINGS)
    assert form.status_code == 200, form.text
    saved = await browser.http.put(
        SETTINGS, json={"version": form.json()["version"], "changes": changes}
    )
    assert saved.status_code == 200, saved.text


def _json_ld(html: str) -> list[dict[str, Any]]:
    found = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL)
    return [json.loads(each) for each in found]


# --- who may call each route ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", ADMIN, None),
        ("POST", ADMIN, {"title": "x"}),
        ("GET", f"{ADMIN}/{NOBODY}", None),
        ("PATCH", f"{ADMIN}/{NOBODY}", {"version": 1}),
        ("DELETE", f"{ADMIN}/{NOBODY}", None),
        ("POST", f"{ADMIN}/{NOBODY}/publish", {}),
        ("POST", f"{ADMIN}/{NOBODY}/unpublish", None),
        ("POST", f"{ADMIN}/{NOBODY}/tracks", {"title": "x"}),
        ("POST", f"{API}/admin/uploads", {"filename": "a.wav", "size": 1}),
        ("POST", f"{API}/admin/uploads/{NOBODY}/parts", {"numbers": [1]}),
        ("DELETE", f"{API}/admin/uploads/{NOBODY}", None),
        ("POST", f"{ADMIN}/{NOBODY}/tracks/upload", {"upload_id": NOBODY}),
        ("POST", f"{API}/admin/singles", {"upload_id": NOBODY}),
        ("GET", f"{API}/admin/tracks", None),
        ("GET", f"{API}/admin/tracks/{NOBODY}", None),
        ("PATCH", f"{API}/admin/tracks/{NOBODY}", {"version": 1}),
        ("DELETE", f"{API}/admin/tracks/{NOBODY}", None),
        ("PUT", f"{API}/admin/tracks/{NOBODY}/audio", {"upload_id": NOBODY}),
        ("DELETE", f"{API}/admin/tracks/{NOBODY}/audio", None),
        ("POST", f"{API}/admin/tracks/{NOBODY}/audio/retry", None),
        ("GET", f"{API}/admin/people", None),
        ("PATCH", f"{API}/admin/people/{NOBODY}", {"version": 1}),
        ("GET", f"{API}/admin/members", None),
        ("GET", f"{API}/admin/roles", None),
        ("PUT", f"{API}/admin/roles", {"items": [{"name": "Artist"}]}),
        ("GET", f"{API}/admin/links", None),
        ("PUT", f"{API}/admin/links", {"links": []}),
        ("GET", f"{API}/admin/plays", None),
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


async def test_every_route_declares_who_may_call_it(browser: Browser) -> None:
    audit = await browser.http.get("/api/_test/routes")
    assert audit.status_code == 200, audit.text
    said = audit.json()
    assert [each for each in said["undeclared"] if "/api/discography" in each] == []
    mine = [each for each in said["admin"] if "/api/discography/" in each]
    assert mine
    assert all(each.split(" ", 1)[1].startswith(f"{API}/admin/") for each in mine)


async def test_the_live_library_and_the_artists_links_are_open_to_anyone(
    browser: Browser,
) -> None:
    listed = await browser.http.get(f"{API}/releases")
    assert listed.status_code == 200, listed.text
    assert set(listed.json()) == {"items", "next_cursor"}
    links = await browser.http.get(f"{API}/links")
    assert (links.status_code, set(links.json())) == (200, {"items"})
    missing = await browser.http.get(f"{API}/releases/{slug()}")
    assert (missing.status_code, missing.json()["code"]) == (404, "discography.release_not_found")
    no_track = await browser.http.get(f"{API}/releases/{slug()}/tracks/{slug()}")
    assert (no_track.status_code, no_track.json()["code"]) == (404, "discography.track_not_found")
    wrong = await browser.http.get(f"{API}/releases", params={"kind": "mixtape"})
    assert wrong.status_code == 422


async def test_an_editor_and_an_admin_manage_the_library(browser: Browser) -> None:
    for role in ("editor", "admin"):
        await browser.as_new("member", role)
        assert (await browser.http.get(ADMIN)).status_code == 200
        assert (await browser.http.get(f"{API}/admin/tracks")).status_code == 200
        browser.forget()


# --- releases: drafts, saves, release day and moves ----------------------------------------


async def test_an_editor_makes_saves_publishes_unpublishes_and_deletes_a_release(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser, kind="ep", year=2024, summary="Four songs.")
    assert set(release) == {
        "id",
        "version",
        "title",
        "slug",
        "kind",
        "year",
        "artist_line",
        "cover",
        "status",
        "publish_at",
        "published_at",
        "track_count",
        "unplayable",
        "tracklist_to_come",
        "updated_at",
        "credit_line",
        "summary",
        "bandcamp_url",
        "back_cover",
        "tracks",
        "credits",
        "links",
        "moves",
        "path",
    }
    assert (release["status"], release["version"], release["moves"]) == ("draft", 1, [])
    assert release["path"] == f"/music/{release['slug']}"
    track = await _linked(browser, release["id"], "Night Drive")
    assert (await _read(browser, release["slug"]))[0] == 404  # a draft isn't on the site
    track_page = await browser.http.get(f"{API}/releases/{release['slug']}/tracks/{track['slug']}")
    assert track_page.status_code == 404

    saved = await browser.http.patch(
        f"{ADMIN}/{release['id']}", json={"version": 1, "title": "Unified Vibration"}
    )
    assert saved.status_code == 200, saved.text
    assert (saved.json()["title"], saved.json()["version"]) == ("Unified Vibration", 2)

    live = await _publish(browser, release["id"])
    assert live["status"] == "published"
    status, shown = await _read(browser, release["slug"])
    assert status == 200
    assert (shown["title"], shown["kind"], shown["year"], shown["summary"]) == (
        "Unified Vibration",
        "ep",
        2024,
        "Four songs.",
    )
    assert [line["title"] for line in shown["tracks"]] == ["Night Drive"]
    assert shown["tracks"][0]["path"] == f"/music/{release['slug']}/{track['slug']}"
    listed = (await browser.http.get(f"{API}/releases", params={"kind": "ep"})).json()["items"]
    assert release["slug"] in [card["slug"] for card in listed]

    down = await browser.http.post(f"{ADMIN}/{release['id']}/unpublish")
    assert (down.status_code, down.json()["status"]) == (200, "draft")
    assert (await _read(browser, release["slug"]))[0] == 404

    gone = await browser.http.delete(f"{ADMIN}/{release['id']}")
    assert gone.status_code == 204
    assert (await browser.http.get(f"{ADMIN}/{release['id']}")).status_code == 404
    assert (await browser.http.get(f"{API}/admin/tracks/{track['id']}")).status_code == 404


async def test_a_stale_save_is_409_with_the_row_as_it_is_now(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    first = await browser.http.patch(f"{ADMIN}/{release['id']}", json={"version": 1, "title": "1"})
    assert first.status_code == 200, first.text
    stale = await browser.http.patch(f"{ADMIN}/{release['id']}", json={"version": 1, "title": "2"})
    assert stale.status_code == 409, stale.text
    problem = stale.json()
    assert problem["code"] == "discography.changed"
    assert (problem["release"]["title"], problem["release"]["version"]) == ("1", 2)

    track = await _linked(browser, release["id"])
    once = await browser.http.patch(
        f"{API}/admin/tracks/{track['id']}", json={"version": track["version"], "title": "One"}
    )
    assert once.status_code == 200, once.text
    again = await browser.http.patch(
        f"{API}/admin/tracks/{track['id']}", json={"version": track["version"], "title": "Two"}
    )
    assert (again.status_code, again.json()["code"]) == (409, "discography.changed")
    assert again.json()["track"]["title"] == "One"


async def test_a_taken_slug_is_409_and_a_missing_one_comes_from_the_title(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    first = await _release(browser)
    taken = await browser.http.post(ADMIN, json={"title": "Other", "slug": first["slug"]})
    assert (taken.status_code, taken.json()["code"]) == (409, "discography.slug_taken")
    assert "slug" in taken.json()["errors"]
    title = f"Fresh {uuid.uuid4().hex[:6]}"
    made = await browser.http.post(ADMIN, json={"title": title})
    assert made.status_code == 201, made.text
    assert made.json()["slug"] == title.lower().replace(" ", "-")


async def test_a_moved_release_answers_where_it_is_now_its_tracks_too(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    track = await _linked(browser, release["id"], "Night Drive")
    live = await _publish(browser, release["id"])
    first, second, third = release["slug"], slug(), slug()
    version = live["version"]
    for to in (second, third):
        moved = await browser.http.patch(
            f"{ADMIN}/{release['id']}", json={"version": version, "slug": to}
        )
        assert moved.status_code == 200, moved.text
        version = moved.json()["version"]
    assert {f"/music/{first}", f"/music/{second}"} <= set(moved.json()["moves"])
    browser.forget()

    for old in (first, second):
        status, said = await _read(browser, old)
        assert (status, said) == (200, {"moved": f"/music/{third}"})
        site = await browser.http.get(f"/music/{old}", extensions=UNCHECKED)
        assert (site.status_code, site.headers["location"]) == (301, f"/music/{third}")
    on_track = await browser.http.get(f"{API}/releases/{first}/tracks/{track['slug']}")
    assert on_track.json() == {"moved": f"/music/{third}/{track['slug']}"}
    site = await browser.http.get(f"/music/{first}/{track['slug']}", extensions=UNCHECKED)
    assert (site.status_code, site.headers["location"]) == (301, f"/music/{third}/{track['slug']}")


async def test_a_scheduled_release_goes_live_on_its_day(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    await _linked(browser, release["id"])
    at = datetime.now(UTC) + timedelta(seconds=60)
    scheduled = await _publish(browser, release["id"], at=at.isoformat())
    assert (scheduled["status"], scheduled["publish_at"] is not None) == ("scheduled", True)
    assert (await _read(browser, release["slug"]))[0] == 404

    await browser.advance(120)
    queued = await browser.http.post("/api/_test/jobs", json={"name": "kernel.publish_due"})
    assert queued.status_code == 201, queued.text
    await browser.run_jobs()
    assert (await _read(browser, release["slug"]))[0] == 200


# --- what plays ----------------------------------------------------------------------------


async def test_an_upload_is_taken_past_the_sites_body_limit_and_plays_once_processed(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    await _publish(browser, release["id"])
    data = master(8.0)
    assert len(data) > 1 * MB  # past the site's MAX_BODY_BYTES: it never goes through the app

    uploaded = await browser.upload_track(release["id"], data)
    assert uploaded.status_code == 201, uploaded.text
    track = uploaded.json()
    assert (track["title"], track["slug"], track["number"]) == ("Night Drive", "night-drive", 1)
    assert (track["audio"]["state"], track["audio"]["plays_from"]) == ("processing", None)
    assert track["audio"]["master_name"] == "Night Drive.wav"
    status, shown = await _read(browser, release["slug"])
    assert (status, shown["tracks"]) == (200, [])  # it can't play yet

    await browser.run_jobs()

    done = (await browser.http.get(f"{API}/admin/tracks/{track['id']}")).json()
    assert (done["audio"]["state"], done["audio"]["percent"]) == ("ready", 100)
    assert abs(done["audio"]["duration_ms"] - 8000) <= 50
    browser.forget()
    [line] = (await _read(browser, release["slug"]))[1]["tracks"]
    assert line["plays_from"] == "upload"
    assert line["stream_url"].startswith(f"{FILES}/discography/stream/")
    assert line["stream_url"].endswith(".mp3")
    assert track["id"] not in line["stream_url"]  # unguessable, so a draft's audio can't be found
    page = await browser.http.get(f"{API}/releases/{release['slug']}/tracks/{line['slug']}")
    assert page.status_code == 200, page.text
    peaks = page.json()["peaks"]
    assert len(peaks) == 1000
    assert max(peaks) == 255

    site = await browser.http.get(f"/music/{release['slug']}", extensions=UNCHECKED)
    policy = site.headers["content-security-policy"]
    media_src = next(part for part in policy.split(";") if part.strip().startswith("media-src"))
    assert FILES in media_src  # the public bucket's stream files may play


async def test_a_soundcloud_track_and_a_playlist_are_taken_and_a_profile_refused(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    one = await _linked(browser, release["id"], "Catalyst", soundcloud_url=TRACK_LINK + "/")
    whole = await _linked(browser, release["id"], "The album", soundcloud_url=SET_LINK)
    assert (one["audio"]["soundcloud_url"], one["audio"]["soundcloud_kind"]) == (
        TRACK_LINK,
        "track",
    )
    assert (whole["audio"]["soundcloud_kind"], whole["audio"]["plays_from"]) == (
        "set",
        "soundcloud",
    )
    for wrong in ("https://soundcloud.com/petrodestroys", "https://open.spotify.com/track/1"):
        refused = await browser.http.post(
            f"{ADMIN}/{release['id']}/tracks", json={"title": "No", "soundcloud_url": wrong}
        )
        assert (refused.status_code, refused.json()["code"]) == (422, "discography.not_soundcloud")
        assert "soundcloud_url" in refused.json()["errors"]

    await _publish(browser, release["id"])
    [first, second] = (await _read(browser, release["slug"]))[1]["tracks"]
    assert (first["plays_from"], first["stream_url"], first["soundcloud_url"]) == (
        "soundcloud",
        None,
        TRACK_LINK,
    )
    assert second["soundcloud_kind"] == "set"


async def test_a_track_that_cant_play_is_missing_from_every_public_answer(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    await _linked(browser, release["id"], "Plays")
    silent = await browser.http.post(f"{ADMIN}/{release['id']}/tracks", json={"title": "Waits"})
    assert silent.status_code == 201, silent.text
    assert silent.json()["audio"] == {
        **silent.json()["audio"],
        "state": "none",
        "plays_from": None,
    }
    await _publish(browser, release["id"])
    [row] = [
        each
        for each in (await browser.http.get(ADMIN)).json()["items"]
        if each["id"] == release["id"]
    ]
    assert (row["track_count"], row["unplayable"]) == (2, 1)
    cant = (await browser.http.get(f"{API}/admin/tracks", params={"show": "cant_play"})).json()
    assert silent.json()["id"] in [each["id"] for each in cant["items"]]
    browser.forget()

    shown = (await _read(browser, release["slug"]))[1]
    assert ([line["title"] for line in shown["tracks"]], shown["track_count"]) == (["Plays"], 1)
    hidden = await browser.http.get(
        f"{API}/releases/{release['slug']}/tracks/{silent.json()['slug']}"
    )
    assert hidden.status_code == 404
    cards = (await browser.http.get(f"{API}/releases")).json()["items"]
    [card] = [each for each in cards if each["slug"] == release["slug"]]
    assert card["track_count"] == 1
    sitemap = await browser.http.get("/sitemap.xml", extensions=UNCHECKED)
    assert f"/music/{release['slug']}/{silent.json()['slug']}</loc>" not in sitemap.text


async def test_a_live_release_says_its_id_on_its_card_and_its_page(browser: Browser) -> None:
    """What shop's `useProducts({ about })` asks by, `discography.release:<id>` (VM Website's SP15)."""
    await browser.as_new("member", "editor")
    release = await _release(browser)
    await _linked(browser, release["id"])
    await _publish(browser, release["id"])
    browser.forget()

    status, page = await _read(browser, release["slug"])
    assert (status, page.get("id")) == (200, release["id"])
    cards = (await browser.http.get(f"{API}/releases")).json()["items"]
    [card] = [each for each in cards if each["slug"] == release["slug"]]
    assert card.get("id") == release["id"]


BANDCAMP_TRACK = "https://exampleband.bandcamp.com/track/one-more-time#bandcamp-track=987654321"
BANDCAMP_ALBUM = "https://exampleband.bandcamp.com/album/weightless#bandcamp-album=1234567"
BANDCAMP_CODE = (
    '<iframe style="border: 0; width: 100%; height: 120px;" '
    'src="https://bandcamp.com/EmbeddedPlayer/track=987654321/size=large/bgcol=ffffff/'
    'linkcol=0687f5/tracklist=false/artwork=small/transparent=true/" seamless>'
    '<a href="https://exampleband.bandcamp.com/track/one-more-time">One More Time</a></iframe>'
)


async def test_a_track_plays_in_bandcamps_player_its_own_else_its_albums(
    browser: Browser,
) -> None:
    """0.1.5 (`dev plans/contracts/bandcamp-player.md` §7): the embed code
    pasted, only its link kept, and the track live in every public answer."""
    await browser.as_new("member", "editor")
    release = await _release(browser)
    own = (await browser.http.post(f"{ADMIN}/{release['id']}/tracks", json={"title": "Own"})).json()
    fallback = (
        await browser.http.post(f"{ADMIN}/{release['id']}/tracks", json={"title": "Album's"})
    ).json()
    saved = await browser.http.patch(
        f"{API}/admin/tracks/{own['id']}",
        json={"version": own["version"], "bandcamp_url": BANDCAMP_CODE, "duration_ms": 229_000},
    )
    assert saved.status_code == 200, saved.text
    assert (saved.json()["audio"]["plays_from"], saved.json()["audio"]["bandcamp_url"]) == (
        "bandcamp",
        BANDCAMP_TRACK,
    )
    version = (await browser.http.get(f"{ADMIN}/{release['id']}")).json()["version"]
    refused = await browser.http.patch(
        f"{ADMIN}/{release['id']}", json={"version": version, "bandcamp_url": BANDCAMP_CODE}
    )
    assert (refused.status_code, refused.json()["code"]) == (422, "discography.not_bandcamp")
    assert "bandcamp_url" in refused.json()["errors"]
    album = await browser.http.patch(
        f"{ADMIN}/{release['id']}", json={"version": version, "bandcamp_url": BANDCAMP_ALBUM}
    )
    assert album.status_code == 200, album.text
    assert album.json()["bandcamp_url"] == BANDCAMP_ALBUM
    assert album.json()["unplayable"] == 0
    await _publish(browser, release["id"])
    browser.forget()

    status, shown = await _read(browser, release["slug"])
    assert status == 200
    lines = {line["title"]: line for line in shown["tracks"]}
    assert {
        title: (
            line["plays_from"],
            line["bandcamp_url"],
            line["stream_url"],
            line["soundcloud_url"],
        )
        for title, line in lines.items()
    } == {
        "Own": ("bandcamp", BANDCAMP_TRACK, None, None),
        "Album's": ("bandcamp", BANDCAMP_ALBUM, None, None),
    }
    page = await browser.http.get(f"{API}/releases/{release['slug']}/tracks/{own['slug']}")
    assert (page.status_code, page.json()["bandcamp_url"]) == (200, BANDCAMP_TRACK)
    cards = await browser.http.get(f"{API}/tracks", params={"ids": fallback["id"]})
    assert [each["bandcamp_url"] for each in cards.json()["items"]] == [BANDCAMP_ALBUM]
    sitemap = await browser.http.get("/sitemap.xml", extensions=UNCHECKED)
    assert f"/music/{release['slug']}/{own['slug']}</loc>" in sitemap.text


# --- the refusals and the body limits ------------------------------------------------------


async def test_a_song_the_site_cant_take_is_refused_before_its_sent(browser: Browser) -> None:
    await browser.as_new("member", "editor")

    # 60 to 100 MB is most good WAV files (the owner on staging, 2026-12-24).
    for size in (61 * MB, 100 * MB, 500 * MB):
        taken = await browser.ticket("Catalyst.wav", size)
        assert taken.status_code == 201, taken.text
        assert taken.json()["url"] is None
        assert taken.json()["parts"]["count"] == -(-size // (16 * MB))

    too_large = await browser.ticket("huge.wav", 500 * MB + 1)
    assert (too_large.status_code, too_large.json()["code"]) == (413, "discography.too_large")
    assert "over 500 MB" in too_large.json()["detail"]
    not_audio = await browser.ticket("song.m4a", 5 * MB)
    assert (not_audio.status_code, not_audio.json()["code"]) == (415, "discography.not_audio")


async def test_a_file_that_isnt_audio_is_refused_as_it_lands_and_leaves_nothing(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    track = await _linked(browser, release["id"])
    renamed = bytes([0, 0, 0, 0x20]) + b"ftypM4A " + bytes(2000)

    for answer in (
        await browser.upload_track(release["id"], b"<html>no song</html>" * 200, "a.wav"),
        await browser.upload_track(release["id"], renamed, "really an m4a.wav"),
        await browser.replace_audio(track["id"], renamed, "really an m4a.wav"),
    ):
        assert (answer.status_code, answer.json()["code"]) == (415, "discography.not_audio")

    after = (await browser.http.get(f"{ADMIN}/{release['id']}")).json()
    assert [each["id"] for each in after["tracks"]] == [track["id"]]
    assert after["tracks"][0]["audio"]["master_name"] is None
    assert masters() == []


async def test_a_song_over_an_hour_is_a_track_that_says_why_it_cant_play(browser: Browser) -> None:
    """Its length is read once it's all there, by the job (decision 0117)."""
    await browser.as_new("member", "editor")
    release = await _release(browser)
    uploaded = await browser.upload_track(release["id"], silence(61 * 60), "set.flac")
    assert uploaded.status_code == 201, uploaded.text
    await browser.run_jobs()
    shown = (await browser.http.get(f"{API}/admin/tracks/{uploaded.json()['id']}")).json()["audio"]
    assert (shown["state"], shown["error"]) == ("failed", "discography.too_long")
    assert shown["error_words"]


async def test_a_link_that_isnt_a_soundcloud_track_is_refused_and_leaves_no_track(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    not_soundcloud = await browser.http.post(
        f"{ADMIN}/{release['id']}/tracks",
        json={"title": "A profile", "soundcloud_url": "https://soundcloud.com/petrodestroys"},
    )
    assert (not_soundcloud.status_code, not_soundcloud.json()["code"]) == (
        422,
        "discography.not_soundcloud",
    )
    after = (await browser.http.get(f"{ADMIN}/{release['id']}")).json()
    assert after["tracks"] == []


async def test_every_route_takes_the_sites_limit_and_no_more(browser: Browser) -> None:
    """A song's file goes straight to the bucket, so none needs more (0.1.9)."""
    await browser.as_new("member", "editor")
    release = await _release(browser)
    track = await _linked(browser, release["id"])

    for method, path in (
        ("POST", f"{ADMIN}/{release['id']}/tracks/upload"),
        ("POST", f"{API}/admin/singles"),
        ("PUT", f"{API}/admin/tracks/{track['id']}/audio"),
    ):
        whole = await browser.http.request(
            method, path, files={"file": ("a.wav", bytes(2 * MB), "application/octet-stream")}
        )
        assert (whole.status_code, whole.json()["code"]) == (413, "kernel.too_large"), path

    words = "la " * (MB // 2)  # past the site's 1 MB as JSON
    saved = await browser.http.patch(
        f"{API}/admin/tracks/{track['id']}", json={"version": track["version"], "lyrics": words}
    )
    assert (saved.status_code, saved.json()["code"]) == (413, "kernel.too_large")


# --- a song's file in parts (0.1.9, `dev plans/contracts/masters-in-parts.md`, decision 0117) --

#: A part's size here: the least a store joins, so a big song is a small one.
PART = 5 * MB


@pytest.fixture
def small_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    from kernel import uploads

    monkeypatch.setattr(uploads, "PART_BYTES", PART)


async def test_a_big_song_goes_in_parts_and_a_spend_names_the_one_missing(
    browser: Browser, small_parts: None
) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    data = master(33.0)
    assert PART < len(data) < 2 * PART

    given = (await browser.ticket("Catalyst.wav", len(data))).json()
    assert (given["url"], given["headers"]) == (None, {})
    assert given["parts"] == {"size": PART, "count": 2}
    spend = f"{ADMIN}/{release['id']}/tracks/upload"
    await put(await browser.part(given["id"], 1), data[:PART])
    early = await browser.http.post(spend, json={"upload_id": given["id"]})
    assert early.status_code == 409, early.text
    assert (early.json()["code"], early.json()["missing"]) == ("kernel.upload_missing", [2])

    # One that landed short isn't the part (moto checks no signature): it's named, and sent again.
    await put(await browser.part(given["id"], 2), data[PART:-1])
    short = await browser.http.post(spend, json={"upload_id": given["id"]})
    assert (short.status_code, short.json()["code"]) == (409, "kernel.upload_missing"), short.text
    assert short.json()["missing"] == [2]

    await put(await browser.part(given["id"], 2), data[PART:])
    made = await browser.http.post(spend, json={"upload_id": given["id"]})
    assert made.status_code == 201, made.text
    assert (made.json()["title"], made.json()["audio"]["master_bytes"]) == ("Catalyst", len(data))
    await browser.run_jobs()
    played = (await browser.http.get(f"{API}/admin/tracks/{made.json()['id']}")).json()["audio"]
    assert played["state"] == "ready"
    assert abs(played["duration_ms"] - 33000) <= 50

    again = await browser.http.post(spend, json={"upload_id": given["id"]})
    assert (again.status_code, again.json()["code"]) == (404, "kernel.upload_not_found")


async def test_parts_are_linked_for_their_own_person_and_only_those_the_song_has(
    browser: Browser, small_parts: None
) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    given = (await browser.ticket("Catalyst.wav", PART + 1)).json()
    where = f"{MASTERS}/{given['id']}/parts"
    for numbers in ([], [3], [1, 1], list(range(1, 10))):
        refused = await browser.http.post(where, json={"numbers": numbers})
        assert refused.status_code == 422, (numbers, refused.text)

    another = browser.stranger()
    await another.as_new("member", "editor")
    spend = {"upload_id": given["id"]}
    for answer in (
        await another.http.post(where, json={"numbers": [1]}),
        await another.http.post(f"{ADMIN}/{release['id']}/tracks/upload", json=spend),
        await another.http.post(f"{API}/admin/singles", json=spend),
    ):
        assert (answer.status_code, answer.json()["code"]) == (404, "kernel.upload_not_found")
    await another.http.aclose()


async def test_a_song_given_up_leaves_nothing_in_the_bucket(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    sent = await browser.sent(master(1.0))
    assert len(masters()) == 1
    where = f"{MASTERS}/{sent['upload_id']}"
    assert (await browser.http.delete(where)).status_code == 204
    assert masters() == []
    spent = await browser.http.post(f"{API}/admin/singles", json=sent)
    assert (spent.status_code, spent.json()["code"]) == (404, "kernel.upload_not_found")


# --- a single from a file (0.1.6, the video contract's §2 F) -------------------------------


async def test_an_editor_uploads_a_single_a_draft_that_goes_live_once_its_stream_is_made(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    name = f"Night Drive {uuid.uuid4().hex[:6]}"
    data = master(8.0)
    assert len(data) > 1 * MB  # past the site's MAX_BODY_BYTES: it never goes through the app

    made = await browser.upload_single(data, f"{name}.wav")
    assert made.status_code == 201, made.text
    track = made.json()
    assert (track["title"], track["release_title"], track["number"]) == (name, name, 1)
    assert (track["audio"]["state"], track["audio"]["master_name"]) == ("processing", f"{name}.wav")
    assert (track["release_status"], track["publish_when_ready"]) == ("draft", True)
    release = (await browser.http.get(f"{ADMIN}/{track['release_id']}")).json()
    assert (release["kind"], release["status"], release["title"]) == ("single", "draft", name)
    assert [each["id"] for each in release["tracks"]] == [track["id"]]
    assert (await _read(browser, release["slug"]))[0] == 404  # a draft until it can play

    await browser.run_jobs()

    done = (await browser.http.get(f"{ADMIN}/{track['release_id']}")).json()
    assert (done["status"], done["tracks"][0]["audio"]["state"]) == ("published", "ready")
    ready = (await browser.http.get(f"{API}/admin/tracks/{track['id']}")).json()
    assert (ready["release_status"], ready["publish_when_ready"]) == ("published", False)
    browser.forget()
    status, shown = await _read(browser, release["slug"])
    assert status == 200, shown
    [line] = shown["tracks"]
    assert line["plays_from"] == "upload"


async def test_a_single_whose_file_isnt_audio_is_refused_and_leaves_no_release(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    before = [each["id"] for each in (await browser.http.get(ADMIN)).json()["items"]]
    not_audio = await browser.upload_single(b"<html>no song</html>" * 200, "a.wav")
    assert (not_audio.status_code, not_audio.json()["code"]) == (415, "discography.not_audio")
    after = [each["id"] for each in (await browser.http.get(ADMIN)).json()["items"]]
    assert after == before


async def test_a_single_over_an_hour_is_kept_a_draft_that_says_why(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    made = await browser.upload_single(silence(61 * 60), "set.flac")
    assert made.status_code == 201, made.text
    await browser.run_jobs()
    shown = (await browser.http.get(f"{API}/admin/tracks/{made.json()['id']}")).json()
    assert (shown["audio"]["state"], shown["audio"]["error"]) == ("failed", "discography.too_long")
    assert shown["release_status"] == "draft"


# --- replacing, removing and retrying the upload -------------------------------------------


async def test_a_replaced_upload_plays_the_new_stream_and_a_removed_one_falls_back_to_the_link(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    track = (await browser.upload_track(release["id"], master(2.0))).json()
    await browser.run_jobs()
    first = (await browser.http.get(f"{API}/admin/tracks/{track['id']}")).json()
    assert first["audio"]["state"] == "ready"

    replaced = await browser.replace_audio(track["id"], master(3.0))
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["audio"]["state"] == "processing"
    assert replaced.json()["audio"]["stream_url"] == first["audio"]["stream_url"]  # plays on
    await browser.run_jobs()
    second = (await browser.http.get(f"{API}/admin/tracks/{track['id']}")).json()
    assert abs(second["audio"]["duration_ms"] - 3000) <= 50
    assert second["audio"]["stream_url"] != first["audio"]["stream_url"]

    linked = await browser.http.patch(
        f"{API}/admin/tracks/{track['id']}",
        json={"version": second["version"], "soundcloud_url": TRACK_LINK},
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["audio"]["plays_from"] == "upload"  # the upload first, the link behind it
    removed = await browser.http.delete(f"{API}/admin/tracks/{track['id']}/audio")
    assert removed.status_code == 200, removed.text
    assert (removed.json()["audio"]["state"], removed.json()["audio"]["plays_from"]) == (
        "none",
        "soundcloud",
    )
    nothing = await browser.http.post(f"{API}/admin/tracks/{track['id']}/audio/retry")
    assert (nothing.status_code, nothing.json()["code"]) == (409, "discography.nothing_to_retry")


# --- covers, credits, roles and links ------------------------------------------------------


async def test_covers_are_library_images_whose_uses_are_recorded_and_let_go(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    front = (await browser.upload_image(unique_image())).json()
    back = (await browser.upload_image(unique_image())).json()
    missing = await browser.http.post(ADMIN, json={"title": "X", "cover_id": str(uuid.uuid4())})
    assert (missing.status_code, missing.json()["code"]) == (422, "discography.cover_not_found")

    release = await _release(browser, title="Covered", cover_id=front["id"])
    assert release["cover"]["url"] == front["url"]
    saved = await browser.http.patch(
        f"{ADMIN}/{release['id']}", json={"version": 1, "back_cover_id": back["id"]}
    )
    assert saved.json()["back_cover"]["url"] == back["url"]
    use = {"label": "Covered", "link": f"/admin/music/{release['id']}"}
    for image in (front, back):
        uses = (await browser.http.get(f"/api/media/admin/images/{image['id']}")).json()["uses"]
        assert use in uses

    await _linked(browser, release["id"])
    await _publish(browser, release["id"])
    site = await browser.http.get(f"/music/{release['slug']}", extensions=UNCHECKED)
    assert f'<meta property="og:image" content="{front["url"]}"' in site.text

    version = (await browser.http.get(f"{ADMIN}/{release['id']}")).json()["version"]
    cleared = await browser.http.patch(
        f"{ADMIN}/{release['id']}", json={"version": version, "cover_id": None}
    )
    assert (cleared.status_code, cleared.json()["cover"]) == (200, None)
    uses = (await browser.http.get(f"/api/media/admin/images/{front['id']}")).json()["uses"]
    assert use not in uses
    uses = (await browser.http.get(f"/api/media/admin/images/{back['id']}")).json()["uses"]
    assert use in uses


async def test_credits_name_people_the_credits_board_gathers_and_a_used_role_stays(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    roles = (await browser.http.get(f"{API}/admin/roles")).json()["items"]
    by_name = {each["name"]: each["id"] for each in roles}
    assert {"Artist", "Featuring", "Produced by", "Written by", "Mastered by"} <= set(by_name)
    name = f"Petro {uuid.uuid4().hex[:6]}"
    release = await _release(browser, title="Credited")
    saved = await browser.http.patch(
        f"{ADMIN}/{release['id']}",
        json={
            "version": 1,
            "credits": [
                {"role_id": by_name["Artist"], "name": name},
                {"role_id": by_name["Produced by"], "name": f" {name} "},
            ],
        },
    )
    assert saved.status_code == 200, saved.text
    assert [(each["role"], each["name"]) for each in saved.json()["credits"]] == [
        ("Artist", name),
        ("Produced by", name),
    ]
    people = (await browser.http.get(f"{API}/admin/people")).json()
    [person] = [each for each in people["items"] if each["name"] == name]
    assert (person["credits"], person["profile"]) == (2, "unlinked")
    assert "Credited" in person["credited_for"]

    renamed = await browser.http.patch(
        f"{API}/admin/people/{person['id']}",
        json={"version": person["version"], "profile": "collective"},
    )
    assert renamed.status_code == 200, renamed.text
    member = await browser.http.patch(
        f"{API}/admin/people/{person['id']}", json={"version": 2, "profile": "member"}
    )
    assert member.status_code == 422  # a member is named by `member_id`, never by itself

    keep = [{"id": each["id"], "name": each["name"]} for each in roles if each["name"] != "Artist"]
    in_use = await browser.http.put(f"{API}/admin/roles", json={"items": keep})
    assert (in_use.status_code, in_use.json()["code"]) == (409, "discography.role_in_use")

    cleared = await browser.http.patch(
        f"{ADMIN}/{release['id']}", json={"version": 2, "credits": []}
    )
    assert cleared.status_code == 200, cleared.text
    people = (await browser.http.get(f"{API}/admin/people")).json()["items"]
    assert name not in [each["name"] for each in people]  # gone with its last credit


async def test_a_credit_links_to_a_rosters_member_while_theyre_shown(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    roles = (await browser.http.get(f"{API}/admin/roles")).json()["items"]
    artist = next(each["id"] for each in roles if each["name"] == "Artist")
    name = f"petro {uuid.uuid4().hex[:8]}"
    at = slug()
    made = await browser.http.post(
        "/api/roster/admin/profiles", json={"name": f"The destroyer {name}", "slug": at}
    )
    assert made.status_code == 201, made.text
    profile = made.json()
    release = await _release(browser, title="Catalyst")
    saved = await browser.http.patch(
        f"{ADMIN}/{release['id']}",
        json={"version": 1, "credits": [{"role_id": artist, "name": name}]},
    )
    assert saved.status_code == 200, saved.text
    await _linked(browser, release["id"])
    await _publish(browser, release["id"])

    found = await browser.http.get(f"{API}/admin/members", params={"q": name})
    assert found.status_code == 200, found.text
    [choice] = found.json()["items"]
    assert (choice["id"], choice["shown"]) == (profile["id"], False)
    bad = await browser.http.get(f"{API}/admin/members", params={"cursor": "nonsense"})
    assert (bad.status_code, bad.json()["code"]) == (422, "kernel.invalid_request")

    async def person() -> dict[str, Any]:
        people = (await browser.http.get(f"{API}/admin/people")).json()
        assert people["members_on"] is True
        [row] = [each for each in people["items"] if each["name"] == name]
        found: dict[str, Any] = row
        return found

    linked = await browser.http.patch(
        f"{API}/admin/people/{(await person())['id']}",
        json={"version": 1, "member_id": profile["id"]},
    )
    assert linked.status_code == 200, linked.text
    both = await browser.http.patch(
        f"{API}/admin/people/{(await person())['id']}",
        json={"version": 2, "member_id": profile["id"], "profile": "collective"},
    )
    assert both.status_code == 422, both.text
    row = await person()
    assert (row["profile"], row["member"]["state"]) == ("member", "hidden")

    _, said = await _read(browser, release["slug"])
    assert [each["path"] for each in said["credits"]] == [None]
    shown = await browser.http.patch(
        f"/api/roster/admin/profiles/{profile['id']}",
        json={"version": profile["version"], "shown": True},
    )
    assert shown.status_code == 200, shown.text
    _, said = await _read(browser, release["slug"])
    assert [(each["name"], each["path"]) for each in said["credits"]] == [
        (name, f"/collective/{at}")
    ]
    site = await browser.http.get(f"/music/{release['slug']}", extensions=UNCHECKED)
    assert f'<a href="/collective/{at}">{name}</a>' in site.text

    gone = await browser.http.delete(f"/api/roster/admin/profiles/{profile['id']}")
    assert gone.status_code == 204, gone.text
    await browser.run_jobs()
    # In the trash the name stays linked, for the profile may come back (hook 15): no link on
    # the site meanwhile. Gone for good, the name is unlinked.
    row = await person()
    assert (row["profile"], row["member"]["state"]) == ("member", "gone")
    _, said = await _read(browser, release["slug"])
    assert [each["path"] for each in said["credits"]] == [None]
    trash = "/api/kernel/admin/trash"
    held = await browser.http.get(trash, params={"type": "roster.profile", "thing": profile["id"]})
    [item] = held.json()["items"]
    forever = await browser.http.delete(f"{trash}/{item['id']}")
    assert forever.status_code == 204, forever.text
    await browser.run_jobs()
    row = await person()
    assert (row["profile"], row["member"], row["roster_profile_id"]) == ("unlinked", None, None)
    assert row["version"] == 3


async def test_streaming_links_are_read_by_their_platform_one_a_platform(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    spotify = "https://open.spotify.com/artist/0abc"
    bandcamp = "https://vibrantmindz.bandcamp.com/"
    put = await browser.http.put(f"{API}/admin/links", json={"links": [spotify, bandcamp]})
    assert put.status_code == 200, put.text
    assert [(each["platform"], each["label"]) for each in put.json()["items"]] == [
        ("spotify", "Spotify"),
        ("bandcamp", "Bandcamp"),
    ]
    twice = await browser.http.put(f"{API}/admin/links", json={"links": [spotify, spotify]})
    assert (twice.status_code, twice.json()["code"]) == (422, "discography.platform_twice")
    off = await browser.http.put(f"{API}/admin/links", json={"links": ["https://example.com/me"]})
    assert (off.status_code, off.json()["code"]) == (422, "discography.not_a_platform")

    release = await _release(browser)
    await _linked(browser, release["id"])
    linked = await browser.http.patch(
        f"{ADMIN}/{release['id']}", json={"version": 1, "links": [spotify]}
    )
    assert linked.status_code == 200, linked.text
    await _publish(browser, release["id"])
    browser.forget()
    assert [each["url"] for each in (await browser.http.get(f"{API}/links")).json()["items"]] == [
        spotify,
        bandcamp,
    ]
    assert (await _read(browser, release["slug"]))[1]["links"][0]["platform"] == "spotify"


async def test_lyrics_show_on_a_tracks_page_while_the_setting_is_on(browser: Browser) -> None:
    await browser.as_new("member", "admin")
    release = await _release(browser)
    track = await _linked(browser, release["id"], "Pray For You")
    words = "Pray for you\nevery night"
    saved = await browser.http.patch(
        f"{API}/admin/tracks/{track['id']}",
        json={"version": track["version"], "lyrics": words, "explicit": True},
    )
    assert saved.status_code == 200, saved.text
    await _publish(browser, release["id"])
    page = f"{API}/releases/{release['slug']}/tracks/{track['slug']}"
    shown = (await browser.http.get(page)).json()
    assert (shown["lyrics"], shown["has_lyrics"], shown["explicit"]) == (words, True, True)
    assert (await _read(browser, release["slug"]))[1]["explicit"] is True

    await _settings(browser, show_lyrics=False, show_explicit_badge=False)
    try:
        hidden = (await browser.http.get(page)).json()
        assert hidden["lyrics"] is None
        site = await browser.http.get(
            f"/music/{release['slug']}/{track['slug']}", extensions=UNCHECKED
        )
        assert "every night" not in site.text
        assert (await _read(browser, release["slug"]))[1]["explicit"] is False
    finally:
        await _settings(browser, show_lyrics=True, show_explicit_badge=True)


# --- the server's copy ---------------------------------------------------------------------


async def test_the_server_copy_of_a_release_a_track_the_library_and_a_draft(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    release = await _release(
        browser, title="Catalyst", kind="album", year=2025, summary="The first record."
    )
    track = (await browser.upload_track(release["id"], master(2.0), "Night Drive.wav")).json()
    await browser.run_jobs()
    draft = await _release(browser)
    await _linked(browser, draft["id"])
    await _publish(browser, release["id"])
    stream = (await browser.http.get(f"{API}/admin/tracks/{track['id']}")).json()["audio"][
        "stream_url"
    ]
    browser.forget()

    served = await browser.http.get(f"/music/{release['slug']}", extensions=UNCHECKED)
    assert served.status_code == 200, served.text
    html = served.text
    assert "<title>Catalyst · " in html
    assert "<h1>Catalyst</h1>" in html
    (album,) = [each for each in _json_ld(html) if each.get("@type") == "MusicAlbum"]
    assert album["name"] == "Catalyst"
    assert album["url"].endswith(f"/music/{release['slug']}")
    [item] = album["track"]["itemListElement"]
    assert (item["item"]["@type"], item["item"]["name"]) == ("MusicRecording", "Night Drive")
    assert item["item"]["duration"].startswith("PT")

    on_track = await browser.http.get(
        f"/music/{release['slug']}/{track['slug']}", extensions=UNCHECKED
    )
    assert on_track.status_code == 200, on_track.text
    (recording,) = [
        each for each in _json_ld(on_track.text) if each.get("@type") == "MusicRecording"
    ]
    assert recording["inAlbum"]["name"] == "Catalyst"

    library = await browser.http.get("/music", extensions=UNCHECKED)
    assert library.status_code == 200, library.text
    assert any(each.get("@type") == "ItemList" for each in _json_ld(library.text))
    assert (
        await browser.http.get(f"/music/{draft['slug']}", extensions=UNCHECKED)
    ).status_code == 404

    sitemap = (await browser.http.get("/sitemap.xml", extensions=UNCHECKED)).text
    llms = (await browser.http.get("/llms.txt", extensions=UNCHECKED)).text
    assert f"/music/{release['slug']}</loc>" in sitemap
    assert f"/music/{release['slug']}/{track['slug']}</loc>" in sitemap
    assert f"/music/{draft['slug']}</loc>" not in sitemap
    assert "[Catalyst](" in llms
    for text in (html, on_track.text, library.text, sitemap, llms):
        assert stream not in text  # no audio address goes to crawlers
        assert "/discography/stream/" not in text


# --- plays (0.1.1, `dev plans/contracts/audio-player.md` §2 and §7) -----------------------


async def _week(browser: Browser) -> dict[str, Any]:
    read = await browser.http.get(f"{API}/admin/plays")
    assert read.status_code == 200, read.text
    week: dict[str, Any] = read.json()
    return week


async def test_a_play_counts_once_for_a_live_track_that_plays_and_never_for_a_draft(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    release = await _release(browser)
    plays = await _linked(browser, release["id"], f"Heard {uuid.uuid4().hex[:6]}")
    silent = await browser.http.post(f"{ADMIN}/{release['id']}/tracks", json={"title": "Waits"})
    assert silent.status_code == 201, silent.text
    await _publish(browser, release["id"])
    draft = await _linked(browser, (await _release(browser))["id"])
    shown = (await _read(browser, release["slug"]))[1]
    assert [line["id"] for line in shown["tracks"]] == [plays["id"]]
    before = await _week(browser)
    browser.forget()

    for each in (plays["id"], plays["id"], silent.json()["id"], draft["id"], NOBODY):
        answer = await browser.http.post(f"{API}/tracks/{each}/plays")
        assert (answer.status_code, answer.content) == (204, b""), answer.text
    assert (await browser.http.post(f"{API}/tracks/not-an-id/plays")).status_code == 422

    await browser.as_new("member", "editor")
    after = await _week(browser)
    assert after["this_week"] == before["this_week"] + 1
    assert set(after) == {"this_week", "last_week", "leading"}


async def test_the_61st_play_in_an_hour_from_one_address_is_429(browser: Browser) -> None:
    for _ in range(60):
        answer = await browser.http.post(f"{API}/tracks/{NOBODY}/plays")
        assert answer.status_code == 204, answer.text
    sixty_first = await browser.http.post(f"{API}/tracks/{NOBODY}/plays")
    assert sixty_first.status_code == 429, sixty_first.text
    assert sixty_first.json()["code"] == "kernel.rate_limited"


# --- reads by id (0.1.2, `dev plans/contracts/featured.md` §2) --------------------------------


async def test_the_reads_by_id_answer_live_ones_in_the_order_given(browser: Browser) -> None:
    await browser.as_new("editor")
    first = await _release(browser, title="Catalyst")
    second = await _release(browser, title="Unified Vibration")
    draft = await _release(browser, title="A draft")
    one = await _linked(browser, first["id"], "Catalyst (full album)")
    two = await _linked(browser, second["id"], "Gather Around")
    three = await _linked(browser, second["id"], "Hook It Up")
    hidden = await _linked(browser, draft["id"], "Not yet")
    await _publish(browser, first["id"])
    await _publish(browser, second["id"])
    browser.forget()
    releases = await browser.http.get(
        f"{API}/releases",
        params=[("ids", second["id"]), ("ids", draft["id"]), ("ids", first["id"])],
    )
    assert releases.status_code == 200, releases.text
    assert [each["title"] for each in releases.json()["items"]] == ["Unified Vibration", "Catalyst"]
    assert releases.json()["next_cursor"] is None
    tracks = await browser.http.get(
        f"{API}/tracks",
        params=[
            ("ids", three["id"]),
            ("ids", hidden["id"]),
            ("ids", one["id"]),
            ("ids", two["id"]),
        ],
    )
    assert tracks.status_code == 200, tracks.text
    items = tracks.json()["items"]
    assert [(each["title"], each["number"]) for each in items] == [
        ("Hook It Up", 2),
        ("Catalyst (full album)", 1),
        ("Gather Around", 1),
    ]
    assert items[0]["release"]["path"] == f"/music/{second['slug']}"
    assert set(items[0]["release"]) == {"title", "slug", "artist_line", "cover", "path"}
    many = await browser.http.get(f"{API}/tracks", params=[("ids", NOBODY)] * 51)
    assert (many.status_code, many.json()["code"]) == (422, "kernel.invalid_request")
    none = await browser.http.get(f"{API}/tracks")
    assert none.status_code == 422
    paged = await browser.http.get(
        f"{API}/releases", params=[("ids", first["id"]), ("cursor", "x")]
    )
    assert (paged.status_code, paged.json()["code"]) == (422, "kernel.invalid_request")
