"""The site's files, out and back (contract §7): one that changes is copied
again, one deleted stays 30 days and then goes, a locked store fails nothing,
and what comes back is what the site had that day."""

from __future__ import annotations

import resource
import secrets
import sys
import time
from datetime import timedelta
from typing import Any

import pytest
from backups import files, store
from backups.models import CopiedFile
from sqlalchemy import select, update

from kernel import Database, clock, storage
from kernel.config import reset_config
from kernel.storage import ListedFile, StoredFile

from ..conftest import PRIVATE, PUBLIC, SECOND, names


async def _put(key: str, data: bytes = b"words", *, public: bool = False) -> None:
    await storage.put(key, data, content_type="text/plain", public=public, filename="Näme.txt")


async def _run(database: Database, second: store.Store, *, seconds: float = 60) -> files.Pass:
    await files.forget_lost(database.sessions, second)
    return await files.copy_new(database.sessions, second, until=time.monotonic() + seconds)


async def _rows(database: Database) -> dict[str, CopiedFile]:
    async with database.sessions() as db:
        return {row.key: row for row in await db.scalars(select(CopiedFile))}


async def _back(second: store.Store, made_at: Any = None) -> files.PutBack:
    return await files.put_back(second, made_at=made_at or clock.now())


def _wipe(client: Any, *buckets: str) -> None:
    for bucket in buckets or (PRIVATE, PUBLIC):
        for key in names(client, bucket):
            client.delete_object(Bucket=bucket, Key=key)


async def test_every_file_is_copied_once_and_comes_back_as_it_was(
    database: Database, second: store.Store, buckets: Any
) -> None:
    big = secrets.token_bytes(store.PIECE + 123)
    await storage.put("media/one.wav", big, content_type="audio/wav", filename='Ünder "Cover".wav')
    await storage.put(
        "media/pic.png", b"\x89PNG\r\n\x1a\nrest", content_type="image/png", public=True
    )
    await _put("media/empty")
    buckets.put_object(Bucket=PRIVATE, Key="By hand/über, ünïcode, name.txt", Body=b"mine")
    await _put("blog/uploads/0b0e7d1c-3b58-4a5a-9a51-2f1f5f3c1a11")  # nobody finished it
    await _put("kernel/exports/0b0e7d1c-3b58-4a5a-9a51-2f1f5f3c1a11.zip")

    went = await _run(database, second)
    assert (went.copied, went.failed, went.finished) == (4, 0, True)
    assert (await _run(database, second)).copied == 0  # nothing's new
    held = names(buckets)
    assert len(held) == 4
    assert not any(word in key for key in held for word in ("one", "pic", "hand", "media"))
    for key in held:
        body = buckets.get_object(Bucket=SECOND, Key=key)["Body"].read()
        assert b"media/" not in body
        assert b"Cover" not in body

    before = {
        (bucket, key): buckets.get_object(Bucket=bucket, Key=key)
        for bucket in (PRIVATE, PUBLIC)
        for key in names(buckets, bucket)
        if "uploads" not in key and "exports" not in key
    }
    was = {where: each["Body"].read() for where, each in before.items()}
    _wipe(buckets)
    done = await _back(second)
    assert (done.put, done.there, done.not_then, done.failed) == (4, 0, 0, 0)
    for (bucket, key), answer in before.items():
        now = buckets.get_object(Bucket=bucket, Key=key)
        assert now["Body"].read() == was[bucket, key]
        assert now["ContentType"] == answer["ContentType"]
        # One put there by hand had no header; it comes back as a download, never inline.
        assert now["ContentDisposition"] == answer.get("ContentDisposition", "attachment")
    assert len(names(buckets, PRIVATE)) == 3
    again = await _back(second)
    assert (again.put, again.there) == (0, 4)


async def test_a_file_that_s_there_is_never_written_over(
    database: Database, second: store.Store, buckets: Any
) -> None:
    await _put("media/one", b"first")
    await _run(database, second)
    await _put("media/one", b"the site's, since")
    assert (await _back(second)).there == 1
    assert buckets.get_object(Bucket=PRIVATE, Key="media/one")["Body"].read() == (
        b"the site's, since"
    )


async def test_a_changed_file_is_copied_again_and_the_older_one_stays_30_days(
    database: Database, second: store.Store, buckets: Any
) -> None:
    await _put("media/one", b"first")
    await _run(database, second)
    first = clock.now()
    await _put("media/one", b"second")
    went = await _run(database, second)
    assert went.copied == 1
    held = [each.name async for each in second.names(files.FILES)]
    assert len(held) == 2
    assert [name.endswith(files.REPLACED) for name in held].count(True) == 1

    assert await files.tidy(second, days=30) == 0
    clock.advance(31 * 86400)
    assert await files.tidy(second, days=30) == 1
    left = [each.name async for each in second.names(files.FILES)]
    assert left == [(await _rows(database))["media/one"].stored_as]
    _wipe(buckets)
    # The version of that day is gone, so the one that replaced it is what comes back.
    assert (await _back(second, first - timedelta(days=1))).put == 1
    assert buckets.get_object(Bucket=PRIVATE, Key="media/one")["Body"].read() == b"second"


