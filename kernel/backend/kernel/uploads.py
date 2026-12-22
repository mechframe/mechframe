"""Uploads straight to the bucket (decision 0080, amending 0054; contract
`dev plans/contracts/video-and-players.md` §2 A; in parts, decision 0115 and
`dev plans/contracts/uploads-in-parts.md`; SPEC.md sections 6, 10 and 15).

A file too big to pass through the app, such as a 500 MB video, goes from the
browser to the bucket in one signed PUT, and the app only checks what landed:

    ticket = await uploads.begin(db, module="media", key=..., content_type="video/mp4",
                                 size=n, max_bytes=500 * MB, public=True, filename=..., by=user.id)
    # the browser PUTs the file to ticket.url with ticket.headers
    landed = await uploads.finish(db, ticket.id, module="media", by=user.id, looks_like=is_mp4)

- **A ticket** is one file for one key in one bucket, for one person of one
  module. Its link's signature fixes the file's type, length and download
  header; the browser has `LINK_SECONDS` to start the PUT, and the ticket
  holds for `TICKET_HOURS`.
- **The PUT lands on the ticket's own key** (`holding_key`), never the
  module's: the link works until it runs out, finished or not, so what it
  sends after the check must never reach the file the module serves (Codex
  on #178).
- **In parts.** A module that calls `begin(..., parts=True)` gets a big file,
  one over `PART_BYTES`, in parts instead: `ticket.parts` says how many and
  how big, `ticket.url` is None, and `part_links` signs a few at a time, again
  for each retry, so a line that drops costs one part and a slow one never
  outlives its link. The parts are joined at the module's own key by `finish`,
  with no copy: nothing is there until then, and once they're joined no part's
  link leads anywhere. Without `parts`, every file is one PUT, as before.
- **`finish`** copies what landed to the module's key on the store's side and
  checks the copy: a size or type that differs from the ticket's, or a start
  `looks_like` refuses, deletes both at once. It spends the ticket in the
  caller's transaction and answers the key, which is the module's from then on.
  It leaves the ticket's own key alone, so a finish whose transaction rolls
  back can be finished again (Codex on #178).
- **`cancel`** deletes what landed, parts included, and a copy a finish rolled
  back left at the module's key, and spends the ticket.
- **`kernel.prune_uploads`**, hourly, deletes each ticket once its day is
  out, spent or not, and what its own key holds: a PUT may start in its
  link's last second and land long after (Codex on #178), so a ticket is kept
  that long. A ticket that runs out unspent never had a finish that
  committed, so a copy at the module's key, from a finish rolled back, goes
  too: `begin` takes only a key that holds nothing. Parts nobody joined go
  with their ticket. While storage is off it waits.
- **No route of the kernel's:** each module answers through its own routes,
  under its own permission. Its keys start with its id.
- A caller's mistake (another module's key, a limit past `MAX_DIRECT_BYTES`,
  a size under a byte) is a ValueError; what the person can fix is a Problem.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, jobs, storage
from kernel.config import get_config, storage_missing
from kernel.errors import Problem
from kernel.models import Upload

log = logging.getLogger(__name__)

#: How long the browser has to start its PUT; a long one may run on past it.
LINK_SECONDS = 15 * 60
#: How long a ticket holds before the prune takes it and its file.
TICKET_HOURS = 24
#: The most any module may let one file be.
MAX_DIRECT_BYTES = 2 * 1024**3
#: How much of a landed file `looks_like` is shown.
PEEK_BYTES = 4096
#: The size of each part but the last, and the most that goes in one PUT when a
#: module takes parts. R2 wants them equal, and 5 MiB or more.
PART_BYTES = 16 * 1024**2
#: The most parts `part_links` signs at a time.
MAX_LINKS = 8


def holding_key(module: str, ticket_id: uuid.UUID) -> str:
    """Where a ticket's PUT lands: under the module's id, never a key it serves."""
    return f"{module}/uploads/{ticket_id}"


@dataclass(frozen=True)
class Parts:
    """How a file goes in parts: each `size` bytes but the last, `count` in all."""

    size: int
    count: int


@dataclass(frozen=True)
class PartLink:
    """Where one part is PUT, with no headers of its own."""

    number: int
    url: str


@dataclass(frozen=True)
class Ticket:
    """What the browser needs to send one file: `url` to PUT to, with
    `headers`, before `expires_at`; or, for a file that goes in `parts`, no
    `url`: `uploads.part_links` answers each part's."""

    id: uuid.UUID
    url: str | None
    headers: dict[str, str]
    expires_at: datetime
    parts: Parts | None = None


