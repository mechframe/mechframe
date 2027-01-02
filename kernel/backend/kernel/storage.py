"""Object storage for modules and jobs (SPEC.md sections 6 and 15; decision 0032).

Lifted from Basefra.me `backend/app/storage/service.py` and VybeSite
`backend/app/backup.py`: boto3 against an S3-compatible store, Cloudflare R2
on a live site, set up the way R2 needs (path-style addressing, SigV4, region
`auto`, checksums only when required). The contract is
`dev plans/contracts/k3-storage.md`.

- **Two buckets.** `STORAGE_BUCKET` is private: its files are reached only
  through `signed_url`, a link that lives from 1 second to 6 hours (5 minutes
  unless asked). `STORAGE_PUBLIC_BUCKET` is served to anyone at
  `STORAGE_PUBLIC_URL`: stream files and photos. A file an outside provider
  fetches, such as a print file, goes in the public bucket under
  `unguessable_key`, and its module deletes it when the job ends.
- **Uploads straight to the bucket** (decision 0080): `signed_put` signs a
  browser's PUT of one file, its type, length and download header fixed by
  the signature; `head` and `peek` read back what landed, and `copy` moves
  it on the store's side. A big file goes in parts (decision 0115):
  `begin_parts`, a `signed_part` for each, `list_parts` for what the store
  has, then `join_parts` or `drop_parts`. `kernel.uploads` keeps the tickets.
- **A bucket as a whole** (decision 0126), for keeping a copy of the site's
  files somewhere else: `list_files` pages through every key, `read_range`
  reads a file a piece at a time, and `put_back` stores one again as `head`
  said it was. These, and `head`, take any key a bucket can hold, since a
  file dropped in by hand is the site's too.
- **Inline or download** (SPEC 15). Only PNG, JPEG, GIF, WebP and AVIF whose
  bytes match are stored inline. Everything else, SVG included, is stored as an
  attachment, and every signed link signs `attachment` in, so a page uploaded
  as a file never renders on the store's address. `<img>`, `<audio>` and
  `<video>` still play an attachment.
- **A test copy only reads** the live site's buckets (`kernel.copies`, decision
  0168): a delete there does nothing, and anything that would store is
  `CopyOnlyReads`.
- **Keys** follow `check_key`; a module's keys start with its id. A bad key, a
  bad content type or a file that can't seek is the caller's bug: ValueError,
  raised before anything else.
- **Off the event loop.** boto3 is synchronous, so every call that reaches the
  store runs in `asyncio.to_thread`. A call in flight can't be cancelled; the
  client's timeouts and its three tries bound it.
- **Failures.** A missing file is `None` (`get`) or `False` (`download`). Any
  other failure is `StorageError`, which carries the store's error code and
  never a key or a secret. With nothing set, every call raises
  `StorageNotConfigured`, naming the variables to set.
"""

from __future__ import annotations

import asyncio
import io
import re
import secrets
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from typing import Any, BinaryIO
from urllib.parse import quote, unquote, urlsplit

import boto3
from boto3.exceptions import Boto3Error
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from kernel import copies
from kernel.config import get_config, storage_missing
from kernel.errors import Problem

MAX_KEY = 512
#: The longest key a store holds, in bytes, whoever made it.
MAX_STORED_KEY = 1024
#: The most files `list_files` answers at once.
MAX_LIST = 10_000
#: What `get` reads at most unless told otherwise; `download` streams any size.
DEFAULT_GET_MAX = 32 * 1024 * 1024
DEFAULT_LINK_SECONDS = 5 * 60
MAX_LINK_SECONDS = 6 * 60 * 60
#: How long a signed upload has to start: its PUT may run on past it.
MAX_UPLOAD_LINK_SECONDS = 60 * 60
#: The longest file name a download carries.
MAX_FILENAME = 150
#: The most parts a store joins into one file.
MAX_PARTS = 10_000

_SEGMENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}")
_CONTENT_TYPE = re.compile(r"[a-z0-9][a-z0-9!#$&^_.+-]{0,126}/[a-z0-9][a-z0-9!#$&^_.+-]{0,126}")
_SUFFIX = re.compile(r"(?:\.[A-Za-z0-9]{1,10})?")
#: The codes a store answers with for a file that isn't there (a GET's and a HEAD's).
_MISSING = frozenset({"NoSuchKey", "404", "NotFound"})
#: The code a store answers with for parts it isn't keeping: joined, dropped or cleared.
_NO_PARTS = frozenset({"NoSuchUpload"})
#: The codes a store answers a read with once the file isn't the one asked for.
_CHANGED = frozenset({"PreconditionFailed", "412"})
#: Enough of a file's start to tell the inline formats apart.
_HEAD_BYTES = 16

#: The formats stored inline, each with a test of the bytes its files start with.
INLINE_IMAGES: dict[str, Callable[[bytes], bool]] = {
    "image/png": lambda head: head.startswith(b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": lambda head: head.startswith(b"\xff\xd8\xff"),
    "image/gif": lambda head: head[:6] in (b"GIF87a", b"GIF89a"),
    "image/webp": lambda head: head[:4] == b"RIFF" and head[8:12] == b"WEBP",
    "image/avif": lambda head: head[4:8] == b"ftyp" and head[8:12] in (b"avif", b"avis"),
}


class StorageNotConfigured(RuntimeError):
    """Storage, or its public bucket, is off: the message names what to set."""


class StorageError(RuntimeError):
    """The store refused or couldn't be reached. Says which, with the store's
    error code, and nothing of the key or the credentials."""


class CopyOnlyReads(Problem, StorageError):
    """A test copy was asked to write to the live site's bucket (decision 0168). A
    `Problem`, so a route that says nothing of it still answers in words."""

    def __init__(self) -> None:
        Problem.__init__(
            self,
            "kernel.copy_only_reads",
            409,
            "This is a test copy: it shows the live site's files, and can't add to them or "
            "change them. Give it buckets of its own to try an upload.",
        )


class FileTooLarge(ValueError):
    """A file over STORAGE_MAX_BYTES (put) or over `max_bytes` (get)."""


@dataclass(frozen=True)
class StoredFile:
    key: str
    size: int
    content_type: str
    inline: bool
    #: The download's name, as `put` or `signed_put` gave it; None for none.
    filename: str | None = None


@dataclass(frozen=True)
class Fetched:
    data: bytes
    content_type: str


@dataclass(frozen=True)
class SignedPut:
    """A browser's PUT of one file: the link, and the headers it must send
    (the browser sends the length itself)."""

    url: str
    headers: dict[str, str]


@dataclass(frozen=True)
class StoredPart:
    """One part of a file being sent in parts, as the store has it."""

    number: int
    size: int
    etag: str


@dataclass(frozen=True)
class ListedFile:
    """One file as `list_files` finds it. `etag` changes when the file does."""

    key: str
    size: int
    etag: str
    changed_at: datetime


def check_key(key: str) -> None:
    """Raises ValueError unless `key` is a storage key: 1 to 512 characters of
    `/`-separated segments, each 1 to 128 of letters, digits, `.`, `_` and `-`,
    not starting with `.` (so `.` and `..` can't appear)."""
    if not 1 <= len(key) <= MAX_KEY or not all(_SEGMENT.fullmatch(part) for part in key.split("/")):
        raise ValueError(
            "A storage key is 1 to 512 characters of /-separated segments, each 1 to 128 "
            "letters, digits, '.', '_' or '-', not starting with '.'."
        )


def _check_stored_key(key: str) -> None:
    """Raises ValueError for a key no bucket holds. Wider than `check_key`: a
    file put in a bucket by hand may be named anything."""
    if not 1 <= len(key.encode("utf-8", "surrogatepass")) <= MAX_STORED_KEY:
        raise ValueError(f"A stored file's key is 1 to {MAX_STORED_KEY} bytes.")


def unguessable_key(prefix: str, suffix: str = "") -> str:
    """`prefix` plus a random 192-bit segment and `suffix`, for a public file
    nobody should find without being given its address."""
    check_key(prefix)
    if not _SUFFIX.fullmatch(suffix):
        raise ValueError(
            "An unguessable key's suffix is blank, or a dot and 1 to 10 letters or digits (.png)."
        )
    key = f"{prefix}/{secrets.token_urlsafe(24)}{suffix}"
    check_key(key)
    return key


def _check_type(content_type: str) -> None:
    if not _CONTENT_TYPE.fullmatch(content_type):
        raise ValueError(
            "A file's content type is one lowercase type/subtype, such as image/png, with no parameters."
        )


def _clean_name(text: str) -> str:
    """`text` with control characters, line breaks, quotes, backslashes and
    slashes as spaces, and runs of space as one."""
    cleaned = "".join(
        (
            " "
            if character in '"\\/'
            or unicodedata.category(character)[0] == "C"
            or unicodedata.category(character) in ("Zl", "Zp")
            else character
        )
        for character in text
    )
    return " ".join(cleaned.split())


def _attachment(filename: str | None) -> str:
    """`attachment`, with the file name (RFC 6266) when there's a usable one:
    control characters, quotes and slashes become spaces, and an ASCII
    `filename` goes before the UTF-8 `filename*` for old clients. The ASCII
    form is cleaned again after it's made, since normalizing turns fullwidth
    quotes and backslashes (U+FF02, U+FF3C) into ones that would end or escape
    it."""
    if filename is None:
        return "attachment"
    name = _clean_name(filename)[:MAX_FILENAME].strip()
    if not name:
        return "attachment"
    fallback = _clean_name(
        unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    )
    return f"attachment; filename=\"{fallback or 'download'}\"; filename*=UTF-8''{quote(name, safe='')}"


_NAMED = re.compile(r"filename\*=UTF-8''([^;\s]+)")


def _named(disposition: str) -> str | None:
    """The file name `_attachment` wrote into a Content-Disposition, or None."""
    found = _NAMED.search(disposition)
    return unquote(found[1]) or None if found else None


def _source(data: bytes | BinaryIO) -> tuple[BinaryIO, int, bytes]:
    """The file to send, its size from where it stands, and its first bytes."""
    if isinstance(data, bytes | bytearray | memoryview):
        raw = bytes(data)
        return io.BytesIO(raw), len(raw), raw[:_HEAD_BYTES]
    if not data.seekable():
        raise ValueError(
            "A file put in storage is bytes or a binary file that can seek, so its size is known first."
        )
    start = data.tell()
    end = data.seek(0, io.SEEK_END)
    data.seek(start)
    head = data.read(_HEAD_BYTES)
    data.seek(start)
    return data, end - start, head


def _endpoint(url: str) -> str:
    """Scheme, host and port only: a bucket path pasted onto R2's endpoint
    would otherwise be doubled into every request (Basefra.me's lesson)."""
    parts = urlsplit(url.strip())
    return f"{parts.scheme}://{parts.netloc}"


@lru_cache(maxsize=4)
def _client(endpoint: str, region: str, key_id: str, secret: str) -> Any:
    """The store's client, made once per set of credentials. Its own session,
    so boto3's shared default is never touched from two threads."""
    return boto3.session.Session().client(
        "s3",
        endpoint_url=endpoint,
        region_name=region,
        aws_access_key_id=key_id,
        aws_secret_access_key=secret,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=5,
            read_timeout=60,
            retries={"total_max_attempts": 3, "mode": "standard"},  # three tries in all
            # boto3 1.36+ sends checksum headers R2 has refused; send them only
            # when an operation requires them.
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def _configured(public: bool) -> tuple[Any, str, int]:
    """The client, the bucket for `public`, and STORAGE_MAX_BYTES."""
    config = get_config()
    missing = storage_missing(config)
    if missing:
        raise StorageNotConfigured(f"Storage is off: set {', '.join(missing)} (kernel.storage).")
    bucket = (config.storage_public_bucket if public else config.storage_bucket).strip()
    if not bucket:
        raise StorageNotConfigured(
            "The public bucket is off: set STORAGE_PUBLIC_BUCKET and STORAGE_PUBLIC_URL."
        )
    client = _client(
        _endpoint(config.storage_endpoint_url),
        config.storage_region.strip() or "auto",
        config.storage_access_key_id.strip(),
        config.storage_secret_access_key.get_secret_value().strip(),
    )
    return client, bucket, config.storage_max_bytes


def _writing(public: bool) -> tuple[Any, str, int]:
    """`_configured`, for a call that stores something. `CopyOnlyReads` on a test
    copy whose bucket is the live site's."""
    found = _configured(public)
    if _live_sites(found[1]):
        raise CopyOnlyReads
    return found


def _live_sites(bucket: str) -> bool:
    """Whether `bucket` is another site's, which this one is a test copy of."""
    if copies.quiet() and copies.known() is None:
        raise StorageError("The database hasn't said whether this is a test copy: nothing changed.")
    return copies.holds(get_config().storage_endpoint_url, bucket)


def _code(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code") or "unknown")


async def _call[T](action: str, function: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """`function` on a worker thread, its store failures as StorageError."""
    try:
        return await asyncio.to_thread(function, *args, **kwargs)
    except ClientError as error:
        raise StorageError(f"The store refused to {action}: {_code(error)}.") from error
    except (BotoCoreError, Boto3Error) as error:
        cause = error.__cause__ or error.__context__
        if isinstance(cause, ClientError):
            raise StorageError(f"The store refused to {action}: {_code(cause)}.") from error
        raise StorageError(
            f"Couldn't reach the store to {action} ({type(error).__name__})."
        ) from error


async def put(
    key: str,
    data: bytes | BinaryIO,
    *,
    content_type: str,
    public: bool = False,
    filename: str | None = None,
) -> StoredFile:
    """Stores `data` at `key`, replacing what was there. A file object is read
    from where it stands, in parts when it's big. `filename` names the
    download; an inline image ignores it."""
    check_key(key)
    _check_type(content_type)
    disposition = _attachment(filename)
    body, size, head = _source(data)
    inline = content_type in INLINE_IMAGES
    if inline and not INLINE_IMAGES[content_type](head):
        raise ValueError(
            f"The bytes aren't {content_type}: a file stored inline must be what it says."
        )
    client, bucket, max_bytes = _writing(public)
    if size > max_bytes:
        raise FileTooLarge(f"The file is {size} bytes; STORAGE_MAX_BYTES allows {max_bytes}.")
    extra = {"ContentType": content_type, "ContentDisposition": "inline" if inline else disposition}
    await _call("store a file", client.upload_fileobj, body, bucket, key, ExtraArgs=extra)
    return StoredFile(key, size, content_type, inline)


async def get(
    key: str, *, public: bool = False, max_bytes: int = DEFAULT_GET_MAX
) -> Fetched | None:
    """The file at `key`, or None if there's none. Refuses a file over
    `max_bytes` before reading it: use `download` for big files."""
    check_key(key)
    if max_bytes < 1:
        raise ValueError("get's max_bytes is at least 1.")
    client, bucket, _ = _configured(public)

    def fetch() -> Fetched | None:
        try:
            answer = client.get_object(Bucket=bucket, Key=key)
        except ClientError as error:
            if _code(error) in _MISSING:
                return None
            raise
        body = answer["Body"]
        try:
            if int(answer.get("ContentLength") or 0) > max_bytes:
                raise FileTooLarge(
                    f"The file is over get's max_bytes ({max_bytes}): use storage.download."
                )
            return Fetched(
                body.read(), str(answer.get("ContentType") or "application/octet-stream")
            )
        finally:
            body.close()

    return await _call("read a file", fetch)


async def download(key: str, into: BinaryIO, *, public: bool = False) -> bool:
    """Streams the file at `key` into `into`; False if there's none. After a
    StorageError, `into` may hold part of the file: discard it."""
    check_key(key)
    client, bucket, _ = _configured(public)

    def fetch() -> bool:
        try:
            client.download_fileobj(bucket, key, into)
        except ClientError as error:
            if _code(error) in _MISSING:
                return False
            raise
        return True

    return await _call("read a file", fetch)


async def delete(key: str, *, public: bool = False) -> None:
    """Removes the file at `key`. No error if it's already gone. On a test copy the
    live site's file stays, and the copy has let go of it all the same."""
    check_key(key)
    client, bucket, _ = _configured(public)
    if _live_sites(bucket):
        return
    await _call("delete a file", client.delete_object, Bucket=bucket, Key=key)


async def signed_url(
    key: str, *, expires_in: int = DEFAULT_LINK_SECONDS, filename: str | None = None
) -> str:
    """A link to the private file at `key` that works for `expires_in`
    seconds (1 to 6 hours) and always downloads: the signature covers the
    `attachment` header, so whoever holds the link can't strip it. Signing
    is local; it doesn't check that the file exists."""
    check_key(key)
    if not 1 <= expires_in <= MAX_LINK_SECONDS:
        raise ValueError(f"A signed link's expires_in is 1 to {MAX_LINK_SECONDS} seconds.")
    disposition = _attachment(filename)
    client, bucket, _ = _configured(public=False)
    url = client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key, "ResponseContentDisposition": disposition},
        ExpiresIn=expires_in,
    )
    return str(url)


async def signed_put(
    key: str,
    *,
    content_type: str,
    size: int,
    public: bool = False,
    filename: str | None = None,
    expires_in: int = DEFAULT_LINK_SECONDS,
) -> SignedPut:
    """A link a browser PUTs one file of `size` bytes to, at `key`, within
    `expires_in` seconds (1 to an hour). The signature covers its type, its
    length and `attachment`: a file whose bytes nobody has checked is never
    stored inline, even an image's type (SPEC 15). Signing is local. Refuses
    a file over STORAGE_MAX_BYTES (FileTooLarge)."""
    check_key(key)
    _check_type(content_type)
    if size < 1:
        raise ValueError("A signed upload's size is at least 1 byte.")
    if not 1 <= expires_in <= MAX_UPLOAD_LINK_SECONDS:
        raise ValueError(f"A signed upload's expires_in is 1 to {MAX_UPLOAD_LINK_SECONDS} seconds.")
    disposition = _attachment(filename)
    client, bucket, max_bytes = _writing(public)
    if size > max_bytes:
        raise FileTooLarge(f"The file is {size} bytes; STORAGE_MAX_BYTES allows {max_bytes}.")
    url = client.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": bucket,
            "Key": key,
            "ContentType": content_type,
            "ContentLength": size,
            "ContentDisposition": disposition,
        },
        ExpiresIn=expires_in,
    )
    return SignedPut(str(url), {"Content-Type": content_type, "Content-Disposition": disposition})


