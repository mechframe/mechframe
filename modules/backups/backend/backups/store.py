"""The second store (`dev plans/contracts/backups.md` §2; decision 0127): where
the copies go, how they're named there, and how a piece at a time is sent and
read.

**Set up by six variables** in the host's environment, typed by the owner and
read from there only: `BACKUPS_ENDPOINT_URL`, `BACKUPS_REGION` (blank is
`auto`), `BACKUPS_BUCKET`, `BACKUPS_ACCESS_KEY_ID`,
`BACKUPS_SECRET_ACCESS_KEY` and `BACKUPS_KEY`. None set and the module is
quietly off; some set, or one wrong, and it's off with `problems` saying what's
the matter, by name and never by value.

**Everything is under the key's own folder** (`seal.fingerprint`), so a site
never reads or clears another's, or another key's:

    <key>/copies/<name>/database         the database, sealed
    <key>/copies/<name>/manifest.json    written last: without it, it's no copy
    <key>/files/<bucket>/<id>/<when>-<random>        a file, sealed
    <key>/files/<bucket>/<id>/<when>-<random>.gone   the site no longer has it
    <key>/erased/<when>-<random>         an account erased, sealed

A copy's name is the second it began and eight random characters. A file's id
is a keyed hash of its name, which is sealed inside: the store learns neither.
`when` is when that version of the file was put on the site, so what the site
had at any moment is read from the names alone.

**Nothing is ever written over.** Each name is used once, so a store that locks
its files for a set time, as the owner may have it do, takes every copy; and
its refusal to delete one still locked is an ordinary answer (`delete` says
False), tried again the next night.

boto3 is set up as `kernel.storage` sets it up, for the same stores, and runs
on worker threads. A failure is `StoreFailed`, in words for the page, with the
store's error code and never a key or an address.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import secrets
from collections.abc import AsyncGenerator, AsyncIterator, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

import boto3
from boto3.exceptions import Boto3Error
from botocore.config import Config as ClientConfig
from botocore.exceptions import BotoCoreError, ClientError

from backups import seal
from kernel import clock
from kernel.config import KernelConfig, get_config

ENDPOINT = "BACKUPS_ENDPOINT_URL"
REGION = "BACKUPS_REGION"
BUCKET = "BACKUPS_BUCKET"
KEY_ID = "BACKUPS_ACCESS_KEY_ID"
SECRET = "BACKUPS_SECRET_ACCESS_KEY"  # noqa: S105 (the variable's name, not a secret)
SEAL_KEY = "BACKUPS_KEY"
NEEDED = (ENDPOINT, BUCKET, KEY_ID, SECRET, SEAL_KEY)

#: What's sent and read at a time.
PIECE = 16 * 1024 * 1024
#: The most pieces a store joins into one file, with room to spare.
MAX_PIECES = 9_500
#: A file's pieces left behind by a run that died are cleared after this long.
LEFT_BEHIND = timedelta(days=2)
#: The site's clock and its bucket's may differ by this much.
SKEW = timedelta(minutes=15)
_STAMP = "%Y%m%dT%H%M%S%fZ"
GONE = ".gone"

_MISSING = frozenset({"NoSuchKey", "404", "NotFound"})
#: What a store answers a delete it won't do with: locked, or not this key's to delete.
_KEPT = frozenset({"AccessDenied", "ObjectLocked", "InvalidRequest", "MethodNotAllowed", "403"})


class NotSetUp(Exception):
    """The second store isn't set up. `missing` names the variables not set,
    and `problems` says what's wrong with the ones that are."""

    def __init__(self, missing: tuple[str, ...], problems: tuple[str, ...]) -> None:
        super().__init__("The second store isn't set up.")
        self.missing = missing
        self.problems = problems


class StoreFailed(Exception):
    """The store refused, or couldn't be reached. Its text is for a person."""


@dataclass(frozen=True)
class Place:
    """The second store, as the variables name it."""

    endpoint: str
    region: str
    bucket: str
    key_id: str = field(repr=False)
    secret: str = field(repr=False)
    key: bytes = field(repr=False)