@dataclass(frozen=True)
class Landed:
    """A finished upload: the module's file from now on."""

    key: str
    size: int
    content_type: str
    public: bool
    #: The file's name, as `begin` was given it; None for none.
    filename: str | None = None


def _storage_off() -> Problem:
    return Problem(
        "kernel.storage_off", 503, "This site can't keep files yet, so it can't take an upload."
    )


def _too_large(limit: int) -> Problem:
    return Problem(
        "kernel.upload_too_large",
        413,
        f"The file is over {limit:,} bytes, the most this upload takes.",
        extra={"max_bytes": limit},
    )


def _not_found() -> Problem:
    return Problem("kernel.upload_not_found", 404, "There's no such upload, or it has run out.")


async def begin(
    db: AsyncSession,
    *,
    module: str,
    key: str,
    content_type: str,
    size: int,
    max_bytes: int,
    public: bool,
    filename: str | None,
    by: uuid.UUID,
    parts: bool = False,
) -> Ticket:
    """A ticket for one file of `size` bytes for `key`, `module`'s own. With
    `parts`, a file over PART_BYTES goes in parts. 413
    `kernel.upload_too_large` past `max_bytes` or STORAGE_MAX_BYTES; 503
    `kernel.storage_off` while storage, or the public bucket for `public`, is off."""
    storage.check_key(key)
    if not key.startswith(f"{module}/"):
        raise ValueError(f"An upload's key starts with its module's own id, {module}/.")
    if not 1 <= max_bytes <= MAX_DIRECT_BYTES:
        raise ValueError(f"An upload's max_bytes is 1 to {MAX_DIRECT_BYTES}.")
    if size < 1:
        raise ValueError("An upload's size is at least 1 byte.")
    config = get_config()
    if storage_missing(config) or (public and not config.storage_public_bucket.strip()):
        raise _storage_off()
    limit = min(max_bytes, config.storage_max_bytes)
    if size > limit:
        raise _too_large(limit)
    try:
        taken = await storage.head(key, public=public)
    except storage.StorageNotConfigured as error:
        raise _storage_off() from error
    if taken is not None:
        # The prune deletes an unspent ticket's key: it must never be a file the module keeps.
        raise ValueError(f"An upload's key holds nothing yet: {key} is taken.")
    now = clock.now()
    row = Upload(
        id=uuid.uuid4(),
        module=module,
        key=key,
        content_type=content_type,
        size=size,
        public=public,
        uploaded_by=by,
        created_at=now,
        expires_at=now + timedelta(hours=TICKET_HOURS),
    )
    db.add(row)
    # Before the store is asked for anything, so a row that can't be kept begins no parts there.
    await db.flush()
    try:
        if parts and size > PART_BYTES:
            # Rolled back after this, the store is left an upload with no parts, which holds no
            # bytes: a part's link is signed only for a ticket that was kept.
            row.parts_id = await storage.begin_parts(
                key, content_type=content_type, public=public, filename=filename
            )
            row.part_size = PART_BYTES
            await db.flush()
            return Ticket(row.id, None, {}, row.expires_at, _parts(row))
        signed = await storage.signed_put(
            holding_key(module, row.id),
            content_type=content_type,
            size=size,
            public=public,
            filename=filename,
            expires_in=LINK_SECONDS,
        )
    except storage.StorageNotConfigured as error:
        raise _storage_off() from error
    return Ticket(row.id, signed.url, signed.headers, row.expires_at)