async def begin_parts(
    key: str, *, content_type: str, public: bool = False, filename: str | None = None
) -> str:
    """A file for `key` begun in parts: the store's id for it. Nothing is at
    `key` until `join_parts`. Its type and download header are fixed here, and
    it's `attachment` always, as `signed_put`'s is (SPEC 15)."""
    check_key(key)
    _check_type(content_type)
    disposition = _attachment(filename)
    client, bucket, _ = _writing(public)
    answer = await _call(
        "begin a file in parts",
        client.create_multipart_upload,
        Bucket=bucket,
        Key=key,
        ContentType=content_type,
        ContentDisposition=disposition,
    )
    return str(answer["UploadId"])


async def signed_part(
    key: str,
    parts_id: str,
    number: int,
    *,
    size: int,
    public: bool = False,
    expires_in: int = DEFAULT_LINK_SECONDS,
) -> str:
    """A link a browser PUTs part `number` (1 to 10,000) to, `size` bytes
    exactly, within `expires_in` seconds (1 to an hour). Sent again, a part
    replaces itself. Once the parts are joined or dropped the link leads
    nowhere. Signing is local."""
    check_key(key)
    if not 1 <= number <= MAX_PARTS:
        raise ValueError(f"A part's number is 1 to {MAX_PARTS}.")
    if size < 1:
        raise ValueError("A part's size is at least 1 byte.")
    if not 1 <= expires_in <= MAX_UPLOAD_LINK_SECONDS:
        raise ValueError(f"A signed part's expires_in is 1 to {MAX_UPLOAD_LINK_SECONDS} seconds.")
    client, bucket, _ = _writing(public)
    url = client.generate_presigned_url(
        "upload_part",
        Params={
            "Bucket": bucket,
            "Key": key,
            "UploadId": parts_id,
            "PartNumber": number,
            "ContentLength": size,
        },
        ExpiresIn=expires_in,
    )
    return str(url)


