"""media 0.2.0's videos over HTTP only (`dev plans/contracts/video-and-players.md`
§2 D and §7): who may call each route, and what each answers. The browser's
PUT goes straight to the fake bucket with `requests`, which moto answers as
R2 would. Nothing here imports media."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Sequence
from typing import Any

import pytest
import requests

from .conftest import STORAGE, Browser, unique_image

UPLOADS = "/api/media/admin/videos/uploads"
VIDEOS = "/api/media/admin/videos"
PUBLIC = "/api/media/videos"
SOME = "00000000-0000-0000-0000-000000000001"
MB = 1024 * 1024

MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2avc1mp41" + b"\x00" * 64
WEBM = b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81\x01" + b"\x00" * 64
VTT = b"WEBVTT\n\n00:00.000 --> 00:02.000\nHello there.\n"


def _bucket() -> Any:
    from kernel import storage

    return storage._client(
        STORAGE["STORAGE_ENDPOINT_URL"],
        "auto",
        STORAGE["STORAGE_ACCESS_KEY_ID"],
        STORAGE["STORAGE_SECRET_ACCESS_KEY"],
    )


def stored(prefix: str) -> list[str]:
    """Every key in the public bucket under `prefix`."""
    found = _bucket().list_objects_v2(Bucket=STORAGE["STORAGE_PUBLIC_BUCKET"], Prefix=prefix)
    return sorted(each["Key"] for each in found.get("Contents", []))


async def ticket(
    browser: Browser, data: bytes = MP4, *, name: str = "Clip.mp4", kind: str = "video/mp4"
) -> dict[str, Any]:
    made = await browser.http.post(
        UPLOADS, json={"filename": name, "content_type": kind, "size": len(data)}
    )
    assert made.status_code == 201, made.text
    return dict(made.json())


async def put(answer: dict[str, Any], data: bytes = MP4) -> None:
    sent = await asyncio.to_thread(
        requests.put, answer["url"], data=data, headers=answer["headers"], timeout=10
    )
    assert sent.status_code == 200, sent.text


async def finish(
    browser: Browser,
    upload_id: str,
    *,
    title: str = "Live at the Paradise",
    frame: bytes | None = None,
    sizes: Sequence[int] = (192_000, 1280, 720),
) -> Any:
    duration, width, height = sizes
    return await browser.http.post(
        VIDEOS,
        data={
            "upload_id": upload_id,
            "title": title,
            "duration_ms": str(duration),
            "width": str(width),
            "height": str(height),
        },
        files={"frame": ("frame.webp", frame or unique_image("WEBP", (1280, 720)), "image/webp")},
    )


async def a_video(browser: Browser, data: bytes = MP4, **kwargs: Any) -> dict[str, Any]:
    given = await ticket(browser, data, **kwargs)
    await put(given, data)
    made = await finish(browser, given["id"])
    assert made.status_code == 201, made.text
    return dict(made.json())


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", UPLOADS),
        ("DELETE", f"{UPLOADS}/{SOME}"),
        ("POST", f"{UPLOADS}/{SOME}/parts"),
        ("POST", VIDEOS),
        ("GET", VIDEOS),
        ("GET", f"{VIDEOS}/{SOME}"),
        ("PATCH", f"{VIDEOS}/{SOME}"),
        ("PUT", f"{VIDEOS}/{SOME}/captions"),
        ("DELETE", f"{VIDEOS}/{SOME}/captions"),
        ("DELETE", f"{VIDEOS}/{SOME}"),
        ("POST", f"{VIDEOS}/{SOME}/uploads"),
        ("PUT", f"{VIDEOS}/{SOME}/file"),
        ("DELETE", f"{VIDEOS}/{SOME}/uploads/{SOME}"),
        ("POST", f"{VIDEOS}/{SOME}/uploads/{SOME}/parts"),
    ],
)
async def test_signed_out_is_401_and_a_member_is_403(
    browser: Browser, method: str, path: str
) -> None:
    signed_out = await browser.http.request(method, path)
    assert signed_out.status_code == 401, signed_out.text

    await browser.as_new("member")
    member = await browser.http.request(method, path)
    assert member.status_code == 403, member.text
    assert member.json()["code"] == "kernel.forbidden"


async def test_an_editor_uploads_a_video_straight_to_the_bucket(browser: Browser) -> None:
    editor = await browser.as_new("member", "editor")

    given = await ticket(browser)
    assert set(given) == {"id", "url", "headers", "expires_at", "parts"}
    assert given["parts"] is None
    assert given["headers"]["Content-Type"] == "video/mp4"
    await put(given)
    made = await finish(browser, given["id"])

    assert made.status_code == 201, made.text
    video = made.json()
    assert {
        "id",
        "version",
        "title",
        "src",
        "content_type",
        "bytes",
        "duration_ms",
        "width",
        "height",
        "filename",
        "poster",
        "poster_image_id",
        "captions",
        "youtube_url",
        "youtube_id",
        "uploaded_by",
        "created_at",
    } <= set(video)
    assert video["title"] == "Live at the Paradise"
    assert video["filename"] == "Clip.mp4"
    assert (video["content_type"], video["bytes"]) == ("video/mp4", len(MP4))
    assert (video["duration_ms"], video["width"], video["height"]) == (192_000, 1280, 720)
    assert video["src"].startswith(STORAGE["STORAGE_PUBLIC_URL"] + f"/media/videos/{video['id']}/")
    assert video["src"].endswith(".mp4")
    assert video["uploaded_by"]["id"] == editor.id
    assert video["captions"] is None
    assert video["poster_image_id"] is None
    # The first frame is the video's own poster, with its smaller copies: never in Images.
    poster = video["poster"]
    assert (poster["width"], poster["height"]) == (1280, 720)
    assert poster["url"].endswith(f"/media/videos/{video['id']}/frame-1-1280.webp")
    assert len(poster["srcset"].split(", ")) == 3  # 480, 960 and its own 1280
    images = await browser.http.get("/api/media/admin/images")
    assert not [each for each in images.json()["items"] if "/media/videos/" in each["url"]]
    keys = stored(f"media/videos/{video['id']}/")
    assert len(keys) == 4  # the file and three frames: 480, 960 and 1280 wide

    read = await browser.http.get(f"{VIDEOS}/{video['id']}")
    assert read.status_code == 200
    assert read.json()["used_in"] == []


async def test_a_webm_is_taken_too(browser: Browser) -> None:
    await browser.as_new("member", "editor")

    video = await a_video(browser, WEBM, name="Cypher.webm", kind="video/webm")

    assert video["content_type"] == "video/webm"
    assert video["src"].endswith(".webm")


async def test_a_ticket_past_500_mb_is_413_and_a_type_that_isnt_video_415(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")

    big = await browser.http.post(
        UPLOADS, json={"filename": "Huge.mp4", "content_type": "video/mp4", "size": 500 * MB + 1}
    )
    assert big.status_code == 413, big.text
    assert big.json()["code"] == "media.video_too_large"

    odd = await browser.http.post(
        UPLOADS, json={"filename": "Clip.mov", "content_type": "video/quicktime", "size": 100}
    )
    assert odd.status_code == 415, odd.text
    assert odd.json()["code"] == "media.not_video"


async def test_bytes_that_arent_mp4_or_webm_are_422_and_the_file_gone(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    data = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64

    name = f"Fake-{uuid.uuid4().hex}.mp4"
    given = await ticket(browser, data, name=name)
    await put(given, data)
    made = await finish(browser, given["id"])

    assert made.status_code == 422, made.text
    assert made.json()["code"] == "kernel.upload_mismatch"
    assert stored("media/videos/") == []
    listed = await browser.http.get(VIDEOS, params={"q": name})
    assert listed.json()["items"] == []


async def test_a_frame_that_isnt_an_image_is_refused_and_nothing_kept(browser: Browser) -> None:
    await browser.as_new("member", "editor")

    given = await ticket(browser)
    await put(given)
    made = await finish(browser, given["id"], frame=b"not a picture at all")

    # Refused as an image upload is, before the file is taken.
    assert made.status_code == 415, made.text
    assert made.json()["code"] == "media.not_an_image"
    assert stored("media/videos/") == []


async def test_a_finish_before_the_file_arrives_is_409(browser: Browser) -> None:
    await browser.as_new("member", "editor")

    given = await ticket(browser)
    made = await finish(browser, given["id"])

    assert made.status_code == 409, made.text
    assert made.json()["code"] == "kernel.upload_missing"


async def test_another_persons_ticket_is_404_and_a_cancel_is_204(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    given = await ticket(browser)
    await put(given)

    await browser.as_new("member", "editor")
    theirs = await finish(browser, given["id"])
    assert theirs.status_code == 404, theirs.text
    assert theirs.json()["code"] == "kernel.upload_not_found"
    mine = await ticket(browser)
    await put(mine)

    cancelled = await browser.http.delete(f"{UPLOADS}/{mine['id']}")
    assert cancelled.status_code == 204, cancelled.text
    again = await finish(browser, mine["id"])
    assert again.status_code == 404


async def test_the_list_is_newest_first_and_counts_those_without_captions(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    token = uuid.uuid4().hex
    first = await a_video(browser, name=f"First-{token}.mp4")
    second = await a_video(browser, name=f"Second-{token}.mp4")
    captioned = await browser.http.put(
        f"{VIDEOS}/{first['id']}/captions", files={"file": ("first.vtt", VTT, "text/vtt")}
    )
    assert captioned.status_code == 200, captioned.text

    listed = await browser.http.get(VIDEOS, params={"q": token})
    assert listed.status_code == 200
    page = listed.json()
    assert [each["id"] for each in page["items"]] == [second["id"], first["id"]]
    assert page["no_captions"] >= 1  # the whole library's: other tests' videos too
    assert page["next_cursor"] is None

    bare = await browser.http.get(VIDEOS, params={"q": token, "no_captions": "true"})
    assert [each["id"] for each in bare.json()["items"]] == [second["id"]]
    found = await browser.http.get(VIDEOS, params={"q": f"First-{token}"})
    assert [each["id"] for each in found.json()["items"]] == [first["id"]]


async def test_a_change_needs_the_version_and_a_youtube_link(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    video = await a_video(browser)
    one = f"{VIDEOS}/{video['id']}"

    changed = await browser.http.patch(
        one,
        json={
            "version": video["version"],
            "title": "Live at the Paradise (full set)",
            "youtube_url": "https://youtu.be/dQw4w9WgXcQ?t=42",
        },
    )
    assert changed.status_code == 200, changed.text
    shown = changed.json()
    assert shown["title"] == "Live at the Paradise (full set)"
    assert shown["youtube_id"] == "dQw4w9WgXcQ"
    assert shown["youtube_url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert shown["version"] == video["version"] + 1

    stale = await browser.http.patch(one, json={"version": video["version"], "title": "Old"})
    assert stale.status_code == 409, stale.text
    assert stale.json()["code"] == "media.changed"

    other = await browser.http.patch(
        one, json={"version": shown["version"], "youtube_url": "https://vimeo.com/76979871"}
    )
    assert other.status_code == 422, other.text
    assert other.json()["code"] == "media.not_youtube"

    cleared = await browser.http.patch(one, json={"version": shown["version"], "youtube_url": None})
    assert cleared.status_code == 200
    assert (cleared.json()["youtube_url"], cleared.json()["youtube_id"]) == (None, None)

    empty = await browser.http.patch(one, json={"version": cleared.json()["version"], "title": " "})
    assert empty.status_code == 422, empty.text


async def test_a_poster_from_images_is_a_use_of_that_image(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    video = await a_video(browser)
    image = (await browser.upload(unique_image("JPEG", (1600, 900)))).json()
    one = f"{VIDEOS}/{video['id']}"

    picked = await browser.http.patch(
        one, json={"version": video["version"], "poster_image_id": image["id"]}
    )
    assert picked.status_code == 200, picked.text
    assert picked.json()["poster_image_id"] == image["id"]
    assert picked.json()["poster"]["url"] == image["url"]
    held = await browser.http.delete(f"/api/media/admin/images/{image['id']}")
    assert held.status_code == 409
    assert held.json()["uses"][0]["label"] == "Live at the Paradise"

    # "Use the first frame" clears it, and the image is free again.
    frame = await browser.http.patch(
        one, json={"version": picked.json()["version"], "poster_image_id": None}
    )
    assert frame.json()["poster"]["url"].endswith("frame-1-1280.webp")
    freed = await browser.http.delete(f"/api/media/admin/images/{image['id']}")
    assert freed.status_code == 204, freed.text

    missing = await browser.http.patch(
        one, json={"version": frame.json()["version"], "poster_image_id": str(uuid.uuid4())}
    )
    assert missing.status_code == 404, missing.text


async def test_captions_are_webvtt_of_up_to_1_mb(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    video = await a_video(browser)
    captions = f"{VIDEOS}/{video['id']}/captions"

    wrong = await browser.http.put(
        captions,
        files={"file": ("subs.srt", b"1\n00:00:00,000 --> 00:00:02,000\nHi\n", "text/plain")},
    )
    assert wrong.status_code == 422, wrong.text
    assert wrong.json()["code"] == "media.not_webvtt"
    big = await browser.http.put(
        captions, files={"file": ("big.vtt", b"WEBVTT\n\n" + b"a" * MB, "text/vtt")}
    )
    assert big.status_code == 422, big.text
    assert big.json()["code"] == "media.not_webvtt"  # CodeRabbit on #188

    added = await browser.http.put(captions, files={"file": ("subs.vtt", VTT, "text/vtt")})
    assert added.status_code == 200, added.text
    assert added.json()["captions"].endswith(".vtt")
    assert len(stored(f"media/videos/{video['id']}/")) == 5

    removed = await browser.http.delete(captions)
    assert removed.status_code == 200, removed.text
    assert removed.json()["captions"] is None


async def test_a_delete_is_refused_while_its_placed_and_takes_every_file_after(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kernel import refs

    await browser.as_new("member", "editor")
    video = await a_video(browser)
    placed = {uuid.UUID(video["id"])}

    class Placements(refs.Pointer):
        async def uses(self, db: Any, type: str, ids: Any) -> dict[uuid.UUID, list[refs.Use]]:
            assert type == "media.video"
            return {
                each: [refs.Use("Videos player", "/admin/featured?slot=videos")]
                for each in ids
                if each in placed
            }

    monkeypatch.setitem(refs._pointers, "featured", (Placements(),))

    read = await browser.http.get(f"{VIDEOS}/{video['id']}")
    assert read.json()["used_in"] == [
        {"label": "Videos player", "link": "/admin/featured?slot=videos"}
    ]
    held = await browser.http.delete(f"{VIDEOS}/{video['id']}")
    assert held.status_code == 409, held.text
    assert held.json()["code"] == "media.in_use"
    assert held.json()["uses"][0]["label"] == "Videos player"

    placed.clear()
    gone = await browser.http.delete(f"{VIDEOS}/{video['id']}")
    assert gone.status_code == 204, gone.text
    for _ in range(50):
        if not stored(f"media/videos/{video['id']}/"):
            break
        await asyncio.sleep(0.02)
    assert stored(f"media/videos/{video['id']}/") == []
    again = await browser.http.get(f"{VIDEOS}/{video['id']}")
    assert again.status_code == 404


async def test_the_public_read_gives_what_plays_cached_for_a_minute(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    video = await a_video(browser)
    await browser.http.post("/api/auth/sign-out")

    read = await browser.http.get(PUBLIC, params={"ids": f"{video['id']},{SOME}"})

    assert read.status_code == 200, read.text
    assert read.headers["cache-control"] == "public, max-age=60"
    items = read.json()["items"]
    assert len(items) == 1
    assert set(items[0]) == {
        "id",
        "title",
        "src",
        "type",
        "poster",
        "captions",
        "duration_ms",
        "width",
        "height",
        "youtube_id",
    }
    assert items[0]["type"] == "video/mp4"
    assert set(items[0]["poster"]) == {"url", "srcset", "width", "height"}

    many = await browser.http.get(
        PUBLIC, params={"ids": ",".join(str(uuid.uuid4()) for _ in range(51))}
    )
    assert many.status_code == 422, many.text


async def test_the_sites_policy_lets_the_video_tab_play_a_picked_file(browser: Browser) -> None:
    """The browser measures a picked video in a <video> from a blob: address before
    it's sent: media-src allows blob: while media is on (Codex on #188)."""
    page = await browser.http.get("/admin/media")

    policy = page.headers["content-security-policy"]
    media_src = next(part for part in policy.split(";") if part.strip().startswith("media-src"))
    assert "blob:" in media_src.split()
    others = [part for part in policy.split(";") if not part.strip().startswith("media-src")]
    assert not [part for part in others if "blob:" in part]


