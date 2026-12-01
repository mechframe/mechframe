"""media 0.2.0's videos, the parts with no database or bucket
(`dev plans/contracts/video-and-players.md` §2 D): what a file's first bytes
say it is, WebVTT, a YouTube link, a length, hook 11's line, and the first
frame's size and preparation."""

from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime

import pytest
from media import pictures, videos
from media.models import MediaVideo
from PIL import Image

MP4_HEAD = bytes([0, 0, 0, 24]) + b"ftypisom" + bytes(16)
WEBM_HEAD = bytes([0x1A, 0x45, 0xDF, 0xA3]) + bytes(16)
NEWLINE = bytes([10])
BOM = bytes([0xEF, 0xBB, 0xBF])


def test_a_files_start_says_whether_its_mp4_or_webm() -> None:
    assert videos.kind_of(MP4_HEAD) == "video/mp4"
    assert videos.kind_of(WEBM_HEAD) == "video/webm"
    assert videos.kind_of(b"RIFF" + bytes(8) + b"AVI ") is None
    assert videos.kind_of(b"") is None


@pytest.mark.parametrize(
    "data",
    [
        b"WEBVTT",
        b"WEBVTT" + NEWLINE + NEWLINE + b"00:00.000 --> 00:01.000" + NEWLINE + b"Hi",
        b"WEBVTT - Live at the Paradise" + NEWLINE,
        BOM + b"WEBVTT" + NEWLINE,
    ],
)
def test_webvtt_starts_with_its_name(data: bytes) -> None:
    assert videos.is_webvtt(data)


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"1" + NEWLINE + b"00:00:00,000 --> 00:00:02,000" + NEWLINE + b"Hi",  # SubRip
        b"WEBVTTX" + NEWLINE,
        b"webvtt" + NEWLINE,
        b"WEBVTT" + NEWLINE + bytes([0xFF, 0xFE]),  # not UTF-8
    ],
)
def test_anything_else_isnt_webvtt(data: bytes) -> None:
    assert not videos.is_webvtt(data)


def test_a_youtube_link_is_one_videos_id() -> None:
    assert videos.youtube_id("https://youtu.be/dQw4w9WgXcQ?t=42") == "dQw4w9WgXcQ"
    assert videos.youtube_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert videos.youtube_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert videos.youtube_id("https://vimeo.com/76979871") is None
    assert videos.youtube_id("https://www.youtube.com/playlist?list=PL0123456789") is None


@pytest.mark.parametrize(
    ("ms", "said"), [(1, "0:00"), (59_400, "0:59"), (192_000, "3:12"), (3_725_000, "1:02:05")]
)
def test_a_length_reads_as_people_say_it(ms: int, said: str) -> None:
    assert videos.length(ms) == said


def _video(**given: object) -> MediaVideo:
    at = datetime(2026, 11, 30, tzinfo=UTC)
    fields: dict[str, object] = {
        "id": uuid.uuid4(),
        "version": 1,
        "key": "media/videos/x/y.mp4",
        "content_type": "video/mp4",
        "byte_count": 1000,
        "duration_ms": 192_000,
        "width": 1920,
        "height": 1080,
        "filename": "Live.mp4",
        "title": "Live",
        "poster_image_id": None,
        "frame_version": 1,
        "captions_key": None,
        "youtube_url": None,
        "youtube_id": None,
        "uploaded_by": None,
        "created_at": at,
        "updated_at": at,
        **given,
    }
    return MediaVideo(**fields)


def test_hook_11s_line_says_its_length_and_what_it_has() -> None:
    assert videos.line(_video()) == "Uploaded, 3:12, no captions yet"
    assert (
        videos.line(_video(captions_key="media/videos/x/c.vtt")) == "Uploaded, 3:12, with captions"
    )
    linked = _video(
        youtube_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ", youtube_id="dQw4w9WgXcQ"
    )
    assert videos.line(linked) == "Uploaded, 3:12, and its YouTube link"


def test_every_file_a_video_has_is_named() -> None:
    video = _video(captions_key="media/videos/x/c.vtt")

    assert videos.keys(video) == [
        "media/videos/x/y.mp4",
        f"media/videos/{video.id}/frame-1-480.webp",
        f"media/videos/{video.id}/frame-1-960.webp",
        f"media/videos/{video.id}/frame-1-1600.webp",
        f"media/videos/{video.id}/frame-1-1920.webp",
        "media/videos/x/c.vtt",
    ]
    assert videos.keys(_video(frame_version=None)) == ["media/videos/x/y.mp4"]


@pytest.mark.parametrize(
    ("size", "kept"),
    [
        ((1280, 720), (1280, 720)),
        ((3840, 2160), (1920, 1080)),
        ((1080, 1920), (1080, 1920)),
        ((2160, 3840), (1350, 2400)),
        ((320, 240), (320, 240)),
    ],
)
def test_the_first_frame_keeps_the_videos_shape_at_most_1920_wide(
    size: tuple[int, int], kept: tuple[int, int]
) -> None:
    assert pictures.frame_size(*size) == kept


def _drawn(kind: str, size: tuple[int, int]) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (200, 40, 90)).save(out, kind)
    return out.getvalue()


@pytest.mark.parametrize("kind", ["WEBP", "PNG", "JPEG"])
def test_a_first_frame_is_kept_as_webp_at_the_videos_shape(kind: str) -> None:
    # Safari draws a canvas to PNG when asked for WebP: the server makes it WebP.
    prepared = pictures.prepare_frame(_drawn(kind, (1922, 1080)), 3840, 2160)

    assert (prepared.content_type, prepared.width, prepared.height) == ("image/webp", 1920, 1080)
    assert Image.open(io.BytesIO(prepared.data)).format == "WEBP"
    assert [width for width, _ in prepared.sizes] == [480, 960, 1600]


def test_a_first_frame_that_isnt_a_picture_is_refused() -> None:
    with pytest.raises(pictures.Refused):
        pictures.prepare_frame(b"not a picture", 1280, 720)