async def list_parts(
    key: str, parts_id: str, *, public: bool = False, page: int = 1000
) -> list[StoredPart] | None:
    """The parts the store has for a file begun in parts, in order; None once
    it keeps none under that id: joined, dropped, or cleared by the bucket's
    own rule."""
    check_key(key)
    client, bucket, _ = _configured(public)

    def read() -> list[StoredPart] | None:
        found: list[StoredPart] = []
        after = 0
        while True:
            try:
                answer = client.list_parts(
                    Bucket=bucket,
                    Key=key,
                    UploadId=parts_id,
                    MaxParts=page,
                    PartNumberMarker=after,
                )
            except ClientError as error:
                if _code(error) in _NO_PARTS:
                    return None
                raise
            parts = [
                StoredPart(int(part["PartNumber"]), int(part["Size"]), str(part["ETag"]))
                for part in answer.get("Parts", [])
            ]
            found.extend(parts)
            if not answer.get("IsTruncated") or not parts:
                return found
            after = parts[-1].number

    return await _call("list a file's parts", read)


async def join_parts(
    key: str, parts_id: str, parts: list[StoredPart], *, public: bool = False
) -> None:
    """The parts made one file at `key`, on the store's side, all at once: a
    reader sees the whole file or nothing."""
    check_key(key)
    client, bucket, _ = _writing(public)
    await _call(
        "join a file's parts",
        client.complete_multipart_upload,
        Bucket=bucket,
        Key=key,
        UploadId=parts_id,
        MultipartUpload={
            "Parts": [{"PartNumber": part.number, "ETag": part.etag} for part in parts]
        },
    )


