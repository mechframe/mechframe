"""download-codes' service (`dev plans/contracts/download-codes.md` §4, decision 0163).

**Opening.** A code is looked up by its hash, under its row's lock, so two people who open
the last place of one at once never both get it. Opening makes a claim, and `downloads`
grants its files from the source `download-codes.claim:<id>` (`downloads.public`). A code
of one's own is its own key: typed again, on any device, it opens the same claim. A shared
one gives the browser a key to come back with, and an account needs none.

**Its files** are the batch's as they stand: one added after it was printed is given to
whoever opens the code again, and one taken off stays with those who have it.

**Nothing says a code out loud:** not a log line, an audit row, or an address a server
sees. It's sent in a body, and in a QR code's link it's after the `#`.
"""

from __future__ import annotations

import csv
import io
import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any, Final

import sqlalchemy as sa
from downloads import public as downloads
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from download_codes import cards, codes
from download_codes.models import MAX_CODES, Batch, Claim, Code
from download_codes.schemas import BatchChange, BatchFields, BatchNew
from kernel import Problem, audit, clock, crypto, refs, server_copy

MANAGE: Final = "download-codes.batch.manage"
PATH: Final = "/code"
PAGE: Final = "/admin/download-codes"
PAGE_SIZE: Final = 30


def source_of(claim: uuid.UUID) -> str:
    """How downloads knows what a claim was given."""
    return f"download-codes.claim:{claim}"


def link_of(site: str, code: str) -> str:
    return f"{site}{PATH}#{code}"


# --- anyone's ---------------------------------------------------------------------------------


def _not_found() -> Problem:
    return Problem(
        "download-codes.not_found",
        404,
        "That isn't one of our codes. Check each letter and number against the card.",
    )


def _state(batch: Batch, count: int, opened: int, now: datetime) -> str:
    if batch.stopped:
        return "stopped"
    if batch.ends_at is not None and batch.ends_at <= now:
        return "ended"
    return "used" if opened >= count else "on"


async def _code(db: AsyncSession, typed: str) -> tuple[str, Code, Batch]:
    """The code somebody typed, locked until the transaction ends."""
    value = codes.read(typed)
    if value is None:
        raise _not_found()
    code = await db.scalar(select(Code).where(Code.digest == codes.digest(value)).with_for_update())
    if code is None:
        raise _not_found()
    batch = await db.get_one(Batch, code.batch_id)
    return value, code, batch


async def _claim(
    db: AsyncSession, code: Code, batch: Batch, *, key: str | None, user_id: uuid.UUID | None
) -> Claim | None:
    """What this person opened with it before, if they did."""
    theirs = select(Claim).where(Claim.code_id == code.id)
    if not batch.shared:
        return await db.scalar(theirs)
    if user_id is not None:
        own = await db.scalar(theirs.where(Claim.user_id == user_id).order_by(Claim.opened_at))
        if own is not None:
            return own
    if not key:
        return None
    kept = await db.scalar(theirs.where(Claim.key_digest == codes.digest(key)))
    # Another account's, on a computer two people use: this one takes a place of its own.
    if kept is not None and user_id is not None and kept.user_id not in (None, user_id):
        return None
    return kept


def _new_claim(
    db: AsyncSession, code: Code, batch: Batch, user_id: uuid.UUID | None
) -> tuple[Claim, str | None]:
    """A place taken, and the key a shared code's browser keeps: 410 once the codes were
    stopped or their last day went by, 409 when every place is taken."""
    now = clock.now()
    state = _state(batch, code.places, code.taken, now)
    if state == "stopped":
        raise Problem(
            "download-codes.stopped",
            410,
            "This code was stopped, so it doesn't open any more. Ask whoever gave it to you.",
        )
    if state == "ended":
        raise Problem(
            "download-codes.ended",
            410,
            "This code's last day has gone by. Ask whoever gave it to you.",
        )
    if state == "used":
        raise Problem(
            "download-codes.all_used",
            409,
            "Everyone this code was for has used it. Ask whoever gave it to you.",
        )
    key = codes.new_key() if batch.shared else None
    claim = Claim(
        id=uuid.uuid4(),
        code_id=code.id,
        user_id=user_id,
        key_digest=codes.digest(key) if key else None,
        opened_at=now,
    )
    db.add(claim)
    code.taken += 1
    return claim, key


