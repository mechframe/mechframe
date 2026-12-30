"""The second store: its variables, its names, and a piece at a time."""

from __future__ import annotations

import hashlib
import os
import secrets
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from backups import seal, store
from botocore.exceptions import ClientError

from kernel.config import get_config

from ..conftest import PRIVATE, SECOND, SITE_S3, STORAGE, names, second_store


def test_a_site_that_hasn_t_begun_is_told_every_variable() -> None:
    with pytest.raises(store.NotSetUp) as off:
        store.place({})
    assert off.value.missing == (
        "BACKUPS_ENDPOINT_URL",
        "BACKUPS_BUCKET",
        "BACKUPS_ACCESS_KEY_ID",
        "BACKUPS_SECRET_ACCESS_KEY",
        "BACKUPS_KEY",
    )
    assert off.value.problems == ()


def test_one_variable_missing_is_named_and_no_value_is_repeated() -> None:
    given = second_store()
    del given[store.KEY_ID]
    given[store.SEAL_KEY] = "not-a-key-but-private"
    given[store.ENDPOINT] = "http://second.mechframe.test"
    with pytest.raises(store.NotSetUp) as off:
        store.place(given)
    assert off.value.missing == ("BACKUPS_ACCESS_KEY_ID",)
    said = " ".join(off.value.problems)
    assert "BACKUPS_ENDPOINT_URL isn't an https:// address" in said
    assert "BACKUPS_KEY isn't a key" in said
    assert not any(value in said for value in given.values() if value)


def test_the_place_never_shows_its_secrets() -> None:
    given = second_store()
    shown = repr(store.place(given))
    assert "backups-second" in shown
    assert not any(given[name] in shown for name in (store.KEY_ID, store.SECRET, store.SEAL_KEY))


