"""kernel.storage against moto, an S3 in the test process (decision 0032).

moto answers for the endpoint conftest.py names, as R2 would: path-style,
SigV4, region `auto`. It doesn't check a signed link's signature or expiry;
test_storage_live.py does, against a real store, when one is set.
"""

from __future__ import annotations

import asyncio
import io
import re
import threading
from collections.abc import Iterator
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from moto import mock_aws

from kernel import storage
from kernel.config import reset_config

ENDPOINT = "https://r2.mechframe.test"
PRIVATE = "mechframe-private"
PUBLIC = "mechframe-public"
PUBLIC_URL = "https://files.mechframe.test"
KEY_ID = "test-key-id-AKIA0000"
SECRET = "test-secret-do-not-print-8c1f"
STORAGE_ENV = {
    "STORAGE_ENDPOINT_URL": ENDPOINT,
    "STORAGE_ACCESS_KEY_ID": KEY_ID,
    "STORAGE_SECRET_ACCESS_KEY": SECRET,
    "STORAGE_BUCKET": PRIVATE,
    "STORAGE_PUBLIC_BUCKET": PUBLIC,
    "STORAGE_PUBLIC_URL": PUBLIC_URL,
}

#: The first bytes of a real file of each inline type.
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 24
GIF = b"GIF89a" + b"\x00" * 24
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 16
AVIF = b"\x00\x00\x00\x1cftypavif" + b"\x00" * 16
INLINE = {
    "image/png": PNG,
    "image/jpeg": JPEG,
    "image/gif": GIF,
    "image/webp": WEBP,
    "image/avif": AVIF,
}