# --- replace (media 0.2.4, `dev plans/contracts/video-replace.md`) ------------------------


async def replace_ticket(
    browser: Browser,
    video_id: str,
    data: bytes = WEBM,
    *,
    name: str = "Recut.webm",
    kind: str = "video/webm",
) -> Any:
    return await browser.http.post(
        f"{VIDEOS}/{video_id}/uploads",
        json={"filename": name, "content_type": kind, "size": len(data)},
    )


async def replace(
    browser: Browser,
    video_id: str,
    upload_id: str,
    *,
    sizes: Sequence[int] = (95_000, 1920, 1080),
) -> Any:
    duration, width, height = sizes
    return await browser.http.put(
        f"{VIDEOS}/{video_id}/file",
        data={
            "upload_id": upload_id,
            "duration_ms": str(duration),
            "width": str(width),
            "height": str(height),
        },
        files={"frame": ("frame.webp", unique_image("WEBP", (width, height)), "image/webp")},
    )


async def _role(admin: Browser, *permissions: str) -> str:
    role = f"videos-{uuid.uuid4().hex[:8]}"
    made = await admin.http.post(
        "/api/auth/admin/roles",
        json={"id": role, "name": f"Videos {role[-8:]}", "permissions": list(permissions)},
    )
    assert made.status_code == 201, made.text
    return role