async def test_a_deleted_file_stays_30_days_and_then_goes(
    database: Database, second: store.Store, buckets: Any
) -> None:
    await _put("media/kept")
    await _put("media/one", b"deleted later")
    await _run(database, second)
    had_it = clock.now()
    clock.advance(86400)
    await storage.delete("media/one")
    assert await files.mark_gone(database.sessions, second) == 1
    assert await files.mark_gone(database.sessions, second) == 0  # said once
    assert (await _rows(database))["media/one"].missing_since is not None

    clock.advance(29 * 86400)
    assert await files.tidy(second, days=30) == 0
    # A copy from before it was deleted brings it back, and one from after doesn't.
    done = await _back(second)
    assert (done.put, done.there, done.not_then) == (0, 1, 1)
    done = await _back(second, had_it)
    assert (done.put, done.there) == (1, 1)
    await storage.delete("media/one")

    clock.advance(2 * 86400)
    assert await files.tidy(second, days=30) == 2  # the file, and the mark that it's gone
    await files.forget_gone(database.sessions, days=30)
    assert list(await _rows(database)) == ["media/kept"]
    assert len(names(buckets)) == 1


async def test_a_file_that_comes_back_is_copied_as_one_the_site_has(
    database: Database, second: store.Store, buckets: Any
) -> None:
    await _put("media/one")
    await _run(database, second)
    held = buckets.get_object(Bucket=PRIVATE, Key="media/one")["Body"].read()
    clock.advance(3600)
    _wipe(buckets, PRIVATE)
    await files.mark_gone(database.sessions, second)
    # Back with the same content and an older date, as a bucket wrongly named for a night is.
    buckets.put_object(Bucket=PRIVATE, Key="media/one", Body=held)
    went = await _run(database, second)
    assert went.copied == 1
    clock.advance(1)
    _wipe(buckets, PRIVATE)
    assert (await _back(second)).put == 1