def _configure(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> None:
    for name, value in {**STORAGE_ENV, **overrides}.items():
        monkeypatch.setenv(name, value)
    reset_config()
    storage._client.cache_clear()


@pytest.fixture(autouse=True)
def _fresh_config() -> Iterator[None]:
    reset_config()
    storage._client.cache_clear()
    yield
    reset_config()
    storage._client.cache_clear()


@pytest.fixture
def s3(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """Both buckets, empty, in a fresh moto; the store's own client."""
    _configure(monkeypatch)
    with mock_aws():
        client = storage._client(ENDPOINT, "auto", KEY_ID, SECRET)
        for bucket in (PRIVATE, PUBLIC):
            client.create_bucket(
                Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "auto"}
            )
        yield client


def _head(client: Any, key: str, bucket: str = PRIVATE) -> dict[str, Any]:
    head: dict[str, Any] = client.head_object(Bucket=bucket, Key=key)
    return head


# --- off until it's set ------------------------------------------------------------


async def test_every_call_says_storage_is_off_when_nothing_is_set() -> None:
    calls = [
        storage.put("kernel/a.txt", b"x", content_type="text/plain"),
        storage.get("kernel/a.txt"),
        storage.download("kernel/a.txt", io.BytesIO()),
        storage.delete("kernel/a.txt"),
        storage.signed_url("kernel/a.txt"),
    ]
    for call in calls:
        with pytest.raises(storage.StorageNotConfigured) as caught:
            await call
        message = str(caught.value)
        for name in (
            "STORAGE_ENDPOINT_URL",
            "STORAGE_ACCESS_KEY_ID",
            "STORAGE_SECRET_ACCESS_KEY",
            "STORAGE_BUCKET",
        ):
            assert name in message
    with pytest.raises(storage.StorageNotConfigured, match="STORAGE_PUBLIC_URL"):
        storage.public_url("kernel/a.png")


async def test_the_public_bucket_is_off_until_it_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    _configure(monkeypatch, STORAGE_PUBLIC_BUCKET="", STORAGE_PUBLIC_URL="")
    with pytest.raises(storage.StorageNotConfigured, match="STORAGE_PUBLIC_BUCKET"):
        await storage.put("kernel/a.png", PNG, content_type="image/png", public=True)
    with pytest.raises(storage.StorageNotConfigured, match="STORAGE_PUBLIC_BUCKET"):
        await storage.get("kernel/a.png", public=True)


# --- put, get, download and delete --------------------------------------------------


async def test_a_private_file_round_trips(s3: Any) -> None:
    stored = await storage.put("discography/masters/t1.wav", b"RIFF-wave", content_type="audio/wav")
    assert stored == storage.StoredFile("discography/masters/t1.wav", 9, "audio/wav", inline=False)
    fetched = await storage.get("discography/masters/t1.wav")
    assert fetched == storage.Fetched(b"RIFF-wave", "audio/wav")


async def test_the_two_buckets_are_apart(s3: Any) -> None:
    await storage.put("roster/photos/a.png", PNG, content_type="image/png", public=True)
    assert await storage.get("roster/photos/a.png", public=True) == storage.Fetched(
        PNG, "image/png"
    )
    assert await storage.get("roster/photos/a.png") is None
    assert s3.list_objects_v2(Bucket=PRIVATE).get("KeyCount") == 0


async def test_a_missing_file_is_none_and_downloads_nothing(s3: Any) -> None:
    assert await storage.get("kernel/missing.txt") is None
    into = io.BytesIO()
    assert await storage.download("kernel/missing.txt", into) is False
    assert into.getvalue() == b""


async def test_a_big_file_streams_both_ways(s3: Any) -> None:
    big = bytes(range(256)) * (9 * 4096)  # 9 MiB: over boto3's 8 MiB multipart threshold
    source = io.BytesIO(b"skip" + big)
    source.seek(4)  # put stores from where the file stands
    stored = await storage.put("discography/masters/big.wav", source, content_type="audio/wav")
    assert stored.size == len(big)
    into = io.BytesIO()
    assert await storage.download("discography/masters/big.wav", into) is True
    assert into.getvalue() == big


async def test_get_refuses_a_file_over_its_limit(s3: Any) -> None:
    await storage.put("kernel/ten.bin", b"0123456789", content_type="application/octet-stream")
    with pytest.raises(storage.FileTooLarge):
        await storage.get("kernel/ten.bin", max_bytes=9)
    assert (await storage.get("kernel/ten.bin", max_bytes=10)) is not None
    with pytest.raises(ValueError, match="max_bytes"):
        await storage.get("kernel/ten.bin", max_bytes=0)


async def test_delete_removes_and_is_safe_to_repeat(s3: Any) -> None:
    await storage.put("kernel/gone.txt", b"x", content_type="text/plain")
    await storage.delete("kernel/gone.txt")
    assert await storage.get("kernel/gone.txt") is None
    await storage.delete("kernel/gone.txt")
    await storage.put("kernel/gone.png", PNG, content_type="image/png", public=True)
    await storage.delete("kernel/gone.png", public=True)
    assert await storage.get("kernel/gone.png", public=True) is None


# --- inline or download (SPEC 15) ----------------------------------------------------


@pytest.mark.parametrize("content_type", sorted(INLINE))
async def test_the_five_raster_types_are_inline_when_their_bytes_match(
    s3: Any, content_type: str
) -> None:
    stored = await storage.put("portfolio/p.img", INLINE[content_type], content_type=content_type)
    assert stored.inline is True
    head = _head(s3, "portfolio/p.img")
    assert head["ContentType"] == content_type
    assert head["ContentDisposition"] == "inline"


@pytest.mark.parametrize("content_type", sorted(INLINE))
async def test_an_inline_type_with_other_bytes_is_refused(s3: Any, content_type: str) -> None:
    with pytest.raises(ValueError, match="bytes"):
        await storage.put("portfolio/p.img", b"<html><script>", content_type=content_type)
    assert s3.list_objects_v2(Bucket=PRIVATE).get("KeyCount") == 0


@pytest.mark.parametrize(
    "content_type", ["image/svg+xml", "text/html", "application/pdf", "audio/mpeg", "text/plain"]
)
async def test_everything_else_is_a_download(s3: Any, content_type: str) -> None:
    stored = await storage.put("kernel/f.bin", b"<svg onload=alert(1)>", content_type=content_type)
    assert stored.inline is False
    assert _head(s3, "kernel/f.bin")["ContentDisposition"] == "attachment"


async def test_a_download_carries_its_file_name_safely(s3: Any) -> None:
    await storage.put(
        "licensing/stems/s.zip",
        b"PK",
        content_type="application/zip",
        # Quotes, CR LF, slashes, NUL and a right-to-left override (which can
        # disguise an extension) all become spaces.
        filename='Beat "One"\r\n\\/' + chr(0x202E) + chr(0) + "é.zip",
    )
    disposition = _head(s3, "licensing/stems/s.zip")["ContentDisposition"]
    assert (
        disposition
        == "attachment; filename=\"Beat One e.zip\"; filename*=UTF-8''Beat%20One%20%C3%A9.zip"
    )


async def test_an_unusable_file_name_falls_back(s3: Any) -> None:
    await storage.put("kernel/n.txt", b"x", content_type="text/plain", filename='\r\n"\\/')
    assert _head(s3, "kernel/n.txt")["ContentDisposition"] == "attachment"
    await storage.put("kernel/m.txt", b"x", content_type="text/plain", filename="日本")
    assert _head(s3, "kernel/m.txt")["ContentDisposition"] == (
        "attachment; filename=\"download\"; filename*=UTF-8''%E6%97%A5%E6%9C%AC"
    )


@pytest.mark.parametrize(
    ("filename", "fallback"),
    [
        # Fullwidth quotes and a fullwidth backslash become ASCII ones when the
        # ASCII fallback is normalized: they must not end or escape its quotes.
        (
            "Beat" + chr(0xFF02) + "; filename=" + chr(0xFF02) + "other.exe",
            "Beat ; filename= other.exe",
        ),
        ("Beat" + chr(0xFF3C), "Beat"),
        ("a" + chr(0xFF0F) + "b.zip", "a b.zip"),
    ],
)
async def test_a_fullwidth_quote_cannot_add_a_file_name(
    s3: Any, filename: str, fallback: str
) -> None:
    await storage.put("kernel/w.zip", b"PK", content_type="application/zip", filename=filename)
    disposition = _head(s3, "kernel/w.zip")["ContentDisposition"]
    assert disposition.startswith(f"attachment; filename=\"{fallback}\"; filename*=UTF-8''")
    # Two quotes only: the ASCII name's own, so nothing inside ends it early.
    assert disposition.count('"') == 2
    assert "\\" not in disposition
    url = await storage.signed_url("kernel/w.zip", filename=filename)
    assert parse_qs(urlsplit(url).query)["response-content-disposition"] == [disposition]


# --- refused before any call ---------------------------------------------------------

BAD_KEYS = [
    "",
    "/a",
    "a/",
    "a//b",
    "../a",
    "a/../b",
    "./a",
    ".hidden",
    "a b",
    "a\nb",
    "a\\b",
    "ä/b",
    "a/" + "b" * 129,
    "/".join(["abcdefg"] * 64) + "xy",  # 513: 512 is the most
]


@pytest.mark.parametrize("key", BAD_KEYS)
async def test_a_bad_key_is_refused_before_anything_else(key: str) -> None:
    # Storage is off here: the key is checked first, so the caller's bug shows.
    with pytest.raises(ValueError, match="key"):
        await storage.put(key, b"x", content_type="text/plain")
    with pytest.raises(ValueError, match="key"):
        await storage.get(key)
    with pytest.raises(ValueError, match="key"):
        await storage.download(key, io.BytesIO())
    with pytest.raises(ValueError, match="key"):
        await storage.delete(key)
    with pytest.raises(ValueError, match="key"):
        await storage.signed_url(key)
    with pytest.raises(ValueError, match="key"):
        storage.public_url(key)


def test_the_longest_key_passes() -> None:
    longest = "/".join(["abcdefg"] * 64)
    assert len(longest) == 511
    storage.check_key(longest + "x")


@pytest.mark.parametrize(
    "content_type",
    [
        "",
        "png",
        "image/",
        "/png",
        "IMAGE/PNG",
        "image/png; charset=x",
        "text/html\r\nX-A: b",
        "a/b/c",
        "image/ png",
    ],
)
async def test_a_bad_content_type_is_refused(content_type: str) -> None:
    with pytest.raises(ValueError, match="content type"):
        await storage.put("kernel/a.bin", b"x", content_type=content_type)


async def test_a_file_over_the_limit_is_refused(s3: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    _configure(monkeypatch, STORAGE_MAX_BYTES="10")
    with pytest.raises(storage.FileTooLarge, match="10"):
        await storage.put("kernel/a.bin", b"01234567890", content_type="application/octet-stream")
    with pytest.raises(storage.FileTooLarge):
        await storage.put(
            "kernel/a.bin", io.BytesIO(b"01234567890"), content_type="application/octet-stream"
        )
    await storage.put("kernel/a.bin", b"0123456789", content_type="application/octet-stream")


async def test_a_file_that_cannot_seek_is_refused() -> None:
    class Pipe(io.RawIOBase):
        def readable(self) -> bool:
            return True

    with pytest.raises(ValueError, match="that can seek, so its size is known"):
        await storage.put("kernel/a.bin", Pipe(), content_type="application/octet-stream")  # type: ignore[arg-type]


# --- links -------------------------------------------------------------------------


async def test_a_signed_link_is_short_lived_and_always_a_download(s3: Any) -> None:
    url = await storage.signed_url("licensing/stems/s.zip")
    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}" == ENDPOINT
    assert parts.path == f"/{PRIVATE}/licensing/stems/s.zip"
    query = parse_qs(parts.query)
    assert query["X-Amz-Expires"] == ["300"]
    assert query["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]
    assert query["response-content-disposition"] == ["attachment"]
    assert "X-Amz-Signature" in query
    assert SECRET not in url

    named = await storage.signed_url("licensing/stems/s.zip", expires_in=21600, filename="Beat.zip")
    named_query = parse_qs(urlsplit(named).query)
    assert named_query["X-Amz-Expires"] == ["21600"]
    assert named_query["response-content-disposition"] == [
        "attachment; filename=\"Beat.zip\"; filename*=UTF-8''Beat.zip"
    ]


@pytest.mark.parametrize("seconds", [0, -1, 21601])
async def test_a_signed_link_lives_one_second_to_six_hours(s3: Any, seconds: int) -> None:
    with pytest.raises(ValueError, match="expires_in"):
        await storage.signed_url("kernel/a.txt", expires_in=seconds)
    await storage.signed_url("kernel/a.txt", expires_in=1)


async def test_a_pasted_bucket_url_still_reaches_the_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch, STORAGE_ENDPOINT_URL=f"{ENDPOINT}/{PRIVATE}/")
    with mock_aws():
        url = await storage.signed_url("kernel/a.txt")
    assert url.startswith(f"{ENDPOINT}/{PRIVATE}/kernel/a.txt?")


def test_a_public_link_is_the_public_address(monkeypatch: pytest.MonkeyPatch) -> None:
    _configure(monkeypatch, STORAGE_PUBLIC_URL=PUBLIC_URL + "/")
    assert (
        storage.public_url("discography/stream/t1.mp3") == f"{PUBLIC_URL}/discography/stream/t1.mp3"
    )


def test_an_unguessable_key_is_long_random_and_valid() -> None:
    keys = {storage.unguessable_key("print-on-demand/print-files", ".png") for _ in range(1000)}
    assert len(keys) == 1000
    for key in keys:
        assert re.fullmatch(r"print-on-demand/print-files/[A-Za-z0-9_-]{32}\.png", key)
        storage.check_key(key)
    assert re.fullmatch(r"kernel/[A-Za-z0-9_-]{32}", storage.unguessable_key("kernel"))


@pytest.mark.parametrize("suffix", ["png", ".p/ng", ".abcdefghijk", ". ", ".png\n"])
def test_an_unguessable_key_takes_only_a_plain_suffix(suffix: str) -> None:
    with pytest.raises(ValueError, match="suffix"):
        storage.unguessable_key("kernel", suffix)
    with pytest.raises(ValueError, match="key"):
        storage.unguessable_key("../kernel")


# --- the client, threads and failures ------------------------------------------------


def test_the_client_is_set_up_for_r2() -> None:
    client = storage._client(ENDPOINT, "auto", KEY_ID, SECRET)
    config = client.meta.config
    assert config.signature_version == "s3v4"
    assert config.s3 == {"addressing_style": "path"}
    assert config.region_name == "auto"
    assert config.connect_timeout == 5
    assert config.read_timeout == 60
    assert config.retries == {"total_max_attempts": 3, "mode": "standard"}
    assert config.request_checksum_calculation == "when_required"
    assert config.response_checksum_validation == "when_required"
    assert client.meta.endpoint_url == ENDPOINT


async def test_the_store_is_called_off_the_event_loop(s3: Any) -> None:
    loop_thread = threading.get_ident()
    seen: list[int] = []

    def record(**_: Any) -> None:
        seen.append(threading.get_ident())

    s3.meta.events.register("before-call.s3", record)
    try:
        await storage.put("kernel/t.txt", b"x", content_type="text/plain")
        await storage.get("kernel/t.txt")
        await storage.download("kernel/t.txt", io.BytesIO())
        await storage.delete("kernel/t.txt")
    finally:
        s3.meta.events.unregister("before-call.s3", record)
    assert seen
    assert loop_thread not in seen


async def test_a_store_failure_says_what_failed_and_nothing_secret(s3: Any) -> None:
    s3.delete_bucket(Bucket=PRIVATE)
    for call in (
        storage.put("kernel/a.txt", b"x", content_type="text/plain"),
        storage.get("kernel/a.txt"),
        storage.download("kernel/a.txt", io.BytesIO()),
    ):
        with pytest.raises(storage.StorageError, match="NoSuchBucket") as caught:
            await call
        assert SECRET not in str(caught.value)
        assert KEY_ID not in str(caught.value)


async def test_an_unreachable_store_is_a_storage_error(monkeypatch: pytest.MonkeyPatch) -> None:
    # Port 9 on loopback: nothing listens, so the connection is refused at once.
    _configure(monkeypatch, STORAGE_ENDPOINT_URL="https://127.0.0.1:9")
    with pytest.raises(storage.StorageError, match="reach"):
        await asyncio.wait_for(storage.get("kernel/a.txt"), timeout=30)


def test_the_kernel_exports_storage() -> None:
    import kernel

    assert kernel.storage is storage
    assert "storage" in kernel.__all__


# --- uploads straight to the bucket (decision 0080) ------------------------------------------

#: The first bytes of an MP4: a box's size, then `ftyp`.
MP4 = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 40


async def test_a_signed_upload_fixes_its_type_size_and_download(s3: Any) -> None:
    put = await storage.signed_put(
        "media/videos/v.mp4",
        content_type="video/mp4",
        size=1234,
        public=True,
        filename="Clip.mp4",
        expires_in=900,
    )
    parts = urlsplit(put.url)
    assert f"{parts.scheme}://{parts.netloc}" == ENDPOINT
    assert parts.path == f"/{PUBLIC}/media/videos/v.mp4"
    query = parse_qs(parts.query)
    assert query["X-Amz-Expires"] == ["900"]
    # The browser must send this type, this length and the download header, or the store refuses it.
    assert query["X-Amz-SignedHeaders"] == ["content-disposition;content-length;content-type;host"]
    assert SECRET not in put.url
    assert put.headers == {
        "Content-Type": "video/mp4",
        "Content-Disposition": "attachment; filename=\"Clip.mp4\"; filename*=UTF-8''Clip.mp4",
    }


async def test_head_reads_back_the_downloads_name(s3: Any) -> None:
    vtt = b"WEBVTT" + bytes([10])
    named_as = "Live set (encore) " + chr(0xE9) + ".vtt"
    await storage.put("media/a.vtt", vtt, content_type="text/vtt", public=True, filename=named_as)
    await storage.put("media/b.vtt", vtt, content_type="text/vtt", public=True)

    named = await storage.head("media/a.vtt", public=True)
    unnamed = await storage.head("media/b.vtt", public=True)

    assert named is not None
    assert named.filename == named_as
    assert unnamed is not None
    assert unnamed.filename is None


async def test_a_signed_upload_lands_as_a_download_even_for_an_image(s3: Any) -> None:
    for key, content_type, data in (
        ("media/videos/v.mp4", "video/mp4", MP4),
        ("media/videos/p.png", "image/png", PNG),
    ):
        put = await storage.signed_put(key, content_type=content_type, size=len(data), public=True)
        answer = await asyncio.to_thread(
            requests.put, put.url, data=data, headers=put.headers, timeout=10
        )
        assert answer.status_code == 200
        # Its bytes were never checked, so not even an image type is stored inline.
        assert await storage.head(key, public=True) == storage.StoredFile(
            key, len(data), content_type, False
        )
        assert s3.head_object(Bucket=PUBLIC, Key=key)["ContentDisposition"] == "attachment"
    assert await storage.head("media/videos/v.mp4") is None  # the private bucket is apart


@pytest.mark.parametrize("seconds", [0, -1, 3601])
async def test_a_signed_upload_starts_within_one_second_to_an_hour(s3: Any, seconds: int) -> None:
    with pytest.raises(ValueError, match="expires_in"):
        await storage.signed_put(
            "kernel/a.bin", content_type="video/mp4", size=1, expires_in=seconds
        )
    await storage.signed_put("kernel/a.bin", content_type="video/mp4", size=1, expires_in=3600)


async def test_a_signed_upload_refuses_a_bad_key_type_or_size(s3: Any) -> None:
    with pytest.raises(ValueError, match="storage key"):
        await storage.signed_put("../a.mp4", content_type="video/mp4", size=1)
    with pytest.raises(ValueError, match="content type"):
        await storage.signed_put("kernel/a.mp4", content_type="video/mp4; codecs=avc1", size=1)
    with pytest.raises(ValueError, match="size"):
        await storage.signed_put("kernel/a.mp4", content_type="video/mp4", size=0)


async def test_a_signed_upload_over_the_limit_is_refused(
    s3: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("STORAGE_MAX_BYTES", "100")
    reset_config()
    await storage.signed_put("kernel/a.mp4", content_type="video/mp4", size=100)
    with pytest.raises(storage.FileTooLarge, match="STORAGE_MAX_BYTES"):
        await storage.signed_put("kernel/a.mp4", content_type="video/mp4", size=101)


async def test_head_and_peek_read_what_landed_and_none_for_nothing(s3: Any) -> None:
    await storage.put("kernel/a.mp4", MP4, content_type="video/mp4", public=True)
    assert await storage.peek("kernel/a.mp4", 8, public=True) == MP4[:8]
    assert await storage.peek("kernel/a.mp4", 10_000, public=True) == MP4
    assert await storage.peek("kernel/none.mp4", 8, public=True) is None
    assert await storage.head("kernel/none.mp4", public=True) is None
    with pytest.raises(ValueError, match="peek"):
        await storage.peek("kernel/a.mp4", 0, public=True)


async def test_a_copy_keeps_its_bytes_type_and_download(s3: Any) -> None:
    await storage.put("kernel/a.mp4", MP4, content_type="video/mp4", public=True, filename="A.mp4")
    await storage.copy("kernel/a.mp4", "kernel/b.mp4", public=True)
    copied = s3.head_object(Bucket=PUBLIC, Key="kernel/b.mp4")
    assert (copied["ContentType"], copied["ContentDisposition"]) == (
        "video/mp4",
        s3.head_object(Bucket=PUBLIC, Key="kernel/a.mp4")["ContentDisposition"],
    )
    fetched = await storage.get("kernel/b.mp4", public=True)
    assert fetched is not None
    assert fetched.data == MP4
    with pytest.raises(ValueError, match="storage key"):
        await storage.copy("kernel/a.mp4", "../b.mp4", public=True)
    with pytest.raises(storage.StorageError, match="copy"):
        await storage.copy("kernel/none.mp4", "kernel/c.mp4", public=True)


async def test_peek_reads_an_empty_file_as_no_bytes(s3: Any) -> None:
    # A store answers a range on an empty file 416 InvalidRange (CodeRabbit on #178).
    await storage.put("kernel/empty.txt", b"", content_type="text/plain", public=True)
    assert await storage.peek("kernel/empty.txt", 8, public=True) == b""


# --- a bucket as a whole (decision 0126) ----------------------------------------------


async def _fill(s3: Any, keys: list[str], bucket: str = PRIVATE) -> None:
    for key in keys:
        s3.put_object(Bucket=bucket, Key=key, Body=key.encode())


async def test_a_bucket_is_listed_a_page_at_a_time_in_order(s3: Any) -> None:
    keys = [f"kernel/{n:03}.txt" for n in range(7)]
    await _fill(s3, keys)
    first = await storage.list_files(limit=3)
    assert [file.key for file in first] == keys[:3]
    rest = await storage.list_files(after=first[-1].key, limit=5)
    # Fewer than asked for: that's the end.
    assert [file.key for file in rest] == keys[3:]
    assert await storage.list_files(after=keys[-1]) == []


async def test_a_listed_file_says_its_size_its_time_and_a_tag_that_changes(s3: Any) -> None:
    await storage.put("kernel/a.txt", b"one", content_type="text/plain")
    [before] = await storage.list_files()
    assert (before.key, before.size) == ("kernel/a.txt", 3)
    assert before.changed_at.tzinfo is not None
    await storage.put("kernel/a.txt", b"two", content_type="text/plain")
    [after] = await storage.list_files()
    assert after.etag != before.etag


async def test_a_list_goes_past_the_stores_own_page(s3: Any) -> None:
    # A store answers 1,000 keys at most at once.
    keys = [f"kernel/{n:04}.txt" for n in range(1003)]
    await _fill(s3, keys)
    assert [file.key for file in await storage.list_files(limit=2000)] == keys
    assert len(await storage.list_files(limit=1001)) == 1001


async def test_the_two_buckets_are_listed_apart(s3: Any) -> None:
    await _fill(s3, ["kernel/private.txt"])
    await _fill(s3, ["kernel/public.txt"], PUBLIC)
    assert [file.key for file in await storage.list_files()] == ["kernel/private.txt"]
    assert [file.key for file in await storage.list_files(public=True)] == ["kernel/public.txt"]


async def test_a_file_put_in_by_hand_is_listed_read_and_put_back(s3: Any) -> None:
    key = "By hand/Été & co (1).txt"
    s3.put_object(Bucket=PUBLIC, Key=key, Body=b"by hand", ContentType="text/plain")
    [listed] = await storage.list_files(public=True)
    assert listed.key == key
    assert await storage.read_range(key, 0, 100, public=True) == b"by hand"
    file = await storage.head(key, public=True)
    assert file is not None
    s3.delete_object(Bucket=PUBLIC, Key=key)
    await storage.put_back(file, io.BytesIO(b"by hand"), public=True)
    assert await storage.head(key, public=True) == file
    # The rest of storage still takes its own keys only.
    with pytest.raises(ValueError, match="storage key"):
        await storage.get(key, public=True)


async def test_a_range_is_its_bytes_fewer_at_the_end_and_none_past_it(s3: Any) -> None:
    await storage.put("kernel/a.bin", bytes(range(10)), content_type="application/octet-stream")
    assert await storage.read_range("kernel/a.bin", 0, 4) == bytes([0, 1, 2, 3])
    assert await storage.read_range("kernel/a.bin", 8, 4) == bytes([8, 9])
    assert await storage.read_range("kernel/a.bin", 10, 4) == b""
    await storage.put("kernel/empty.bin", b"", content_type="application/octet-stream")
    assert await storage.read_range("kernel/empty.bin", 0, 4) == b""
    assert await storage.read_range("kernel/none.bin", 0, 4) is None


async def test_a_file_replaced_halfway_is_never_read_as_half_of_each(s3: Any) -> None:
    await storage.put("kernel/a.txt", b"first one", content_type="text/plain")
    [listed] = await storage.list_files()
    assert await storage.read_range("kernel/a.txt", 0, 5, etag=listed.etag) == b"first"
    await storage.put("kernel/a.txt", b"other one", content_type="text/plain")
    assert await storage.read_range("kernel/a.txt", 5, 4, etag=listed.etag) is None
    assert await storage.read_range("kernel/a.txt", 5, 4) == b" one"


async def test_a_file_goes_back_as_it_was(s3: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    await storage.put("kernel/a.png", PNG, content_type="image/png")
    sent = await storage.signed_put(
        "kernel/b.png", content_type="image/png", size=len(PNG), filename="B side.png"
    )
    await asyncio.to_thread(requests.put, sent.url, data=PNG, headers=sent.headers, timeout=10)
    # A file bigger than the site takes today: it already held it.
    _configure(monkeypatch, STORAGE_MAX_BYTES="8")
    for key, inline in (("kernel/a.png", True), ("kernel/b.png", False)):
        file = await storage.head(key)
        assert file is not None
        assert file.inline is inline
        await storage.delete(key)
        await storage.put_back(file, io.BytesIO(PNG))
        assert await storage.head(key) == file


async def test_a_page_never_goes_back_inline_as_an_image(s3: Any) -> None:
    page = b"<script>alert(1)</script>"
    file = storage.StoredFile("kernel/a.png", len(page), "image/png", inline=True)
    await storage.put_back(file, io.BytesIO(page))
    assert _head(s3, "kernel/a.png")["ContentDisposition"] == "attachment"


async def test_a_list_or_range_that_cannot_be_is_refused(s3: Any) -> None:
    for limit in (0, 10_001):
        with pytest.raises(ValueError, match="limit"):
            await storage.list_files(limit=limit)
    for key in ("", "k" * 1025):
        with pytest.raises(ValueError, match="1024 bytes"):
            await storage.list_files(after=key)
        with pytest.raises(ValueError, match="1024 bytes"):
            await storage.read_range(key, 0, 1)
    for start, length in ((-1, 1), (0, 0)):
        with pytest.raises(ValueError, match="read_range"):
            await storage.read_range("kernel/a.txt", start, length)


# --- a file sent in parts (decision 0115) ---------------------------------------------

#: The least any part but the last may be, at R2 and in moto.
FIVE = 5 * 1024 * 1024


async def test_a_file_sent_in_parts_is_joined_with_its_type_and_download(s3: Any) -> None:
    data = MP4 + b"\x01" * (FIVE + 100 - len(MP4))
    parts_id = await storage.begin_parts(
        "kernel/big.mp4", content_type="video/mp4", public=True, filename="Big.mp4"
    )
    assert await storage.list_parts("kernel/big.mp4", parts_id, public=True) == []
    for number, piece in ((2, data[FIVE:]), (1, data[:FIVE])):
        url = await storage.signed_part(
            "kernel/big.mp4", parts_id, number, size=len(piece), public=True, expires_in=60
        )
        query = parse_qs(urlsplit(url).query)
        assert query["partNumber"] == [str(number)]
        assert query["X-Amz-Expires"] == ["60"]
        assert "content-length" in query["X-Amz-SignedHeaders"][0]
        sent = await asyncio.to_thread(requests.put, url, data=piece, timeout=10)
        assert sent.status_code == 200
    # Nothing is at the key until the parts are joined.
    assert await storage.head("kernel/big.mp4", public=True) is None
    parts = await storage.list_parts("kernel/big.mp4", parts_id, public=True)
    assert parts is not None
    assert [(part.number, part.size) for part in parts] == [(1, FIVE), (2, 100)]
    await storage.join_parts("kernel/big.mp4", parts_id, parts, public=True)
    kept = await storage.get("kernel/big.mp4", public=True)
    assert kept == storage.Fetched(data, "video/mp4")
    found = await storage.head("kernel/big.mp4", public=True)
    assert found is not None
    assert (found.inline, found.filename) == (False, "Big.mp4")
    # Joined, the store keeps no parts under that id. A late one is refused: moto fails on
    # it, so test_storage_live.py holds that.
    assert await storage.list_parts("kernel/big.mp4", parts_id, public=True) is None


async def test_every_part_is_listed_past_the_stores_page(s3: Any) -> None:
    parts_id = await storage.begin_parts("kernel/many.bin", content_type="video/mp4")
    for number in range(1, 6):
        s3.upload_part(
            Bucket=PRIVATE, Key="kernel/many.bin", UploadId=parts_id, PartNumber=number, Body=b"x"
        )
    parts = await storage.list_parts("kernel/many.bin", parts_id, page=2)
    assert parts is not None
    assert [part.number for part in parts] == [1, 2, 3, 4, 5]


async def test_dropped_parts_are_gone_and_dropping_twice_is_safe(s3: Any) -> None:
    parts_id = await storage.begin_parts("kernel/drop.bin", content_type="video/mp4")
    s3.upload_part(
        Bucket=PRIVATE, Key="kernel/drop.bin", UploadId=parts_id, PartNumber=1, Body=b"x"
    )
    await storage.drop_parts("kernel/drop.bin", parts_id)
    assert await storage.list_parts("kernel/drop.bin", parts_id) is None
    await storage.drop_parts("kernel/drop.bin", parts_id)


async def test_a_part_that_cannot_be_is_refused(s3: Any) -> None:
    with pytest.raises(ValueError, match="part's number"):
        await storage.signed_part("kernel/a.bin", "id", 0, size=1)
    with pytest.raises(ValueError, match="part's number"):
        await storage.signed_part("kernel/a.bin", "id", 10_001, size=1)
    with pytest.raises(ValueError, match="size"):
        await storage.signed_part("kernel/a.bin", "id", 1, size=0)
    with pytest.raises(ValueError, match="expires_in"):
        await storage.signed_part("kernel/a.bin", "id", 1, size=1, expires_in=3601)
    with pytest.raises(ValueError, match="content type"):
        await storage.begin_parts("kernel/a.bin", content_type="video")