def _value(environ: Mapping[str, str], name: str) -> str:
    return environ.get(name, "").strip()


def missing(environ: Mapping[str, str]) -> tuple[str, ...]:
    """The variables still to set, in order; all of them on a site that hasn't begun."""
    return tuple(name for name in NEEDED if not _value(environ, name))


def _address(url: str) -> str:
    """Scheme, host and port: a bucket pasted onto the end isn't part of it."""
    parts = urlsplit(url.strip())
    return f"{parts.scheme}://{parts.netloc}".lower()


def is_the_site_s_own(
    environ: Mapping[str, str], *, endpoint: str, private: str, public: str
) -> bool:
    """Whether the second store is one of the buckets it's meant to be a copy of."""
    bucket = _value(environ, BUCKET)
    return (
        bool(bucket)
        and bucket in {private.strip(), public.strip()}
        and _address(_value(environ, ENDPOINT)) == _address(endpoint)
    )


def problems(environ: Mapping[str, str], config: KernelConfig) -> tuple[str, ...]:
    """What's wrong with the variables that are set, each a sentence with no value in it."""
    found = []
    endpoint = _value(environ, ENDPOINT)
    if endpoint:
        parts = urlsplit(endpoint)
        if parts.scheme != "https" or not parts.hostname:
            found.append(f"{ENDPOINT} isn't an https:// address.")
    text = _value(environ, SEAL_KEY)
    if text:
        try:
            seal.read_key(text)
        except ValueError as error:
            found.append(str(error))
    if is_the_site_s_own(
        environ,
        endpoint=config.storage_endpoint_url,
        private=config.storage_bucket,
        public=config.storage_public_bucket,
    ):
        found.append(
            f"{BUCKET} is one of the site's own buckets: a copy there goes when the site's files do."
        )
    return tuple(found)


def place(environ: Mapping[str, str] | None = None) -> Place:
    """The second store, or `NotSetUp`."""
    environ = os.environ if environ is None else environ
    absent, wrong = missing(environ), problems(environ, get_config())
    if absent or wrong:
        raise NotSetUp(absent, wrong)
    return Place(
        endpoint=_address(_value(environ, ENDPOINT)),
        region=_value(environ, REGION) or "auto",
        bucket=_value(environ, BUCKET),
        key_id=_value(environ, KEY_ID),
        secret=_value(environ, SECRET),
        key=seal.read_key(_value(environ, SEAL_KEY)),
    )


def same_address(at: Place, config: KernelConfig) -> bool:
    """Whether the copies and the site's files are at one storage address, so
    one lost account takes both."""
    own = config.storage_endpoint_url.strip()
    return bool(own) and _address(own) == at.endpoint


def stamp(at: datetime) -> str:
    """A time as a name holds it: UTC, to the microsecond, in order as text."""
    return at.astimezone(UTC).strftime(_STAMP)


def unstamp(text: str) -> datetime:
    """`stamp` read back. ValueError for anything else."""
    return datetime.strptime(text, _STAMP).replace(tzinfo=UTC)