def _ids(batch: Batch) -> list[uuid.UUID]:
    return [uuid.UUID(each) for each in batch.files]


async def _given(db: AsyncSession, batch: Batch, claim: Claim) -> list[dict[str, Any]]:
    """The claim's files as its batch lists them, then any taken off it since."""
    place = {str(ident): at for at, ident in enumerate(_ids(batch))}
    found = await downloads.given(db, source_of(claim.id))
    return sorted(found, key=lambda each: place.get(each["file_id"], len(place)))


async def open_code(
    db: AsyncSession, typed: str, key: str | None, user_id: uuid.UUID | None
) -> dict[str, Any]:
    """What a code opens, for whoever has it: 404 `download-codes.not_found`, 410
    `.stopped` and `.ended`, 409 `.all_used`. Opening it again spends nothing."""
    value, code, batch = await _code(db, typed)
    claim, fresh = await _claim(db, code, batch, key=key, user_id=user_id), None
    if claim is None:
        claim, fresh = _new_claim(db, code, batch, user_id)
        await db.flush()
    source = source_of(claim.id)
    if user_id is not None and claim.user_id is None:
        claim.user_id = user_id
        await downloads.own(db, source, user_id)
    await downloads.give(
        db,
        source,
        _ids(batch),
        uses=batch.uses,
        name=f"A code for {batch.name}",
        user_id=claim.user_id,
    )
    await db.flush()
    mine = user_id is not None and claim.user_id == user_id
    return {
        "code": value,
        "name": batch.name,
        "note": batch.note,
        "files": await _given(db, batch, claim),
        "key": fresh,
        "in_account": mine and await downloads.in_account(db),
    }


async def link(
    db: AsyncSession, typed: str, key: str | None, file_id: uuid.UUID, user_id: uuid.UUID | None
) -> dict[str, Any]:
    """A link to one of its files, one download spent: 409 `download-codes.not_opened`
    from a browser that hasn't opened it, and downloads' own refusals."""
    _, code, batch = await _code(db, typed)
    claim = await _claim(db, code, batch, key=key, user_id=user_id)
    if claim is None:
        raise Problem("download-codes.not_opened", 409, "Open the code first, then download.")
    return await downloads.link(db, source_of(claim.id), file_id)


# --- staff's: what's sent ----------------------------------------------------------------------


def _not_usable(**wrong: str) -> Problem:
    return Problem(
        "download-codes.not_usable",
        422,
        next(iter(wrong.values())),
        errors={field: [words] for field, words in wrong.items()},
    )


def _batch_not_found() -> Problem:
    return Problem("download-codes.batch_not_found", 404, "Those codes aren't here any more.")


async def _batch(db: AsyncSession, batch_id: uuid.UUID) -> Batch:
    found = await db.scalar(select(Batch).where(Batch.id == batch_id).with_for_update())
    if found is None:
        raise _batch_not_found()
    return found


async def _check(db: AsyncSession, body: BatchFields, before: Batch | None) -> list[str]:
    """The files as they're kept, each there and held from now on (hook 11, decision 0092)."""
    files = list(dict.fromkeys(body.files))
    there = await refs.find(db, downloads.FILE, files, pin=True)
    if len(there) < len(files):
        raise _not_usable(files="One of those files was deleted. Take it off, then save.")
    ended = before.ends_at if before is not None else None
    if body.ends_at is not None and body.ends_at != ended and body.ends_at <= clock.now():
        raise _not_usable(ends_at="That time has gone by. Pick a later one.")
    return [str(each) for each in files]