async def drop_parts(key: str, parts_id: str, *, public: bool = False) -> None:
    """The parts gone, and the file never made. No error when there are none,
    and a file already joined stays. On a test copy, nothing of the live site's."""
    check_key(key)
    client, bucket, _ = _configured(public)
    if _live_sites(bucket):
        return

    def drop() -> None:
        try:
            client.abort_multipart_upload(Bucket=bucket, Key=key, UploadId=parts_id)
        except ClientError as error:
            if _code(error) not in _NO_PARTS:
                raise

    await _call("drop a file's parts", drop)


async def copy(source: str, key: str, *, public: bool = False) -> None:
    """The file at `source` copied to `key` in the same bucket, its type and
    download header with it, on the store's side: nothing passes through the
    app. A copy is what `source` held when it was made."""
    check_key(source)
    check_key(key)
    client, bucket, _ = _writing(public)
    await _call(
        "copy a file",
        client.copy_object,
        Bucket=bucket,
        Key=key,
        CopySource={"Bucket": bucket, "Key": source},
        MetadataDirective="COPY",
    )


async def head(key: str, *, public: bool = False) -> StoredFile | None:
    """What is stored at `key`: its size, type and whether it's inline; None
    if there's nothing. Any key `list_files` answers."""
    _check_stored_key(key)
    client, bucket, _ = _configured(public)

    def read() -> StoredFile | None:
        try:
            answer = client.head_object(Bucket=bucket, Key=key)
        except ClientError as error:
            if _code(error) in _MISSING:
                return None
            raise
        disposition = str(answer.get("ContentDisposition") or "")
        return StoredFile(
            key,
            int(answer.get("ContentLength") or 0),
            str(answer.get("ContentType") or "application/octet-stream"),
            disposition == "inline",
            _named(disposition),
        )

    return await _call("read a file's details", read)


