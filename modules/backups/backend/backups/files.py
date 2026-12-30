"""The site's files, out and back (`dev plans/contracts/backups.md` §2, steps
5 and 6; decision 0127).

A file is copied once, and again only when the bucket says it changed. Its
copy's name in the second store says which file it is (a keyed hash of its
name), and since when the site had it:

    files/<bucket>/<id>/<when>-<random>          this version, from `when`
    files/<bucket>/<id>/<when>-<random>.new      the same, in place of an older one
    files/<bucket>/<id>/<when>-<random>.gone     from `when`, the site had none

So what the site had when any copy of its database was made is read from the
names alone (`_as_of`), with no database at hand. A version stays while the
site has it, then `files_days` more after it's replaced or gone (`tidy`).

What's copied is every file of both buckets, the ones put there by hand too,
but for two kinds that are gone in days by design: a browser's upload that
nobody finished, and the ZIP of an account's data someone asked for.

One file is read and sent a piece at a time, so its size never matters; small
ones go a few at once. A file that can't be copied is counted and passed over,
so one bad file never holds up the rest.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
import tempfile
import time
from collections.abc import AsyncGenerator, AsyncIterator, Callable, Iterable
from contextlib import aclosing
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, BinaryIO, cast

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backups import seal
from backups.models import CopiedFile
from backups.store import GONE, PIECE, SKEW, Store, StoreFailed, opened, short, stamp, unstamp
from kernel import clock, storage
from kernel.config import KernelConfig, get_config, storage_missing

Sessions = Callable[[], AsyncSession]

FILES = "files/"
REPLACED = ".new"
#: What isn't copied: an upload nobody finished, and an account's export.
_PASSING = re.compile(r"[a-z][a-z0-9-]*/uploads/[0-9a-f-]{36}|kernel/exports/.*", re.DOTALL)
#: Files up to this size go `TOGETHER` at a time; a bigger one goes alone.
SMALL = 4 * 1024 * 1024
TOGETHER = 4
_PAGE = 1000
#: Times one run looks for a file that changed while it was being read.
LOOKS = 3
#: This many failures one after another is the store's or the bucket's, not the files'.
ENOUGH = 5
#: A file being put back is held in memory up to this size, then on the disk.
IN_MEMORY = 32 * 1024 * 1024
_LENGTH = 4


class _Moved(Exception):
    """The file changed or went while it was being read."""


def buckets(config: KernelConfig | None = None) -> tuple[str, ...]:
    """The site's buckets: none while its storage is off."""
    config = config or get_config()
    if storage_missing(config):
        return ()
    return ("private", "public") if config.storage_public_bucket.strip() else ("private",)


def file_id(store: Store, bucket: str, key: str) -> str:
    """The file's folder: a hash only the key's holder can make."""
    named = f"{bucket}/{key}".encode("utf-8", "surrogatepass")
    return hmac.new(seal.derive(store.key, "names"), named, hashlib.sha256).hexdigest()[:40]


async def _in_bucket(bucket: str) -> AsyncIterator[storage.ListedFile]:
    """The bucket's files to copy, in the order of their names."""
    after: str | None = None
    while True:
        page = await storage.list_files(after=after, limit=_PAGE, public=bucket == "public")
        for each in page:
            if _PASSING.fullmatch(each.key) is None:
                yield each
        if len(page) < _PAGE:
            return
        after = page[-1].key


async def _missing_from[T](
    rows: AsyncIterator[T], name_of: Callable[[T], str], names: AsyncIterator[str]
) -> AsyncIterator[T]:
    """The rows whose name isn't among `names`; both are in the names' order."""
    name = await anext(names, None)
    async for row in rows:
        while name is not None and name < name_of(row):
            name = await anext(names, None)
        if name != name_of(row):
            yield row


# --- before the database is read ----------------------------------------------------------------


async def mark_gone(sessions: Sessions, store: Store) -> int:
    """Notes each file the site no longer has, here and in the store: how many
    were newly gone. Called as a copy begins, so the store knows what the site
    had at that moment, and a file deleted before it doesn't come back with it."""
    marked = 0
    for bucket in ("private", "public"):
        if bucket not in buckets():
            continue
        now = clock.now()

        async def known(bucket: str = bucket) -> AsyncIterator[CopiedFile]:
            after = ""
            while True:
                async with sessions() as db:
                    page = list(
                        await db.scalars(
                            select(CopiedFile)
                            .where(
                                CopiedFile.bucket == bucket,
                                CopiedFile.key > after,
                                CopiedFile.missing_since.is_(None),
                            )
                            .order_by(CopiedFile.key)
                            .limit(_PAGE)
                        )
                    )
                for row in page:
                    yield row
                if len(page) < _PAGE:
                    return
                after = page[-1].key

        async def present(bucket: str = bucket) -> AsyncIterator[str]:
            async for each in _in_bucket(bucket):
                yield each.key

        async for row in _missing_from(known(), lambda row: row.key, present()):
            folder = file_id(store, bucket, row.key)
            await store.put(f"{FILES}{bucket}/{folder}/{stamp(now)}-{short()}{GONE}", b"")
            async with sessions() as db:
                await db.execute(
                    update(CopiedFile)
                    .where(CopiedFile.bucket == bucket, CopiedFile.key == row.key)
                    .values(missing_since=now)
                )
                await db.commit()
            marked += 1
    return marked