async def make(db: AsyncSession, body: BatchNew, *, by: uuid.UUID) -> uuid.UUID:
    """A batch and its codes: one for `count` people, or `count` for one each."""
    if not body.shared and body.count > MAX_CODES:
        raise _not_usable(count=f"Make {MAX_CODES:,} at once at the most, then make more.")
    files = await _check(db, body, None)
    now = clock.now()
    batch = Batch(
        id=uuid.uuid4(),
        name=body.name,
        note=body.note,
        files=files,
        shared=body.shared,
        uses=body.uses,
        ends_at=body.ends_at,
        stopped=False,
        version=1,
        created_by=by,
        created_at=now,
        updated_at=now,
    )
    db.add(batch)
    await db.flush()
    places = body.count if body.shared else 1
    values = [codes.make() for _ in range(1 if body.shared else body.count)]
    await db.execute(
        sa.insert(Code),
        [
            {
                "id": uuid.uuid4(),
                "batch_id": batch.id,
                "number": number,
                "digest": codes.digest(value),
                "sealed": crypto.seal(value),
                "places": places,
                "taken": 0,
            }
            for number, value in enumerate(values, 1)
        ],
    )
    audit.record(
        db,
        "download-codes.batch.made",
        actor=by,
        target=("download-codes.batch", batch.id),
        details={"codes": len(values), "people": body.count},
    )
    return batch.id


def _changed() -> Problem:
    return Problem(
        "download-codes.changed",
        409,
        "Someone else changed these codes just now. Close this, look again, then change them.",
    )


async def change(
    db: AsyncSession, batch_id: uuid.UUID, body: BatchChange, *, by: uuid.UUID
) -> None:
    """What they're for, their files, downloads each and last day, from the version read:
    409 `download-codes.changed` otherwise. The codes themselves stay as printed."""
    batch = await _batch(db, batch_id)
    if batch.version != body.version:
        raise _changed()
    batch.files = await _check(db, body, batch)
    if batch.shared and body.count is not None:
        code = await db.scalar(select(Code).where(Code.batch_id == batch.id).with_for_update())
        if code is not None and code.places != body.count:
            if body.count < code.taken:
                raise _not_usable(count=f"{code.taken:,} people have opened it already.")
            code.places = body.count
    batch.name, batch.note = body.name, body.note
    batch.uses, batch.ends_at = body.uses, body.ends_at
    batch.version += 1
    batch.updated_at = clock.now()
    audit.record(
        db, "download-codes.batch.changed", actor=by, target=("download-codes.batch", batch.id)
    )


async def stop(db: AsyncSession, batch_id: uuid.UUID, stopped: bool, *, by: uuid.UUID) -> None:
    """Nobody new opens them, or they open again. What was opened stays theirs."""
    batch = await _batch(db, batch_id)
    if batch.stopped is stopped:
        return
    batch.stopped = stopped
    batch.version += 1
    batch.updated_at = clock.now()
    audit.record(
        db,
        "download-codes.batch.stopped" if stopped else "download-codes.batch.started",
        actor=by,
        target=("download-codes.batch", batch.id),
    )


async def delete(db: AsyncSession, batch_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """The batch and its codes gone: 409 `download-codes.opened` once somebody opened one."""
    batch = await _batch(db, batch_id)
    # Each code's row, so nobody opens one while it goes.
    taken = await db.scalars(select(Code.taken).where(Code.batch_id == batch.id).with_for_update())
    if any(taken):
        raise Problem(
            "download-codes.opened",
            409,
            "Somebody has opened one of these, so they stay. Stop them instead.",
        )
    await db.delete(batch)
    await db.flush()
    audit.record(
        db, "download-codes.batch.deleted", actor=by, target=("download-codes.batch", batch_id)
    )


# --- staff's: what's answered ------------------------------------------------------------------


async def _counts(
    db: AsyncSession, ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, int, str]]:
    """Each batch's places, how many are taken, and its first code, sealed."""
    rows = await db.execute(
        select(
            Code.batch_id,
            func.sum(Code.places),
            func.sum(Code.taken),
            func.min(Code.sealed).filter(Code.number == 1),
        )
        .where(Code.batch_id.in_(ids))
        .group_by(Code.batch_id)
    )
    return {batch: (int(places), int(taken), sealed) for batch, places, taken, sealed in rows}