async def peek(key: str, n: int, *, public: bool = False) -> bytes | None:
    """The first `n` bytes at `key` (all of a shorter file, none of an empty
    one); None if there's nothing. For telling a format from what a browser
    uploaded."""
    check_key(key)
    if n < 1:
        raise ValueError("peek reads at least 1 byte.")
    client, bucket, _ = _configured(public)

    def read() -> bytes | None:
        try:
            answer = client.get_object(Bucket=bucket, Key=key, Range=f"bytes=0-{n - 1}")
        except ClientError as error:
            if _code(error) in _MISSING:
                return None
            if _code(error) == "InvalidRange":
                return b""  # a range on an empty file (CodeRabbit on #178)
            raise
        body = answer["Body"]
        try:
            return bytes(body.read(n))
        finally:
            body.close()

    return await _call("read a file", read)


async def list_files(
    *, after: str | None = None, limit: int = 1000, public: bool = False
) -> list[ListedFile]:
    """The bucket's files whose keys come after `after` (from the first if
    None), in the store's order, `limit` (1 to 10,000) at most. Fewer than
    `limit` is the end; else ask again after the last one's key. Every file is
    in it, the ones put there by hand too; a file still being sent in parts
    isn't, as it isn't a file yet."""
    if not 1 <= limit <= MAX_LIST:
        raise ValueError(f"list_files's limit is 1 to {MAX_LIST}.")
    if after is not None:
        _check_stored_key(after)
    client, bucket, _ = _configured(public)

    def read() -> list[ListedFile]:
        found: list[ListedFile] = []
        start = after
        while len(found) < limit:
            asked: dict[str, Any] = {"Bucket": bucket, "MaxKeys": min(1000, limit - len(found))}
            if start is not None:
                asked["StartAfter"] = start
            answer = client.list_objects_v2(**asked)
            page = [
                ListedFile(
                    str(item["Key"]), int(item["Size"]), str(item["ETag"]), item["LastModified"]
                )
                for item in answer.get("Contents", [])
            ]
            found.extend(page)
            if not answer.get("IsTruncated") or not page:
                break
            start = page[-1].key
        return found

    return await _call("list the files", read)