async def forget_lost(sessions: Sessions, store: Store) -> int:
    """Forgets each file whose copy isn't in the store after all (another
    bucket was named, or someone cleared it), so it's copied again."""

    async def known() -> AsyncIterator[str]:
        after = ""
        while True:
            async with sessions() as db:
                page = list(
                    await db.scalars(
                        select(CopiedFile.stored_as)
                        .where(CopiedFile.stored_as > after)
                        .order_by(CopiedFile.stored_as)
                        .limit(_PAGE)
                    )
                )
            for name in page:
                yield name
            if len(page) < _PAGE:
                return
            after = page[-1]

    async def stored() -> AsyncIterator[str]:
        async for each in store.names(FILES):
            yield each.name

    lost = 0
    async for name in _missing_from(known(), str, stored()):
        async with sessions() as db:
            await db.execute(delete(CopiedFile).where(CopiedFile.stored_as == name))
            await db.commit()
        lost += 1
    return lost


# --- the files that are new or changed ----------------------------------------------------------


@dataclass
class Pass:
    """How far one run got."""

    copied: int = 0
    failed: int = 0
    #: Files that changed or went while they were being read.
    moved: int = 0
    #: The first failure's words.
    reason: str | None = None
    #: Whether it came to the end of the list; if not, another run goes on.
    finished: bool = False


async def _copy(
    sessions: Sessions, store: Store, bucket: str, listed: storage.ListedFile, had: Any
) -> bool:
    """One file, copied and noted; False if it's gone. `_Moved` if it changed
    or went while it was being read."""
    public = bucket == "public"
    about = await storage.head(listed.key, public=public)
    if about is None:
        return False
    when, kind = listed.changed_at, ""
    if had is not None:
        # After what came before it, whatever its own date says: a bucket's dates may be
        # whole seconds, and a file that's back may have an old one.
        last = _version(had.stored_as)
        before = had.missing_since or (last.when if last else when)
        when = max(when, before + timedelta(milliseconds=1))
        kind = "" if had.missing_since else REPLACED
    name = f"{FILES}{bucket}/{file_id(store, bucket, listed.key)}/{stamp(when)}-{short()}{kind}"
    label = json.dumps(
        {
            "key": listed.key,
            "bucket": bucket,
            "size": listed.size,
            "content_type": about.content_type,
            "inline": about.inline,
            "filename": about.filename,
        }
    ).encode("utf-8", "surrogatepass")
    content = hashlib.sha256()
    async with store.upload(name, expected=listed.size) as sending:
        await sending.write(len(label).to_bytes(_LENGTH, "big") + label)
        at = 0
        while at < listed.size:
            data = await storage.read_range(listed.key, at, PIECE, public=public, etag=listed.etag)
            if not data:
                raise _Moved
            await asyncio.to_thread(content.update, data)
            await sending.write(data)
            at += len(data)
    values = {
        "etag": listed.etag,
        "size": listed.size,
        "copied_at": clock.now(),
        "stored_as": name,
        "sha256": content.hexdigest(),
        "missing_since": None,
    }
    async with sessions() as db:
        await db.execute(
            insert(CopiedFile)
            .values(bucket=bucket, key=listed.key, **values)
            .on_conflict_do_update(index_elements=["bucket", "key"], set_=values)
        )
        await db.commit()
    return True


async def _new_ones(
    sessions: Sessions, bucket: str
) -> AsyncGenerator[tuple[storage.ListedFile, Any]]:
    """Each file that's new or changed, with what's known of its last copy."""

    async def compared(page: list[storage.ListedFile]) -> list[tuple[storage.ListedFile, Any]]:
        async with sessions() as db:
            rows = {
                row.key: row
                for row in await db.scalars(
                    select(CopiedFile).where(
                        CopiedFile.bucket == bucket, CopiedFile.key.in_([each.key for each in page])
                    )
                )
            }
        found = []
        for each in page:
            had = rows.get(each.key)
            same = (
                had is not None
                and had.missing_since is None
                and (had.etag, had.size) == (each.etag, each.size)
            )
            if not same:
                found.append((each, had))
        return found

    held: list[storage.ListedFile] = []
    async for each in _in_bucket(bucket):
        held.append(each)
        if len(held) == _PAGE:
            for found in await compared(held):
                yield found
            held = []
    for found in await compared(held):
        yield found