def test_a_store_that_is_the_site_s_own_bucket_is_refused(
    buckets: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(store.ENDPOINT, f"{SITE_S3}/{PRIVATE}")
    monkeypatch.setenv(store.BUCKET, PRIVATE)
    with pytest.raises(store.NotSetUp) as off:
        store.place()
    assert "one of the site's own buckets" in off.value.problems[0]
    # Another bucket at the same address is allowed, and said to be a risk.
    monkeypatch.setenv(store.BUCKET, SECOND)
    assert store.same_address(store.place(), get_config())


def test_the_site_won_t_start_on_a_store_that_is_its_own_bucket() -> None:
    code = "import harness, backups"
    wrong = {
        **os.environ,
        **STORAGE,
        **second_store(),
        store.ENDPOINT: SITE_S3,
        store.BUCKET: PRIVATE,
    }
    right = {**wrong, store.BUCKET: SECOND}
    stopped = subprocess.run(  # noqa: S603 (this Python, on a line written here)
        [sys.executable, "-c", code], env=wrong, capture_output=True, text=True, check=False
    )
    assert stopped.returncode != 0
    assert "Refusing to start: BACKUPS_BUCKET is one of the site's own buckets" in stopped.stderr
    assert "do-not-print" not in stopped.stderr
    subprocess.run([sys.executable, "-c", code], env=right, check=True)  # noqa: S603


def test_a_time_reads_back_from_a_name_and_sorts_as_text() -> None:
    first = datetime(2029, 12, 29, 8, 15, 0, 5, tzinfo=UTC)
    later = first + timedelta(microseconds=1)
    assert store.unstamp(store.stamp(first)) == first
    assert store.stamp(first) < store.stamp(later)
    with pytest.raises(ValueError, match="does not match"):
        store.unstamp("yesterday")


@pytest.mark.parametrize("size", [0, 10, store.PIECE - 100, store.PIECE, 2 * store.PIECE + 77])
async def test_what_is_sent_reads_back_the_same(second: store.Store, size: int) -> None:
    data = secrets.token_bytes(size)
    async with second.upload("copies/x/database") as sending:
        for at in range(0, size, 3_000_001):
            await sending.write(data[at : at + 3_000_001])
    held = b"".join([piece async for piece in second.read("copies/x/database")])
    assert len(held) == sending.size
    assert hashlib.sha256(held).hexdigest() == sending.sha256
    opened = b"".join([piece async for piece in store.opened(second, "copies/x/database")])
    assert opened == data


async def test_a_sending_that_fails_leaves_nothing(second: store.Store, buckets: Any) -> None:
    async def fail(size: int) -> None:
        async with second.upload("copies/x/database") as sending:
            await sending.write(secrets.token_bytes(size))
            raise ConnectionError

    for size in (100, 3 * store.PIECE):
        with pytest.raises(ConnectionError):
            await fail(size)
    assert names(buckets) == []
    assert buckets.list_multipart_uploads(Bucket=SECOND).get("Uploads", []) == []


async def test_everything_is_under_the_key_s_own_folder(second: store.Store, buckets: Any) -> None:
    other = store.Store(store.place(second_store()))
    await second.put("copies/a", b"mine")
    await other.put("copies/b", b"theirs")
    assert [each.name async for each in second.names("copies/")] == ["copies/a"]
    assert await second.get("copies/b") is None
    assert names(buckets) == sorted(
        [f"{seal.fingerprint(second.key)}/copies/a", f"{seal.fingerprint(other.key)}/copies/b"]
    )


async def test_the_list_goes_past_a_page(second: store.Store, buckets: Any) -> None:
    home = seal.fingerprint(second.key)
    for number in range(1003):
        buckets.put_object(Bucket=SECOND, Key=f"{home}/files/{number:04}", Body=b"")
    found = [each.name async for each in second.names("files/")]
    assert found == [f"files/{number:04}" for number in range(1003)]
    rest = [each.name async for each in second.names("files/", after="files/1000")]
    assert rest == ["files/1001", "files/1002"]


async def test_a_locked_file_s_delete_is_an_answer_and_not_a_failure(
    second: store.Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    await second.put("copies/a", b"x")

    def refuse(code: str) -> Any:
        def delete(**asked: Any) -> None:
            raise ClientError({"Error": {"Code": code, "Message": "secret words"}}, "DeleteObject")

        return delete

    monkeypatch.setattr(second._client, "delete_object", refuse("AccessDenied"))
    assert await second.delete("copies/a") is False
    monkeypatch.setattr(second._client, "delete_object", refuse("SlowDown"))
    with pytest.raises(store.StoreFailed, match=r"\(SlowDown\)") as failed:
        await second.delete("copies/a")
    assert "secret words" not in str(failed.value)


async def test_a_store_that_refuses_says_so_with_its_code_alone(
    second: store.Store, buckets: Any
) -> None:
    buckets.delete_bucket(Bucket=SECOND)
    with pytest.raises(store.StoreFailed, match=r"refused to take a copy \(NoSuchBucket\)") as said:
        await second.put("copies/a", b"x")
    assert not any(value in str(said.value) for value in second_store().values() if value)


async def test_pieces_left_behind_are_dropped_once_old(
    second: store.Store, buckets: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = seal.fingerprint(second.key)
    buckets.create_multipart_upload(Bucket=SECOND, Key=f"{home}/copies/x/database")
    buckets.create_multipart_upload(Bucket=SECOND, Key="someone/else")
    # moto says every one was begun in 2010.
    with monkeypatch.context() as patched:
        patched.setattr(store, "LEFT_BEHIND", timedelta(days=365 * 60))
        await second.drop_left_behind()
    assert len(buckets.list_multipart_uploads(Bucket=SECOND)["Uploads"]) == 2
    await second.drop_left_behind()
    left = buckets.list_multipart_uploads(Bucket=SECOND)["Uploads"]
    assert [each["Key"] for each in left] == ["someone/else"]


def test_the_pieces_grow_for_something_too_big_for_the_usual_ones(second: store.Store) -> None:
    assert second.upload("a")._piece == store.PIECE
    huge = 1024**4
    grown = second.upload("a", expected=huge)._piece
    assert grown % store.PIECE == 0
    assert huge / grown < 10_000