async def _files(db: AsyncSession, batches: Iterable[Batch]) -> dict[uuid.UUID, refs.Ref]:
    wanted = list({ident for batch in batches for ident in _ids(batch)})
    found: dict[uuid.UUID, refs.Ref] = {}
    for start in range(0, len(wanted), refs.MAX_IDS):
        found.update(await refs.find(db, downloads.FILE, wanted[start : start + refs.MAX_IDS]))
    return found


async def _views(db: AsyncSession, batches: Sequence[Batch]) -> list[dict[str, Any]]:
    counts = await _counts(db, [batch.id for batch in batches])
    files = await _files(db, batches)
    site = (await server_copy.identity(db)).url
    now = clock.now()
    views = []
    for batch in batches:
        count, opened, sealed = counts[batch.id]
        code = crypto.open(sealed) if batch.shared else None
        views.append(
            {
                "id": str(batch.id),
                "version": batch.version,
                "name": batch.name,
                "note": batch.note,
                "files": [
                    {"id": str(ident), "title": files[ident].title, "line": files[ident].line}
                    for ident in _ids(batch)
                    if ident in files
                ],
                "shared": batch.shared,
                "uses": batch.uses,
                "ends_at": batch.ends_at.isoformat() if batch.ends_at else None,
                "state": _state(batch, count, opened, now),
                "count": count,
                "opened": opened,
                "code": code,
                "link": link_of(site, code) if code else None,
                "prints": batch.shared or count <= cards.MOST,
                "created_at": batch.created_at.isoformat(),
            }
        )
    return views


async def view(db: AsyncSession, batch_id: uuid.UUID) -> dict[str, Any]:
    batch = await db.get(Batch, batch_id, populate_existing=True)
    if batch is None:
        raise _batch_not_found()
    return (await _views(db, [batch]))[0]


def _after(cursor: str) -> tuple[datetime, uuid.UUID]:
    at, mark, ident = cursor.partition("~")
    try:
        when = datetime.fromisoformat(at) if mark else None
        if when is None or when.utcoffset() is None:
            raise ValueError
        return when, uuid.UUID(ident)
    except ValueError:
        raise _not_usable(cursor="That isn't a page's cursor.") from None


async def batches(db: AsyncSession, *, cursor: str | None = None) -> dict[str, Any]:
    """Every batch, the newest first, a page at a time."""
    query = select(Batch).order_by(Batch.created_at.desc(), Batch.id).limit(PAGE_SIZE + 1)
    if cursor:
        at, ident = _after(cursor)
        query = query.where(
            or_(Batch.created_at < at, sa.and_(Batch.created_at == at, Batch.id > ident))
        )
    rows = list(await db.scalars(query))
    page = rows[:PAGE_SIZE]
    last = page[-1] if len(rows) > PAGE_SIZE else None
    return {
        "items": await _views(db, page),
        "next_cursor": f"{last.created_at.isoformat()}~{last.id}" if last else None,
    }


async def find(db: AsyncSession, typed: str) -> dict[str, Any]:
    """One code, for whoever wrote that theirs doesn't work: what it's for, when it was
    opened and what's left."""
    value, code, batch = await _code(db, typed)
    claim = None if batch.shared else await db.scalar(select(Claim).where(Claim.code_id == code.id))
    return {
        "code": value,
        "batch_id": str(batch.id),
        "name": batch.name,
        "shared": batch.shared,
        "state": _state(batch, code.places, code.taken, clock.now()),
        "count": code.places,
        "opened": code.taken,
        "opened_at": claim.opened_at.isoformat() if claim else None,
        "files": await _given(db, batch, claim) if claim else [],
    }