async def test_a_locked_store_keeps_what_s_old_and_fails_nothing(
    database: Database, second: store.Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _put("media/one")
    await _run(database, second)
    await storage.delete("media/one")
    await files.mark_gone(database.sessions, second)
    clock.advance(31 * 86400)

    async def locked(name: str) -> bool:
        return False

    monkeypatch.setattr(second, "delete", locked)
    assert await files.tidy(second, days=30) == 0
    monkeypatch.undo()
    assert await files.tidy(second, days=30) == 2


async def test_a_copy_that_isn_t_in_the_store_after_all_is_made_again(
    database: Database, second: store.Store, buckets: Any
) -> None:
    for name in ("a", "b", "c"):
        await _put(f"media/{name}")
    await _run(database, second)
    lost = (await _rows(database))["media/b"].stored_as
    assert await second.delete(lost)
    assert await files.forget_lost(database.sessions, second) == 1
    assert (await _run(database, second)).copied == 1
    assert (await _rows(database))["media/b"].stored_as != lost
    _wipe(buckets, SECOND)  # another bucket was named: everything is new to it
    assert (await _run(database, second)).copied == 3


async def test_a_run_stops_in_time_and_the_next_goes_on(
    database: Database, second: store.Store
) -> None:
    for number in range(10):
        await _put(f"media/{number}")
    runs = 0
    while True:
        went = await _run(database, second, seconds=-1)
        runs += 1
        if went.finished:
            break
        assert went.copied == files.TOGETHER
    assert runs == 3
    assert len(await _rows(database)) == 10


async def test_one_bad_file_doesn_t_hold_up_the_rest(
    database: Database, second: store.Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(6):
        await _put(f"media/{number}")
    real = storage.read_range

    async def read(key: str, *args: Any, **kwargs: Any) -> bytes | None:
        if key == "media/3":
            raise storage.StorageError("The store refused to read a file: InternalError.")
        return await real(key, *args, **kwargs)

    monkeypatch.setattr(storage, "read_range", read)
    went = await _run(database, second)
    assert (went.copied, went.failed, went.finished) == (5, 1, True)
    assert went.reason == "The site's own storage wouldn't give a file."
    monkeypatch.undo()


async def test_a_store_that_s_down_stops_the_run(
    database: Database, second: store.Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(20):
        await _put(f"media/{number}")
    tried = 0

    async def down(*args: Any, **kwargs: Any) -> None:
        nonlocal tried
        tried += 1
        raise store.StoreFailed("The second store couldn't be reached to take a copy.")

    monkeypatch.setattr(second, "_call", down)
    with pytest.raises(store.StoreFailed):
        await files.copy_new(database.sessions, second, until=time.monotonic() + 60)
    assert tried <= files.ENOUGH + files.TOGETHER


async def test_a_file_that_changes_while_it_s_read_is_looked_for_again(
    database: Database, second: store.Store, buckets: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The night's files aren't all there until it is, as it is now and never half of each."""
    await _put("media/one", secrets.token_bytes(2 * store.PIECE))
    await _put("media/two")
    real = storage.read_range

    async def read(key: str, start: int, *args: Any, **kwargs: Any) -> bytes | None:
        if start:
            await _put("media/one", b"another now")
        return await real(key, start, *args, **kwargs)

    monkeypatch.setattr(storage, "read_range", read)
    went = await _run(database, second)
    monkeypatch.undo()
    assert (went.copied, went.failed, went.reason, went.finished) == (2, 0, None, True)
    assert len(names(buckets)) == 2
    assert (await _rows(database))["media/one"].size == len(b"another now")


async def test_a_file_that_keeps_changing_is_said_and_not_called_copied(
    database: Database, second: store.Store, buckets: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _put("media/one", secrets.token_bytes(2 * store.PIECE))
    await _put("media/two")
    real = storage.read_range

    async def read(key: str, start: int, *args: Any, **kwargs: Any) -> bytes | None:
        if start:
            await _put("media/one", secrets.token_bytes(2 * store.PIECE))
        return await real(key, start, *args, **kwargs)

    monkeypatch.setattr(storage, "read_range", read)
    went = await _run(database, second)
    monkeypatch.undo()
    assert (went.copied, went.failed, went.finished) == (1, 1, True)
    assert went.reason == "A file kept changing while it was being read."
    assert list(await _rows(database)) == ["media/two"]
    assert len(names(buckets)) == 1


async def test_a_file_that_goes_while_it_s_read_is_no_failure(
    database: Database, second: store.Store, buckets: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _put("media/one", secrets.token_bytes(2 * store.PIECE))
    real = storage.read_range

    async def read(key: str, start: int, *args: Any, **kwargs: Any) -> bytes | None:
        if start:
            await storage.delete("media/one")
        return await real(key, start, *args, **kwargs)

    monkeypatch.setattr(storage, "read_range", read)
    went = await _run(database, second)
    monkeypatch.undo()
    assert (went.copied, went.failed, went.finished) == (0, 0, True)
    assert names(buckets) == []


async def test_a_look_at_some_files_finds_one_that_s_wrong(
    database: Database, second: store.Store, buckets: Any
) -> None:
    for number in range(5):
        await _put(f"media/{number}")
    await _run(database, second)

    async def look() -> files.Checked:
        return await files.check(database.sessions, second, most=20, until=time.monotonic() + 60)

    assert await look() == files.Checked(5)
    rows = await _rows(database)
    async with database.sessions() as db:
        await db.execute(
            update(CopiedFile).where(CopiedFile.key == "media/1").values(sha256="0" * 64)
        )
        await db.commit()
    assert "isn't the one that was copied" in str((await look()).wrong)
    assert await second.delete(rows["media/1"].stored_as)
    assert "didn't open" in str((await look()).wrong)


async def test_a_site_with_no_storage_has_no_files_to_copy(
    database: Database, second: store.Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _put("media/one")
    await _run(database, second)
    for name in ("STORAGE_BUCKET", "STORAGE_ENDPOINT_URL"):
        monkeypatch.setenv(name, "")
    reset_config()
    assert files.buckets() == ()
    # Off isn't empty: nothing is taken for deleted.
    assert await files.mark_gone(database.sessions, second) == 0
    assert (await _run(database, second)).finished
    done = await _back(second)
    assert (done.put, done.failed) == (0, 1)
    assert done.reasons == ["The site's private bucket is off."]


async def test_a_big_file_is_never_held_whole(
    database: Database, second: store.Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Half a GB here. 2 GiB was measured by hand, on a real S3 server: the
    contract's "Changes after approval" has it."""
    size = 512 * 1024 * 1024
    block = secrets.token_bytes(store.PIECE)

    async def head(key: str, *, public: bool = False) -> StoredFile:
        return StoredFile(key, size, "video/mp4", False, "big.mp4")

    async def read(key: str, start: int, length: int, **kwargs: Any) -> bytes:
        return block[: min(length, size - start)]

    sent = 0

    async def call(action: str, function: Any, **asked: Any) -> dict[str, str]:
        nonlocal sent
        sent += len(asked.get("Body", b""))
        return {"UploadId": "u", "ETag": "e"}

    monkeypatch.setattr(storage, "head", head)
    monkeypatch.setattr(storage, "read_range", read)
    monkeypatch.setattr(second, "_call", call)
    unit = 1 if sys.platform == "darwin" else 1024
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unit
    listed = ListedFile("media/big.mp4", size, "e", clock.now())
    assert await files._copy(database.sessions, second, "private", listed, None)
    grown = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unit - before
    assert sent > size
    assert grown < 200 * 1024 * 1024


def test_a_name_that_isn_t_ours_is_passed_over() -> None:
    assert files._version("files/private/ab/readme.txt") is None
    assert files._version("files/private/ab/20291229T081500000000Z") is None