async def copy_new(sessions: Sessions, store: Store, *, until: float) -> Pass:
    """Copies what's new or changed, until `time.monotonic()` passes `until`.
    Another run begins at the start of the list again, and passes quickly over
    what this one copied.

    A file that changed while it was being read isn't in the store as it is
    now, so the list is gone through again for it. One that has done so
    `LOOKS` times counts as failed."""
    copied = 0
    for _ in range(LOOKS):
        went = await _through(sessions, store, until=until)
        went.copied = copied = copied + went.copied
        if not went.finished or not went.moved:
            return went
    went.failed += went.moved
    went.reason = went.reason or "A file kept changing while it was being read."
    return went


async def _through(sessions: Sessions, store: Store, *, until: float) -> Pass:
    """Once through the list, or as far as `until` lets it."""
    went = Pass()
    in_a_row = 0

    async def one(bucket: str, listed: storage.ListedFile, had: Any) -> None:
        nonlocal in_a_row
        try:
            # Added after the wait: `+=` across it would lose the ones beside this one.
            copied = await _copy(sessions, store, bucket, listed, had)
            went.copied += copied
        except _Moved:
            went.moved += 1
        except (StoreFailed, storage.StorageError) as error:
            in_a_row += 1
            went.failed += 1
            if went.reason is None:
                went.reason = (
                    str(error)
                    if isinstance(error, StoreFailed)
                    else "The site's own storage wouldn't give a file."
                )
            if in_a_row >= ENOUGH:
                raise
        else:
            in_a_row = 0

    for bucket in buckets():
        small: list[tuple[storage.ListedFile, Any]] = []
        async with aclosing(_new_ones(sessions, bucket)) as found:
            async for listed, had in found:
                if listed.size > SMALL:
                    await one(bucket, listed, had)
                else:
                    small.append((listed, had))
                if len(small) == TOGETHER:
                    await _together(one(bucket, *each) for each in small)
                    small = []
                if time.monotonic() > until and not small:
                    return went
        await _together(one(bucket, *each) for each in small)
    went.finished = True
    return went


async def _together(copies: Iterable[Any]) -> None:
    """All of them, to their ends: the first failure is raised once none is running."""
    for ended in await asyncio.gather(*copies, return_exceptions=True):
        if isinstance(ended, BaseException):
            raise ended


# --- what's past its keep -----------------------------------------------------------------------


@dataclass(frozen=True)
class _Version:
    name: str
    when: datetime
    gone: bool
    replaced: bool


def _version(name: str) -> _Version | None:
    """What a name in a file's folder says; None for something not ours."""
    last = name.rpartition("/")[2]
    when, mark, rest = last.partition("-")
    try:
        at = unstamp(when)
    except ValueError:
        return None
    return _Version(name, at, rest.endswith(GONE), rest.endswith(REPLACED)) if mark else None


async def _by_file(store: Store) -> AsyncIterator[list[_Version]]:
    """Each file's versions, oldest first."""
    folder, held = "", list[_Version]()
    async for each in store.names(FILES):
        found = _version(each.name)
        if found is None:
            continue
        inside = each.name.rpartition("/")[0]
        if inside != folder and held:
            yield held
            held = []
        folder = inside
        held.append(found)
    if held:
        yield held


async def tidy(store: Store, *, days: int) -> int:
    """Deletes each version replaced, or gone from the site, over `days` ago.
    One the store won't give up is tried again the next night."""
    before = clock.now() - timedelta(days=days)
    dropped = 0
    async for versions in _by_file(store):
        # A version ends when the next begins; a mark that the file is gone, once it's old.
        ends = [each.when for each in versions[1:]] + [
            versions[-1].when if versions[-1].gone else None
        ]
        for version, end in zip(versions, ends, strict=True):
            if end is None or end >= before or not await store.delete(version.name):
                break
            dropped += 1
    return dropped


async def forget_gone(sessions: Sessions, *, days: int) -> None:
    """Drops the note of each file gone so long that its copy is too."""
    before = clock.now() - timedelta(days=days)
    async with sessions() as db:
        await db.execute(delete(CopiedFile).where(CopiedFile.missing_since < before))
        await db.commit()