def _parts(row: Upload) -> Parts | None:
    """How the ticket's file goes in parts; None for one PUT."""
    if row.parts_id is None or row.part_size is None:
        return None
    return Parts(row.part_size, -(-row.size // row.part_size))


def _part_bytes(row: Upload, parts: Parts, number: int) -> int:
    """How many bytes part `number` is: the last is what's left."""
    return parts.size if number < parts.count else row.size - parts.size * (parts.count - 1)


async def _held(
    db: AsyncSession, ticket_id: uuid.UUID, module: str, by: uuid.UUID, *, lock: bool = True
) -> Upload:
    """The ticket, locked unless told not to, while it's this person's and this
    module's, not spent, and still holds."""
    asked = select(Upload).where(
        Upload.id == ticket_id,
        Upload.module == module,
        Upload.uploaded_by == by,
        Upload.finished_at.is_(None),
        Upload.expires_at > clock.now(),
    )
    row = await db.scalar(asked.with_for_update() if lock else asked)
    if row is None:
        raise _not_found()
    return row


async def part_links(
    db: AsyncSession,
    ticket_id: uuid.UUID,
    *,
    module: str,
    by: uuid.UUID,
    numbers: Sequence[int],
) -> list[PartLink]:
    """A link for each of the ticket's parts in `numbers`, 1 to MAX_LINKS of
    them, each for that part's exact length and for LINK_SECONDS: asked for
    again on each retry. 404 `kernel.upload_not_found` as `finish`; 422
    `kernel.upload_part` for a number the file doesn't have, one asked for
    twice, or a file that goes in one PUT."""
    row = await _held(db, ticket_id, module, by, lock=False)
    parts = _parts(row)
    if (
        parts is None
        or row.parts_id is None
        or not 1 <= len(numbers) <= MAX_LINKS
        or len(set(numbers)) != len(numbers)
        or not all(1 <= number <= parts.count for number in numbers)
    ):
        raise Problem("kernel.upload_part", 422, "That isn't a part of this upload.")
    try:
        return [
            PartLink(
                number,
                await storage.signed_part(
                    row.key,
                    row.parts_id,
                    number,
                    size=_part_bytes(row, parts, number),
                    public=row.public,
                    expires_in=LINK_SECONDS,
                ),
            )
            for number in numbers
        ]
    except storage.StorageNotConfigured as error:
        raise _storage_off() from error


async def key_of(
    db: AsyncSession, ticket_id: uuid.UUID, *, module: str, by: uuid.UUID
) -> str | None:
    """The key the ticket is for, when it's this person's and this module's, or
    None (decision 0105): what a module asks before it cancels a ticket begun
    for one thing of its own. A spent or an expired ticket still answers;
    `finish` and `cancel` are what refuse one."""
    found: str | None = await db.scalar(
        select(Upload.key).where(
            Upload.id == ticket_id, Upload.module == module, Upload.uploaded_by == by
        )
    )
    return found


def _missing(numbers: list[int] | None = None) -> Problem:
    return Problem(
        "kernel.upload_missing",
        409,
        "The file hasn't arrived yet: send it, then try again.",
        extra={"missing": numbers} if numbers else None,
    )


async def _join(row: Upload, parts: Parts, parts_id: str) -> None:
    """The ticket's parts joined at the module's key, unless they already are:
    by a finish that rolled back, or by a join whose answer never came."""
    stored = await storage.list_parts(row.key, parts_id, public=row.public)
    if stored is None:
        if await storage.head(row.key, public=row.public) is None:
            raise _not_found()  # cleared by the bucket's own rule: sending more can't help
        return
    # The signature fixes a part's length; one that differs all the same isn't the part.
    good = [part for part in stored if part.number <= parts.count]
    good = [part for part in good if part.size == _part_bytes(row, parts, part.number)]
    here = {part.number for part in good}
    missing = [number for number in range(1, parts.count + 1) if number not in here]
    if missing:
        raise _missing(missing)
    try:
        await storage.join_parts(row.key, parts_id, good, public=row.public)
    except storage.StorageError:
        # Joined all the same only if the parts are gone and the file is there: a file there
        # while they wait isn't theirs.
        if (
            await storage.list_parts(row.key, parts_id, public=row.public) is not None
            or await storage.head(row.key, public=row.public) is None
        ):
            raise


async def finish(
    db: AsyncSession,
    ticket_id: uuid.UUID,
    *,
    module: str,
    by: uuid.UUID,
    looks_like: Callable[[bytes], bool],
) -> Landed:
    """What landed for the ticket, copied to its key, or its parts joined
    there, and checked: the ticket is spent in `db`'s transaction. 404
    `kernel.upload_not_found` for another person's, another module's, a spent
    or an expired ticket, and for parts the bucket cleared; 409
    `kernel.upload_missing` while nothing has landed, with the numbers of the
    parts that haven't in `missing`; 422 `kernel.upload_mismatch`, every copy
    deleted, for a size or type that differs or a start `looks_like` refuses."""
    row = await _held(db, ticket_id, module, by)
    held = holding_key(row.module, row.id)
    parts = _parts(row)
    try:
        if parts is not None and row.parts_id is not None:
            await _join(row, parts, row.parts_id)
        elif await storage.head(held, public=row.public) is None:
            raise _missing()
        else:
            # The copy is what the checks read: a PUT sent meanwhile changes only the ticket's
            # own key. That key is the prune's, after the commit or not, so a finish rolled
            # back can run again.
            await storage.copy(held, row.key, public=row.public)
    except storage.StorageNotConfigured as error:
        raise _storage_off() from error
    found = await storage.head(row.key, public=row.public)
    start = await storage.peek(row.key, PEEK_BYTES, public=row.public) or b""
    row.finished_at = clock.now()
    if (
        found is None
        or found.size != row.size
        or found.content_type != row.content_type
        or not looks_like(start)
    ):
        await storage.delete(row.key, public=row.public)
        await storage.delete(held, public=row.public)
        raise Problem(
            "kernel.upload_mismatch",
            422,
            "What arrived isn't the file this upload was for, so it was deleted.",
        )
    await db.flush()
    return Landed(row.key, row.size, row.content_type, row.public, found.filename)


async def cancel(db: AsyncSession, ticket_id: uuid.UUID, *, module: str, by: uuid.UUID) -> None:
    """What landed for the ticket, if anything, gone, with a copy a finish rolled
    back left at its key, and the ticket spent: it stays for the prune, as its
    link may still be used. The ticket was never spent and `begin` took an
    empty key, so that copy is nobody's (Codex on #178). 404
    `kernel.upload_not_found` as `finish`."""
    row = await _held(db, ticket_id, module, by)
    try:
        await _clear(row)
        await storage.delete(row.key, public=row.public)
    except storage.StorageNotConfigured as error:
        raise _storage_off() from error
    row.finished_at = clock.now()
    await db.flush()


async def _clear(row: Upload) -> None:
    """What the ticket holds of its own, gone: the file of its one PUT, or the
    parts nobody joined. Never the module's key."""
    if row.parts_id is not None:
        await storage.drop_parts(row.key, row.parts_id, public=row.public)
    else:
        await storage.delete(holding_key(row.module, row.id), public=row.public)


def _done() -> ColumnElement[bool]:
    """A ticket whose day is out: no PUT it signed can still be landing."""
    return Upload.expires_at <= clock.now()


async def _prune(ctx: jobs.Context) -> None:
    """Deletes each ticket whose day is out, and what its own key holds, one
    to a transaction, each locked and checked again so a `finish` holding it
    wins. An unspent ticket's copy at the module's key, from a
    finish rolled back, goes too; a spent one's is the module's and stays.
    While storage is off it deletes nothing: the ticket is what finds the
    file once storage is back."""
    if storage_missing(get_config()):
        log.warning("Storage is off: the expired uploads wait for it to be back.")
        return
    async with ctx.sessions() as db:
        gone = list((await db.scalars(select(Upload.id).where(_done()))).all())
    for ticket_id in gone:
        async with ctx.sessions() as db:
            row = await db.scalar(
                select(Upload).where(Upload.id == ticket_id, _done()).with_for_update()
            )
            if row is None:
                continue
            try:
                await _clear(row)
                if row.finished_at is None:
                    await storage.delete(row.key, public=row.public)
            except storage.StorageNotConfigured:
                continue  # its bucket is off: it waits, as above
            await db.execute(delete(Upload).where(Upload.id == ticket_id))
            await db.commit()


PRUNE = jobs.scheduled("41 * * * *", "kernel.prune_uploads")(_prune)