async def read_range(
    key: str, start: int, length: int, *, public: bool = False, etag: str | None = None
) -> bytes | None:
    """`length` bytes of the file at `key` from byte `start` (0 is the first):
    fewer at its end, none past it. None if there's nothing at `key`, or, with
    `etag`, if what's there is another file by now, so one read in pieces is
    never half of each. Any key `list_files` answers."""
    _check_stored_key(key)
    if start < 0 or length < 1:
        raise ValueError("read_range's start is 0 or more, and its length at least 1.")
    client, bucket, _ = _configured(public)
    asked: dict[str, Any] = {
        "Bucket": bucket,
        "Key": key,
        "Range": f"bytes={start}-{start + length - 1}",
    }
    if etag is not None:
        asked["IfMatch"] = etag

    def read() -> bytes | None:
        try:
            answer = client.get_object(**asked)
        except ClientError as error:
            if _code(error) in _MISSING | _CHANGED:
                return None
            if _code(error) == "InvalidRange":
                return b""  # past the end, or a file with nothing in it
            raise
        body = answer["Body"]
        try:
            return bytes(body.read(length))
        finally:
            body.close()

    return await _call("read a file", read)


async def put_back(file: StoredFile, data: BinaryIO, *, public: bool = False) -> None:
    """Stores `data` at `file.key` with the type and download header `head`
    said it had: how a copy of the site's files goes back (decision 0126), and
    nothing else. Unlike `put` it takes any key `list_files` answers and a file
    over STORAGE_MAX_BYTES, since the site already held it. An inline type
    whose bytes don't match is stored as a download, never inline (SPEC 15)."""
    _check_stored_key(file.key)
    body, _, head = _source(data)
    test = INLINE_IMAGES.get(file.content_type)
    inline = file.inline and test is not None and test(head)
    client, bucket, _ = _writing(public)
    extra = {
        "ContentType": file.content_type,
        "ContentDisposition": "inline" if inline else _attachment(file.filename),
    }
    await _call("put a file back", client.upload_fileobj, body, bucket, file.key, ExtraArgs=extra)


def public_url(key: str) -> str:
    """The address anyone can fetch the public file at `key` from."""
    check_key(key)
    base = get_config().storage_public_url.strip().rstrip("/")
    if not base:
        raise StorageNotConfigured(
            "Public links are off: set STORAGE_PUBLIC_BUCKET and STORAGE_PUBLIC_URL."
        )
    return f"{base}/{quote(key, safe='/')}"