# --- reading them back --------------------------------------------------------------------------


@dataclass(frozen=True)
class Label:
    """What a file's copy says it is."""

    file: storage.StoredFile
    bucket: str


async def _read(store: Store, name: str, into: BinaryIO | None) -> tuple[Label, str]:
    """One file's copy, opened: what it is, and its content's hash. Its
    content goes `into` a file if there's one given."""
    held = bytearray()
    label: Label | None = None
    content = hashlib.sha256()
    length = 0
    async with aclosing(opened(store, name)) as pieces:
        async for piece in pieces:
            data = piece
            if label is None:
                held += piece
                if len(held) < _LENGTH:
                    continue
                size = int.from_bytes(held[:_LENGTH], "big")
                if len(held) < _LENGTH + size:
                    continue
                label = _label(bytes(held[_LENGTH : _LENGTH + size]))
                data = bytes(held[_LENGTH + size :])
                held.clear()

            def take(data: bytes = data) -> None:
                content.update(data)
                if into is not None:
                    into.write(data)

            await asyncio.to_thread(take)
            length += len(data)
    if label is None or length != label.file.size:
        raise seal.Changed
    return label, content.hexdigest()


def _label(data: bytes) -> Label:
    said = json.loads(data.decode("utf-8", "surrogatepass"))
    return Label(
        storage.StoredFile(
            said["key"], said["size"], said["content_type"], said["inline"], said["filename"]
        ),
        said["bucket"],
    )


@dataclass(frozen=True)
class Checked:
    """How a look at some files went. `wrong` is why one didn't pass."""

    files: int
    wrong: str | None = None


async def check(sessions: Sessions, store: Store, *, most: int, until: float) -> Checked:
    """Reads up to `most` files back from the store, picked at random, and
    compares each with what was copied, until `until`."""
    async with sessions() as db:
        rows = list(
            await db.scalars(
                select(CopiedFile)
                .where(CopiedFile.missing_since.is_(None))
                .order_by(func.random())
                .limit(most)
            )
        )
    looked = 0
    for row in rows:
        if time.monotonic() > until:
            break
        try:
            label, found = await _read(store, row.stored_as, None)
        except seal.SealError as error:
            return Checked(looked, f"A file read back from the store didn't open. {error}")
        if found != row.sha256 or (label.bucket, label.file.key) != (row.bucket, row.key):
            return Checked(looked, "A file read back from the store isn't the one that was copied.")
        looked += 1
    return Checked(looked)


def _as_of(versions: list[_Version], made_at: datetime) -> _Version | None:
    """The version the site had at `made_at`, or None if it had none."""
    then = [each for each in versions if each.when <= (made_at if each.gone else made_at + SKEW)]
    if then:
        return None if then[-1].gone else then[-1]
    # Its version of that day is past its keep; the one that replaced it is the nearest there is.
    return versions[0] if versions[0].replaced else None


@dataclass
class PutBack:
    """What `put_back` did, in counts."""

    #: Put back in the site's buckets.
    put: int = 0
    #: There already, and left alone.
    there: int = 0
    #: In the store, but not the site's when the copy was made.
    not_then: int = 0
    failed: int = 0
    reasons: list[str] = field(default_factory=list)


async def put_back(
    store: Store, *, made_at: datetime, tell: Callable[[PutBack], None] = lambda _: None
) -> PutBack:
    """Puts each file the site had at `made_at`, and no longer has, back in its
    bucket under its own name. A file that's there is never touched."""
    done = PutBack()
    there: dict[str, set[str]] = {}
    for bucket in buckets():
        there[bucket] = {file_id(store, bucket, each.key) async for each in _in_bucket(bucket)}
    async for versions in _by_file(store):
        _, bucket, folder, _ = versions[0].name.split("/")
        if folder in there.get(bucket, set()):
            done.there += 1
            continue
        version = _as_of(versions, made_at)
        if version is None:
            done.not_then += 1
            continue
        try:
            if bucket not in there:
                raise storage.StorageNotConfigured(f"The site's {bucket} bucket is off.")
            with tempfile.SpooledTemporaryFile(max_size=IN_MEMORY) as spool:
                into = cast(BinaryIO, spool)
                label, _ = await _read(store, version.name, into)
                into.seek(0)
                await storage.put_back(label.file, into, public=bucket == "public")
        except (
            seal.SealError,
            StoreFailed,
            storage.StorageError,
            storage.StorageNotConfigured,
        ) as error:
            done.failed += 1
            if str(error) not in done.reasons:
                done.reasons.append(str(error))
            continue
        done.put += 1
        tell(done)
    return done
