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
        ("POST", VIDEOS),
        ("GET", VIDEOS),
        ("GET", f"{VIDEOS}/{SOME}"),
        ("PATCH", f"{VIDEOS}/{SOME}"),
        ("PUT", f"{VIDEOS}/{SOME}/captions"),
        ("DELETE", f"{VIDEOS}/{SOME}/captions"),
        ("DELETE", f"{VIDEOS}/{SOME}"),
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
    assert set(given) == {"id", "url", "headers", "expires_at"}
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