async def test_a_replace_keeps_the_id_and_what_staff_set_and_takes_the_new_file(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    video = await a_video(browser)
    one = f"{VIDEOS}/{video['id']}"
    image = (await browser.upload(unique_image("JPEG", (1600, 900)))).json()
    changed = await browser.http.patch(
        one,
        json={
            "version": video["version"],
            "title": "Live at the Paradise (recut)",
            "youtube_url": "https://youtu.be/dQw4w9WgXcQ",
            "poster_image_id": image["id"],
        },
    )
    assert changed.status_code == 200, changed.text
    captioned = await browser.http.put(
        f"{one}/captions", files={"file": ("live.vtt", VTT, "text/vtt")}
    )
    assert captioned.status_code == 200, captioned.text
    before = captioned.json()
    old = stored(f"media/videos/{video['id']}/")

    given = await replace_ticket(browser, video["id"])
    assert given.status_code == 201, given.text
    await put(given.json(), WEBM)
    replaced = await replace(browser, video["id"], given.json()["id"])
    assert replaced.status_code == 200, replaced.text
    after = replaced.json()

    assert after["id"] == video["id"]
    assert after["version"] == before["version"] + 1
    for kept in ("title", "youtube_url", "youtube_id", "poster_image_id", "captions", "created_at"):
        assert after[kept] == before[kept], kept
    assert after["uploaded_by"] == before["uploaded_by"]
    assert (after["content_type"], after["filename"]) == ("video/webm", "Recut.webm")
    assert (after["duration_ms"], after["width"], after["height"]) == (95_000, 1920, 1080)
    assert after["bytes"] == len(WEBM)
    assert after["src"] != before["src"]
    assert after["src"].endswith(".webm")
    assert after["used_in"] == []

    # The old file and its first frame stay a day, so a page already playing it finishes.
    now = stored(f"media/videos/{video['id']}/")
    assert set(old) <= set(now)
    await browser.run_jobs()
    assert set(old) <= set(stored(f"media/videos/{video['id']}/"))

    await browser.advance(24 * 60 * 60 + 1)
    await browser.run_jobs()
    left = stored(f"media/videos/{video['id']}/")
    gone = set(old) - set(left)
    assert gone, "the old files outlived their day"
    assert all(not key.endswith(".vtt") for key in gone), "the captions went with the old file"
    assert any(after["src"].endswith(key) for key in left)
    assert set(left) == set(now) - gone


async def test_a_video_with_its_first_frame_shows_the_new_files_frame(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    video = await a_video(browser)
    given = await replace_ticket(browser, video["id"])
    await put(given.json(), WEBM)
    replaced = await replace(browser, video["id"], given.json()["id"])
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["poster_image_id"] is None
    assert replaced.json()["poster"]["url"] != video["poster"]["url"]
    assert replaced.json()["poster"]["width"] == 1920


async def test_a_ticket_for_another_video_or_a_new_one_is_422_and_its_file_gone(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    first = await a_video(browser)
    second = await a_video(browser)
    held = stored(f"media/videos/{second['id']}/")

    for_second = await replace_ticket(browser, second["id"])
    await put(for_second.json(), WEBM)
    crossed = await replace(browser, first["id"], for_second.json()["id"])
    assert crossed.status_code == 422, crossed.text
    assert crossed.json()["code"] == "kernel.upload_mismatch"
    for _ in range(50):
        if stored(f"media/videos/{second['id']}/") == held:
            break
        await asyncio.sleep(0.02)
    assert stored(f"media/videos/{second['id']}/") == held

    new_one = await ticket(browser)
    await put(new_one)
    refused = await replace(browser, first["id"], new_one["id"])
    assert refused.status_code == 422, refused.text
    assert refused.json()["code"] == "kernel.upload_mismatch"

    unchanged = await browser.http.get(f"{VIDEOS}/{first['id']}")
    assert (unchanged.json()["version"], unchanged.json()["src"]) == (
        first["version"],
        first["src"],
    )


async def test_bytes_that_arent_video_leave_the_video_as_it_was(browser: Browser) -> None:
    await browser.as_new("member", "editor")
    video = await a_video(browser)
    data = b"%PDF-1.7 not a video" + b"\x00" * 64
    given = await replace_ticket(browser, video["id"], data, name="Recut.mp4", kind="video/mp4")
    await put(given.json(), data)
    refused = await replace(browser, video["id"], given.json()["id"])
    assert refused.status_code == 422, refused.text
    assert refused.json()["code"] == "kernel.upload_mismatch"
    read = await browser.http.get(f"{VIDEOS}/{video['id']}")
    assert (read.json()["version"], read.json()["src"]) == (video["version"], video["src"])


async def test_a_replace_of_no_such_video_is_404_and_its_ticket_checked_as_an_uploads(
    browser: Browser,
) -> None:
    await browser.as_new("member", "editor")
    missing = await replace_ticket(browser, str(uuid.uuid4()))
    assert missing.status_code == 404, missing.text
    assert missing.json()["code"] == "media.video_not_found"

    video = await a_video(browser)
    too_big = await browser.http.post(
        f"{VIDEOS}/{video['id']}/uploads",
        json={"filename": "Huge.mp4", "content_type": "video/mp4", "size": 500 * MB + 1},
    )
    assert too_big.status_code == 413, too_big.text
    assert too_big.json()["code"] == "media.video_too_large"
    not_video = await replace_ticket(browser, video["id"], name="Song.mp3", kind="audio/mpeg")
    assert not_video.status_code == 415, not_video.text
    assert not_video.json()["code"] == "media.not_video"


# --- a big file in parts (decision 0115, `dev plans/contracts/uploads-in-parts.md`) -------------

#: A part's size here: the least a store joins, so a big file is a small one.
PART = 5 * MB


@pytest.fixture
def small_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    from kernel import uploads

    monkeypatch.setattr(uploads, "PART_BYTES", PART)


async def put_part(link: dict[str, Any], data: bytes) -> None:
    sent = await asyncio.to_thread(requests.put, link["url"], data=data, timeout=20)
    assert sent.status_code == 200, sent.text


async def test_a_big_video_goes_in_parts_and_a_finish_names_the_one_missing(
    browser: Browser, small_parts: None
) -> None:
    await browser.as_new("member", "editor")
    small = await ticket(browser)
    assert small["url"]
    assert small["parts"] is None

    data = MP4 + b"\x00" * PART
    given = await ticket(browser, data)
    assert (given["url"], given["headers"]) == (None, {})
    assert given["parts"] == {"size": PART, "count": 2}
    asked = await browser.http.post(f"{UPLOADS}/{given['id']}/parts", json={"numbers": [1, 2]})
    assert asked.status_code == 200, asked.text
    first, second = asked.json()["links"]
    assert (first["number"], second["number"]) == (1, 2)

    await put_part(first, data[:PART])
    early = await finish(browser, given["id"])
    assert early.status_code == 409, early.text
    assert (early.json()["code"], early.json()["missing"]) == ("kernel.upload_missing", [2])

    await put_part(second, data[PART:])
    made = await finish(browser, given["id"])
    assert made.status_code == 201, made.text
    assert (made.json()["bytes"], made.json()["content_type"]) == (len(data), "video/mp4")
    served = await asyncio.to_thread(
        _bucket().get_object,
        Bucket=STORAGE["STORAGE_PUBLIC_BUCKET"],
        Key=made.json()["src"][made.json()["src"].index("media/videos/") :],
    )
    assert served["Body"].read() == data


async def test_parts_are_linked_for_their_own_person_and_only_those_the_file_has(
    browser: Browser, small_parts: None
) -> None:
    await browser.as_new("member", "editor")
    given = await ticket(browser, MP4 + b"\x00" * PART)
    where = f"{UPLOADS}/{given['id']}/parts"
    for numbers in ([], [3], [1, 1], list(range(1, 10))):
        refused = await browser.http.post(where, json={"numbers": numbers})
        assert refused.status_code == 422, (numbers, refused.text)
    another = browser.stranger()
    await another.as_new("member", "editor")
    theirs = await another.http.post(where, json={"numbers": [1]})
    assert (theirs.status_code, theirs.json()["code"]) == (404, "kernel.upload_not_found")


async def test_a_replaces_parts_are_linked_under_its_own_video_only(
    browser: Browser, small_parts: None
) -> None:
    await browser.as_new("member", "editor")
    first = await a_video(browser)
    second = await a_video(browser)
    data = WEBM + b"\x00" * PART
    given = (await replace_ticket(browser, second["id"], data)).json()
    assert given["parts"] == {"size": PART, "count": 2}
    crossed = await browser.http.post(
        f"{VIDEOS}/{first['id']}/uploads/{given['id']}/parts", json={"numbers": [1]}
    )
    assert (crossed.status_code, crossed.json()["code"]) == (404, "kernel.upload_not_found")

    asked = await browser.http.post(
        f"{VIDEOS}/{second['id']}/uploads/{given['id']}/parts", json={"numbers": [1, 2]}
    )
    assert asked.status_code == 200, asked.text
    one, two = asked.json()["links"]
    await put_part(two, data[PART:])
    await put_part(one, data[:PART])
    done = await replace(browser, second["id"], given["id"])
    assert done.status_code == 200, done.text
    assert (done.json()["id"], done.json()["bytes"]) == (second["id"], len(data))


@pytest.mark.parametrize("deleted", [False, True], ids=["its video there", "its video deleted"])
async def test_a_replaces_ticket_is_never_a_new_videos(
    browser: Browser, small_parts: None, deleted: bool
) -> None:
    """A new video's routes take less than a replace's do, so they know none of
    its tickets, and one that outlives its video can't bring it back
    (CodeRabbit and cubic on #292)."""
    await browser.as_new("member", "editor")
    video = await a_video(browser)
    data = WEBM + b"\x00" * PART
    given = (await replace_ticket(browser, video["id"], data)).json()
    where = f"{VIDEOS}/{video['id']}"
    asked = await browser.http.post(
        f"{where}/uploads/{given['id']}/parts", json={"numbers": [1, 2]}
    )
    one, two = asked.json()["links"]
    await put_part(one, data[:PART])
    await put_part(two, data[PART:])
    if deleted:
        gone = await browser.http.delete(where)
        assert gone.status_code == 204, gone.text

    linked = await browser.http.post(f"{UPLOADS}/{given['id']}/parts", json={"numbers": [1]})
    assert (linked.status_code, linked.json().get("code")) == (404, "kernel.upload_not_found")
    made = await finish(browser, given["id"])
    assert (made.status_code, made.json().get("code")) == (404, "kernel.upload_not_found")

    read = await browser.http.get(where)
    if deleted:
        assert read.status_code == 404, read.text
    else:
        assert read.json()["src"] == video["src"]
        done = await replace(browser, video["id"], given["id"])  # its own route still takes it
        assert done.status_code == 200, done.text


@pytest.mark.parametrize("replacing", [False, True], ids=["a new video", "a replace"])
async def test_a_big_file_joined_by_a_finish_that_failed_isnt_sent_again(
    browser: Browser, small_parts: None, monkeypatch: pytest.MonkeyPatch, replacing: bool
) -> None:
    """The joined file is the parts' only copy: it stays for the next try, and
    goes with the ticket (CodeRabbit on #292)."""
    from kernel import storage

    await browser.as_new("member", "editor")
    data = WEBM + b"\x00" * PART
    if replacing:
        video = await a_video(browser)
        given = (await replace_ticket(browser, video["id"], data)).json()
        where = f"{VIDEOS}/{video['id']}/uploads/{given['id']}"
    else:
        given = await ticket(browser, data, name="Clip.webm", kind="video/webm")
        where = f"{UPLOADS}/{given['id']}"

    async def done() -> Any:
        if replacing:
            return await replace(browser, video["id"], given["id"])
        return await finish(browser, given["id"])

    links = (await browser.http.post(f"{where}/parts", json={"numbers": [1, 2]})).json()["links"]
    await put_part(links[0], data[:PART])
    await put_part(links[1], data[PART:])

    real = storage.put

    async def off(key: str, *args: Any, **kwargs: Any) -> Any:
        raise storage.StorageNotConfigured("off for a moment")

    monkeypatch.setattr(storage, "put", off)  # the first frame can't be kept
    failed = await done()
    assert (failed.status_code, failed.json()["code"]) == (503, "media.storage_off")
    monkeypatch.setattr(storage, "put", real)
    await asyncio.sleep(0.5)  # what a rollback deletes goes after the answer

    made = await done()
    assert made.status_code in (200, 201), made.text
    assert made.json()["bytes"] == len(data)


async def test_replace_takes_manage_and_its_ticket_is_cancelled_there(
    browser: Browser,
) -> None:
    await browser.as_new("member", "admin")
    video = await a_video(browser)
    uploader = browser.stranger()
    await uploader.as_new("member", await _role(browser, "media.video.upload"))
    refused = await replace_ticket(uploader, video["id"])
    assert refused.status_code == 403, refused.text
    nothing = await uploader.http.put(f"{VIDEOS}/{video['id']}/file")
    assert nothing.status_code == 403, nothing.text

    manager = browser.stranger()
    await manager.as_new("member", await _role(browser, "media.video.manage"))
    given = await replace_ticket(manager, video["id"])
    assert given.status_code == 201, given.text
    elsewhere = await manager.http.delete(f"{VIDEOS}/{SOME}/uploads/{given.json()['id']}")
    assert elsewhere.status_code == 404, elsewhere.text
    cancelled = await manager.http.delete(f"{VIDEOS}/{video['id']}/uploads/{given.json()['id']}")
    assert cancelled.status_code == 204, cancelled.text
    again = await manager.http.delete(f"{VIDEOS}/{video['id']}/uploads/{given.json()['id']}")
    assert again.status_code == 404, again.text