@lru_cache(maxsize=2)
def _client(endpoint: str, region: str, key_id: str, secret: str) -> Any:
    return boto3.session.Session().client(
        "s3",
        endpoint_url=endpoint,
        region_name=region,
        aws_access_key_id=key_id,
        aws_secret_access_key=secret,
        config=ClientConfig(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=5,
            read_timeout=60,
            retries={"total_max_attempts": 4, "mode": "standard"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def _code(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code") or "unknown")


@dataclass(frozen=True)
class Listed:
    """One thing in the store: its name inside the key's folder."""

    name: str
    size: int
    changed_at: datetime


class Store:
    """The key's folder in the second store. Every name is inside it."""

    def __init__(self, at: Place) -> None:
        self.at = at
        self.key = at.key
        self._home = f"{seal.fingerprint(at.key)}/"
        self._client = _client(at.endpoint, at.region, at.key_id, at.secret)

    async def _call[T](self, action: str, function: Callable[..., T], **asked: Any) -> T:
        try:
            return await asyncio.to_thread(function, Bucket=self.at.bucket, **asked)
        except ClientError as error:
            raise StoreFailed(f"The second store refused to {action} ({_code(error)}).") from error
        except (BotoCoreError, Boto3Error) as error:
            raise StoreFailed(
                f"The second store couldn't be reached to {action} ({type(error).__name__})."
            ) from error

    async def put(self, name: str, data: bytes) -> None:
        """Something small, whole."""
        await self._call(
            "take a copy",
            self._client.put_object,
            Key=self._home + name,
            Body=data,
            ContentType="application/octet-stream",
        )

    async def get(self, name: str, *, most: int = PIECE) -> bytes | None:
        """Something small, whole: None if it isn't there, `StoreFailed` for
        something over `most` bytes, which nothing of ours is."""

        def read(**asked: Any) -> bytes | None:
            try:
                answer = self._client.get_object(**asked)
            except ClientError as error:
                if _code(error) in _MISSING:
                    return None
                raise
            body = answer["Body"]
            try:
                return bytes(body.read(most + 1))
            finally:
                body.close()

        data = await self._call("give a copy back", read, Key=self._home + name)
        if data is not None and len(data) > most:
            raise StoreFailed("Something in the second store is bigger than anything put there.")
        return data

    async def read(self, name: str) -> AsyncIterator[bytes]:
        """Something of any size, a piece at a time. Nothing at all if it
        isn't there: an `Opener` calls that cut short."""
        start = 0
        while True:
            asked = f"bytes={start}-{start + PIECE - 1}"

            def piece(**given: Any) -> bytes:
                try:
                    answer = self._client.get_object(**given)
                except ClientError as error:
                    if _code(error) in _MISSING | {"InvalidRange"}:
                        return b""
                    raise
                body = answer["Body"]
                try:
                    return bytes(body.read())
                finally:
                    body.close()

            data = await self._call("give a copy back", piece, Key=self._home + name, Range=asked)
            if data:
                yield data
            if len(data) < PIECE:
                return
            start += len(data)

    async def names(self, prefix: str, *, after: str = "") -> AsyncIterator[Listed]:
        """What's under `prefix`, in the order of the names, after `after`."""
        start = self._home + (after or prefix)
        while True:
            answer = await self._call(
                "list the copies",
                self._client.list_objects_v2,
                Prefix=self._home + prefix,
                StartAfter=start,
                MaxKeys=1000,
            )
            found = answer.get("Contents", [])
            for each in found:
                yield Listed(
                    str(each["Key"]).removeprefix(self._home),
                    int(each["Size"]),
                    each["LastModified"],
                )
            if not answer.get("IsTruncated") or not found:
                return
            start = str(found[-1]["Key"])

    async def delete(self, name: str) -> bool:
        """Whether it's gone: False from a store that keeps it, locked for now."""
        try:
            await asyncio.to_thread(
                self._client.delete_object, Bucket=self.at.bucket, Key=self._home + name
            )
        except ClientError as error:
            if _code(error) in _KEPT:
                return False
            raise StoreFailed(
                f"The second store refused to clear an old copy ({_code(error)})."
            ) from error
        except (BotoCoreError, Boto3Error) as error:
            raise StoreFailed(
                f"The second store couldn't be reached to clear an old copy ({type(error).__name__})."
            ) from error
        return True

    async def drop_left_behind(self) -> None:
        """The pieces of files whose sending died, gone. A store that can't
        list or drop them is no failure: they cost room and nothing else."""

        def drop(**asked: Any) -> None:
            before = clock.now() - LEFT_BEHIND
            answer = self._client.list_multipart_uploads(**asked, Prefix=self._home)
            for each in answer.get("Uploads", []):
                if each["Initiated"] < before:
                    self._client.abort_multipart_upload(
                        **asked, Key=each["Key"], UploadId=each["UploadId"]
                    )

        try:
            await self._call("clear what was left behind", drop)
        except StoreFailed:
            return

    def upload(self, name: str, *, expected: int = 0) -> Upload:
        """Sends something of any size, sealed under its own name, a piece at
        a time. `expected` is about how big: past 148 GB, the pieces grow."""
        return Upload(self, name, expected)


class Upload:
    """One thing on its way to the store, sealed as it goes:

        async with store.upload(name) as sending:
            await sending.write(data)
        sending.size, sending.sha256   # of what the store holds

    Leaving the block sends the end; an exception in it leaves nothing there."""

    def __init__(self, store: Store, name: str, expected: int) -> None:
        self._store = store
        self._name = store._home + name
        self._sealer = seal.Sealer(store.key, name)
        self._piece = max(PIECE, (expected // MAX_PIECES // PIECE + 1) * PIECE)
        self._held = bytearray()
        self._parts: list[dict[str, Any]] = []
        self._id: str | None = None
        self.size = 0
        self._hash = hashlib.sha256()

    @property
    def sha256(self) -> str:
        return self._hash.hexdigest()

    async def __aenter__(self) -> Upload:
        return self

    async def write(self, data: bytes) -> None:
        def add() -> None:
            made = self._sealer.update(data)
            self._hash.update(made)
            self._held.extend(made)

        await asyncio.to_thread(add)
        while len(self._held) > self._piece:
            await self._send(self._piece)

    async def _send(self, length: int) -> None:
        client, store = self._store._client, self._store
        if self._id is None:
            begun = await store._call(
                "take a copy",
                client.create_multipart_upload,
                Key=self._name,
                ContentType="application/octet-stream",
            )
            self._id = str(begun["UploadId"])
        data = bytes(memoryview(self._held)[:length])
        del self._held[:length]
        number = len(self._parts) + 1
        answer = await store._call(
            "take a copy",
            client.upload_part,
            Key=self._name,
            UploadId=self._id,
            PartNumber=number,
            Body=data,
        )
        self._parts.append({"PartNumber": number, "ETag": answer["ETag"]})
        self.size += len(data)

    async def _finish(self) -> None:
        def end() -> None:
            made = self._sealer.finish()
            self._hash.update(made)
            self._held.extend(made)

        await asyncio.to_thread(end)
        client, store = self._store._client, self._store
        if self._id is None and len(self._held) <= self._piece:
            data = bytes(self._held)
            self._held.clear()
            await store._call(
                "take a copy",
                client.put_object,
                Key=self._name,
                Body=data,
                ContentType="application/octet-stream",
            )
            self.size = len(data)
            return
        while self._held:
            await self._send(min(self._piece, len(self._held)))
        await store._call(
            "take a copy",
            client.complete_multipart_upload,
            Key=self._name,
            UploadId=self._id,
            MultipartUpload={"Parts": self._parts},
        )

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        try:
            if kind is None:
                await self._finish()
                self._id = None
        finally:
            if self._id is not None:
                await asyncio.shield(self._drop())

    async def _drop(self) -> None:
        try:
            await self._store._call(
                "drop a copy",
                self._store._client.abort_multipart_upload,
                Key=self._name,
                UploadId=self._id,
            )
        except StoreFailed:
            return  # `drop_left_behind` clears it


async def opened(
    store: Store, name: str, *, seen: Callable[[bytes], None] | None = None
) -> AsyncGenerator[bytes]:
    """What was sent as `name`, opened a piece at a time. `seal.SealError` when
    it can't be; `seal.CutShort` when there's nothing there. `seen` is shown
    each piece as the store holds it."""
    opener = seal.Opener(store.key, name)
    async for data in store.read(name):
        if seen is not None:
            await asyncio.to_thread(seen, data)
        content = await asyncio.to_thread(opener.update, data)
        if content:
            yield content
    opener.finish()


async def put_sealed(store: Store, name: str, data: bytes) -> None:
    """Something small, sealed whole under its own name."""
    await store.put(name, seal.seal_all(store.key, name, data))


async def get_sealed(store: Store, name: str) -> bytes | None:
    """What `put_sealed` was given, or None if there's nothing there."""
    sealed = await store.get(name)
    return None if sealed is None else seal.open_all(store.key, name, sealed)


def short() -> str:
    """Eight random characters, so no name is ever used twice."""
    return secrets.token_hex(4)