async def allow_more(db: AsyncSession, typed: str, *, by: uuid.UUID) -> dict[str, Any]:
    """As many downloads again of what a code opened, for whoever wrote that they ran out:
    409 `download-codes.not_opened` before anybody has opened it, and for a shared one,
    where the code alone doesn't say who."""
    _, code, batch = await _code(db, typed)
    claim = None if batch.shared else await db.scalar(select(Claim).where(Claim.code_id == code.id))
    if claim is None:
        raise Problem(
            "download-codes.not_opened",
            409,
            (
                "Everyone has this code. Find their downloads on Downloads and allow more there."
                if batch.shared
                else "Nobody has opened this code yet, so all its downloads are left."
            ),
        )
    await downloads.allow_more(db, source_of(claim.id), batch.uses)
    await db.flush()
    audit.record(
        db,
        "download-codes.code.more",
        actor=by,
        target=("download-codes.code", code.id),
        details={"uses": batch.uses},
    )
    return await find(db, typed)


async def pick(db: AsyncSession, q: str | None, cursor: str | None) -> dict[str, Any]:
    """A page of downloads' files to give (hook 11)."""
    try:
        page = await refs.pick(db, downloads.FILE, q, cursor=cursor)
    except ValueError:
        raise _not_usable(cursor="That isn't a page's cursor.") from None
    return {
        "items": [
            {
                "id": str(ref.id),
                "title": ref.title,
                "line": ref.line,
                "image": ref.image,
                "live": ref.live,
            }
            for ref in page["items"]
        ],
        "next_cursor": page["next_cursor"],
    }


async def printed(
    db: AsyncSession, batch_id: uuid.UUID, *, by: uuid.UUID
) -> tuple[Batch, str, list[str]]:
    """What the sheet of cards needs: the batch, the site's address and the codes, in the
    order they were made. 409 `download-codes.too_many` for more than a home printer's."""
    batch = await _batch(db, batch_id)
    sealed = list(
        await db.scalars(
            select(Code.sealed)
            .where(Code.batch_id == batch.id)
            .order_by(Code.number)
            .limit(cards.MOST + 1)
        )
    )
    if len(sealed) > cards.MOST:
        raise Problem(
            "download-codes.too_many",
            409,
            f"That's more than {cards.MOST} cards. Send the list to a print shop instead.",
        )
    _given_out(db, batch, "cards", by)
    values = [crypto.open(each) for each in sealed]
    # One code for everyone fills a sheet, to cut up.
    return (
        batch,
        (await server_copy.identity(db)).url,
        values * (cards.A_SHEET if batch.shared else 1),
    )


async def listed(db: AsyncSession, batch_id: uuid.UUID, *, by: uuid.UUID) -> str:
    """The list for a print shop: each code, its link, and the day it was opened."""
    batch = await _batch(db, batch_id)
    site = (await server_copy.identity(db)).url
    opened = select(func.min(Claim.opened_at)).where(Claim.code_id == Code.id).scalar_subquery()
    rows = await db.execute(
        select(Code.sealed, opened).where(Code.batch_id == batch.id).order_by(Code.number)
    )
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["code", "link", "opened"])
    for sealed, at in rows:
        value = crypto.open(sealed)
        writer.writerow([value, link_of(site, value), at.date().isoformat() if at else ""])
    _given_out(db, batch, "list", by)
    return out.getvalue()


def _given_out(db: AsyncSession, batch: Batch, what: str, by: uuid.UUID) -> None:
    audit.record(
        db,
        "download-codes.batch.printed",
        actor=by,
        target=("download-codes.batch", batch.id),
        details={"what": what},
    )


# --- export and erase --------------------------------------------------------------------------


async def theirs(db: AsyncSession, user_id: uuid.UUID) -> list[tuple[str, datetime]]:
    """What an account opened with a code: what each was for, and when."""
    rows = await db.execute(
        select(Batch.name, Claim.opened_at)
        .join(Code, Code.id == Claim.code_id)
        .join(Batch, Batch.id == Code.batch_id)
        .where(Claim.user_id == user_id)
        .order_by(Claim.opened_at, Claim.id)
    )
    return [(name, at) for name, at in rows]


async def forget(db: AsyncSession, user_id: uuid.UUID) -> None:
    """The account taken off what it opened. The place stays taken, and says nobody's."""
    await db.execute(sa.update(Claim).where(Claim.user_id == user_id).values(user_id=None))
