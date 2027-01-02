"""downloads' service (`dev plans/contracts/marketplace.md` §2 C, decision 0088).

**Files.** Staff upload a file straight from the browser to the bucket's
private half (`kernel.uploads`, `public=False`), at `downloads/<id>/<uuid>`,
then name it. It's never public: every download is a signed link of
`link_minutes` that always downloads (`attachment`). A file a product sells
(shop's `USES`, "Sold as <product>") or someone may download is never deleted:
409 `downloads.in_use`. A file deleted goes from the bucket after the commit
(`downloads.delete_files`).

**Grants.** `shop.order.paid` makes a grant for each `downloads.file` the
order's lines deliver, once per file and order (`deliver`), with
`per_purchase` uses and a key, and mails the keys' links (`downloads.ready`):
to guests while `email_guests`, and to members. `shop.order.refunded` revokes
them; a refund heard first is kept (`downloads_refund`), so its delivery
makes none. A grant opens its file (`entitlements.Purchases`) for the
account that bought it, and for an account whose confirmed address bought it.

**On hold.** While the buyer's bank has an order's payment (`shop.order.held`,
decision 0153) its grants stand and download nothing: 409 `downloads.held`, by
the account and by the key, with no use spent. They open again by themselves
when that's over; a bank can change its mind, so nothing is revoked. Once the
bank has given the buyer the money, the same refusal says so (decision 0164).

**Given by another module** (`public.py`, decision 0163). A module that hands
out files without selling them, as `download-codes` does for a printed code,
gives a grant from a source of its own and opens it by that source: no key is
emailed, and no order is named. The rest is a purchase's: the account's list,
staff's, more uses, a revoke, the export and the erasure.

**Links.** A grant's own link spends one use, in the request's transaction,
under the grant's row lock, checked again there (409 `downloads.used_up`):
two requests for the last use can't both have it. An owner, staff holding
`downloads.file.manage`, or another module's grant (memberships, later) spend
none. A guest's emailed key spends its own grant's uses the same way, on its
own page.

**Staff** see every grant, allow more uses, revoke one, and resend the links
(a new key each: only its hash is kept, so the old link stops). The Rules
are the module's settings, saved on Downloads' own page.
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import unicodedata
import uuid
from collections.abc import Collection, Sequence
from datetime import datetime, timedelta
from typing import Any, cast

import sqlalchemy as sa
from sqlalchemy import exists, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from downloads.events import OrderPaid
from downloads.models import (
    MAX_BYTES,
    MAX_FILENAME,
    MAX_NAME,
    MAX_USES,
    File,
    Forgotten,
    Grant,
    Hold,
    Refund,
)
from downloads.options import key_page
from downloads.schemas import Settings
from kernel import (
    Problem,
    attention,
    audit,
    clock,
    email,
    entitlements,
    jobs,
    refs,
    storage,
    uploads,
)
from kernel import people as kernel_people
from kernel import settings as module_settings

log = logging.getLogger(__name__)

MODULE = "downloads"
TYPE = "downloads.file"
MANAGE_FILES = "downloads.file.manage"
MANAGE_ACCESS = "downloads.access.manage"
#: The reason a grant of downloads' own gives: its link spends a use.
PURCHASE = "purchase"
ADMIN_PAGE = "/admin/downloads"
DELETE_FILES = "downloads.delete_files"
READY = "downloads.ready"
READY_KEYS = "downloads.ready_keys"
#: What a revoked purchase's key says: staff revoke as well as refunds do.
REVOKED = "This purchase was refunded or revoked, so it no longer downloads."
#: What a purchase the buyer's bank has says to the buyer, and to staff.
ON_HOLD = (
    "Your bank is looking into this payment, so this is on hold. If that's a mistake, "
    "tell your bank or write to us."
)
STAFF_ON_HOLD = (
    "The buyer's bank took this payment back, so its links aren't sent until that's settled."
)
#: The same once the bank has decided, and the money is the buyer's.
LOST = "Your bank gave you this payment back, so this is closed. If that's a mistake, write to us."
STAFF_LOST = "The buyer's bank gave them this payment back, so its links aren't sent."
#: A page of the admin's grants.
PAGE_SIZE = 50
#: How long a used-up grant stays on the Dashboard after its last download.
USED_UP_DAYS = 14
#: How long an erasure is kept at least, so a purchase paid before it and heard after makes nothing.
FORGOTTEN_DAYS = 30
#: The job that delivers a paid order (`events.PAID`): an erasure waits for any older (decision 0100).
DELIVER = "downloads.deliver"
#: The first key of the advisory lock a source's delivery and refund share.
LOCK_CLASS = 84712088
#: A file's key in the bucket: `downloads/<file id>/<random hex>`.
_KEY = re.compile(
    r"downloads/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/[0-9a-f]{32}"
)
#: A content type as storage signs it: one lowercase type/subtype, no parameters.
_CONTENT_TYPE = re.compile(r"[a-z0-9][a-z0-9!#$&^_.+-]{0,126}/[a-z0-9][a-z0-9!#$&^_.+-]{0,126}")

#: The kernel's accounts, for the list of grants, searched by a customer's name (decision 0105).
_people = kernel_people.accounts


# --- small things ------------------------------------------------------------------------------


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _new_key() -> tuple[str, str]:
    """A key to email, and the hash kept of it."""
    key = secrets.token_urlsafe(24)
    return key, _hash(key)


def normal(address: str | None) -> str | None:
    """An address as grants keep and compare it (as `auth_user.email_normal`)."""
    cleaned = (address or "").strip().lower()
    return cleaned or None


def clean_filename(name: str | None) -> str:
    """The name an upload came with: one line, no path, at most 150 characters."""
    found = unicodedata.normalize("NFC", name or "")
    found = re.split(r"[\\/]", found)[-1]
    found = "".join(each for each in found if unicodedata.category(each)[0] != "C").strip()
    return found[:MAX_FILENAME] or "download"


def kind_of(content_type: str) -> str:
    """What a file is, as the account's Downloads names it: "Video, 1.2 GB"."""
    family, _, sub = content_type.partition("/")
    if family in ("video", "audio", "image"):
        return family
    if family == "text" or sub in ("pdf", "epub+zip", "msword", "rtf") or "document" in sub:
        return "document"
    if sub in ("zip", "x-zip-compressed", "x-7z-compressed", "x-rar-compressed", "gzip", "x-tar"):
        return "archive"
    return "file"


def order_source(order_id: uuid.UUID) -> str:
    """The source of a grant shop's order made."""
    return f"shop.order:{order_id}"


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _invalid(field: str, message: str) -> Problem:
    return Problem("kernel.invalid_request", 422, message, errors={field: [message]})


def _uuid(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise _invalid(field, "That isn't an id.") from None


def _storage_off() -> Problem:
    return Problem(
        "downloads.storage_off", 503, "This site can't hand out files right now. Try again soon."
    )


async def settings(db: AsyncSession) -> Settings:
    return cast(Settings, await module_settings.for_module(db, MODULE))


async def _lock_source(db: AsyncSession, source: str) -> None:
    """A source's delivery and refund one at a time, to their commits."""
    await db.execute(
        text("SELECT pg_advisory_xact_lock(:lock_class, hashtext(:source))"),
        {"lock_class": LOCK_CLASS, "source": source},
    )


# --- files -----------------------------------------------------------------------------------


def _file_not_found() -> Problem:
    return Problem("downloads.file_not_found", 404, "There's no such file.")


async def get_file(db: AsyncSession, file_id: uuid.UUID, *, lock: bool = False) -> File:
    query = select(File).where(File.id == file_id)
    found = await db.scalar(query.with_for_update() if lock else query)
    if found is None:
        raise _file_not_found()
    return found


async def begin_upload(
    db: AsyncSession, *, filename: str, content_type: str, size: int, by: uuid.UUID
) -> uploads.Ticket:
    """A ticket to PUT one file straight to the private bucket: 413
    `downloads.too_large` past 2 GiB, 422 `downloads.bad_type` for a type that
    isn't one lowercase type/subtype, 503 `kernel.storage_off`."""
    kind = content_type.strip().lower()
    if not _CONTENT_TYPE.fullmatch(kind):
        raise Problem(
            "downloads.bad_type",
            422,
            "That file's type can't be read. Save it again, or zip it, and upload that.",
            errors={"content_type": ["A type such as video/mp4."]},
        )
    if size > MAX_BYTES:
        raise Problem(
            "downloads.too_large",
            413,
            "A file can be up to 2 GB. Make it smaller, or split it, and upload that.",
            extra={"max_bytes": MAX_BYTES},
        )
    key = f"downloads/{uuid.uuid4()}/{uuid.uuid4().hex}"
    return await uploads.begin(
        db,
        module=MODULE,
        key=key,
        content_type=kind,
        size=size,
        max_bytes=MAX_BYTES,
        public=False,
        filename=clean_filename(filename),
        by=by,
        parts=True,
    )


async def part_links(
    db: AsyncSession, upload_id: uuid.UUID, numbers: list[int], *, by: uuid.UUID
) -> list[uploads.PartLink]:
    """A link for each of these parts of a big file (decision 0115): 422
    `kernel.upload_part` for a part it doesn't have."""
    return await uploads.part_links(db, upload_id, module=MODULE, by=by, numbers=numbers)


async def cancel_upload(db: AsyncSession, upload_id: uuid.UUID, *, by: uuid.UUID) -> None:
    await uploads.cancel(db, upload_id, module=MODULE, by=by)


async def add_file(db: AsyncSession, *, upload_id: str, title: str, by: uuid.UUID) -> File:
    """The ticket's file kept and named: 404 `kernel.upload_not_found`, 409
    `kernel.upload_missing`, 422 `kernel.upload_mismatch` as the kernel answers."""
    named = title.strip()
    if not named:
        raise _invalid("title", "Give the file a title.")
    landed = await uploads.finish(
        db, _uuid(upload_id, "upload_id"), module=MODULE, by=by, looks_like=lambda _: True
    )
    matched = _KEY.fullmatch(landed.key)
    if matched is None:  # every key begin_upload makes matches
        raise Problem("kernel.upload_mismatch", 422, "That upload wasn't for a download.")
    now = clock.now()
    file = File(
        id=uuid.UUID(matched[1]),
        key=landed.key,
        title=named,
        filename=clean_filename(landed.filename),
        content_type=landed.content_type,
        bytes=landed.size,
        version=1,
        created_by=by,
        created_at=now,
        updated_at=now,
    )
    db.add(file)
    await db.flush()
    audit.record(db, "downloads.file.added", actor=by, target=(TYPE, file.id))
    return file


async def _uses_of(
    db: AsyncSession, ids: Sequence[uuid.UUID], *, deleting: bool = False
) -> dict[uuid.UUID, list[refs.Use]]:
    if not ids:
        return {}
    return await refs.uses(db, TYPE, ids, deleting=deleting)


async def _grant_counts(db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not ids:
        return {}
    rows = await db.execute(
        select(Grant.file_id, func.count()).where(Grant.file_id.in_(ids)).group_by(Grant.file_id)
    )
    return {file_id: int(count) for file_id, count in rows}


def _file_answer(file: File, uses: list[refs.Use], grants: int) -> dict[str, Any]:
    return {
        "id": str(file.id),
        "version": file.version,
        "title": file.title,
        "filename": file.filename,
        "content_type": file.content_type,
        "bytes": file.bytes,
        "created_at": file.created_at.isoformat(),
        "uses": [{"label": use.label, "link": use.link} for use in uses],
        "grants": grants,
    }


async def file_answer(db: AsyncSession, file: File) -> dict[str, Any]:
    uses = await _uses_of(db, [file.id])
    counts = await _grant_counts(db, [file.id])
    return _file_answer(file, uses.get(file.id, []), counts.get(file.id, 0))


async def files(db: AsyncSession, *, cursor: str | None = None) -> dict[str, Any]:
    """The files, newest first, 50 a page, each with where it's sold and how
    many grants it has: a page's ids stay within what `kernel.refs.uses`
    looks up at once (Codex on #221)."""
    query = select(File)
    if cursor:
        at, ident = _after(cursor)
        query = query.where(
            or_(File.created_at < at, sa.and_(File.created_at == at, File.id > ident))
        )
    found = list(
        (
            await db.scalars(query.order_by(File.created_at.desc(), File.id).limit(PAGE_SIZE + 1))
        ).all()
    )
    rows = found[:PAGE_SIZE]
    ids = [row.id for row in rows]
    uses = await _uses_of(db, ids)
    counts = await _grant_counts(db, ids)
    return {
        "items": [_file_answer(row, uses.get(row.id, []), counts.get(row.id, 0)) for row in rows],
        "next_cursor": (
            _cursor_of(rows[-1].created_at, rows[-1].id) if len(found) > PAGE_SIZE else None
        ),
    }


async def change_file(
    db: AsyncSession, file_id: uuid.UUID, *, version: int, title: str, by: uuid.UUID
) -> File:
    """Its title changed, from the version the editor read: 409 `downloads.changed` otherwise."""
    file = await get_file(db, file_id, lock=True)
    if file.version != version:
        raise Problem(
            "downloads.changed",
            409,
            "Someone changed this file since you opened it. Look again, then make your change.",
            extra={"file": {"version": file.version, "title": file.title}},
        )
    named = title.strip()
    if not named:
        raise _invalid("title", "Give the file a title.")
    file.title = named
    file.version += 1
    file.updated_at = clock.now()
    await db.flush()
    audit.record(db, "downloads.file.changed", actor=by, target=(TYPE, file.id))
    return file


async def delete_file(db: AsyncSession, file_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """The file gone, from the bucket after the commit: 409 `downloads.in_use`
    while a product sells it (`uses`) or anyone may download it (`grants`)."""
    file = await get_file(db, file_id, lock=True)
    # A save that would sell it waits for this delete, then finds it gone (decision 0092).
    uses = (await _uses_of(db, [file.id], deleting=True)).get(file.id, [])
    grants = (await _grant_counts(db, [file.id])).get(file.id, 0)
    if uses or grants:
        where = [use.label for use in uses]
        if grants:
            where.append(f"bought or given {grants} time{'' if grants == 1 else 's'}")
        raise Problem(
            "downloads.in_use",
            409,
            "This file can't be deleted while it's " + ", ".join(where) + ".",
            extra={
                "uses": [{"label": use.label, "link": use.link} for use in uses],
                "grants": grants,
            },
        )
    await db.delete(file)
    await db.flush()
    await jobs.enqueue(db, DELETE_FILES, {"keys": [file.key]})
    audit.record(db, "downloads.file.deleted", actor=by, target=(TYPE, file.id))


# --- grants: made, revoked, opened -------------------------------------------------------------


def _delivered(heard: OrderPaid) -> list[uuid.UUID]:
    """The files the order's lines deliver, each once, in order."""
    found: list[uuid.UUID] = []
    for line in heard.lines:
        delivers = line.get("delivers") if isinstance(line, dict) else None
        for thing in delivers if isinstance(delivers, list) else []:
            if not isinstance(thing, dict) or thing.get("type") != TYPE:
                continue
            try:
                ident = uuid.UUID(str(thing.get("id")))
            except ValueError:
                continue
            if ident not in found:
                found.append(ident)
    return found


async def _account_exists(db: AsyncSession, user_id: uuid.UUID | None) -> bool:
    return user_id is not None and user_id in await kernel_people.by_ids(db, [user_id])


async def _confirmed_at(db: AsyncSession, address: str | None) -> uuid.UUID | None:
    """The account whose confirmed address is `address`, if one is."""
    found = await kernel_people.at_address(db, address) if address is not None else None
    return found.id if found is not None else None


def _digest(address: str) -> str:
    return hashlib.sha256(f"downloads.forgotten:{address}".encode()).hexdigest()


async def _erased_since(
    db: AsyncSession, user_id: uuid.UUID | None, address: str | None, at: datetime
) -> bool:
    """Whether the buyer was erased after `at`: their account, or their address."""
    who = []
    if user_id is not None:
        who.append(Forgotten.user_id == user_id)
    if address is not None:
        who.append(Forgotten.digest == _digest(address))
    if not who:
        return False
    return bool(await db.scalar(select(exists().where(Forgotten.erased_at >= at, or_(*who)))))


def _links(made: Sequence[tuple[str, str]]) -> str:
    """Each file's title and its key's page."""
    root = email.site_url() + key_page()
    return "\n".join(f"{title}: {root}/{key}" for title, key in made)


async def _mail(db: AsyncSession, to: str, made: Sequence[tuple[str, str]]) -> None:
    """The keys' links mailed; the account's Downloads named only while the Rules
    keep downloads in accounts."""
    items: dict[str, str | int] = {"items": _links(made), "count": len(made)}
    if (await rules(db))["in_account"]:
        await email.queue(db, READY, to, items | {"account": email.site_url() + "/account"})
    else:
        await email.queue(db, READY_KEYS, to, items)


async def deliver(db: AsyncSession, heard: OrderPaid, *, emitted_at: datetime | None = None) -> int:
    """`shop.order.paid` heard: a grant for each file the order delivers, once
    per file and order, and their links mailed. Answers how many grants it made."""
    wanted = _delivered(heard)
    if not wanted:
        return 0
    source = order_source(heard.order_id)
    await _lock_source(db, source)
    if await db.scalar(select(exists().where(Refund.source == source))):
        return 0  # refunded before its delivery was heard
    address = normal(heard.email)
    if emitted_at is not None and await _erased_since(db, heard.user_id, address, emitted_at):
        return 0  # the buyer was erased after paying: their purchase goes with them
    files = {
        row.id: row for row in (await db.scalars(select(File).where(File.id.in_(wanted)))).all()
    }
    cfg = await settings(db)
    # An account deleted since its checkout leaves the purchase to its address; a guest's
    # checkout at an account's confirmed address is that account's, wherever it moves.
    user_id = heard.user_id if await _account_exists(db, heard.user_id) else None
    if user_id is None:
        user_id = await _confirmed_at(db, address)
    now = clock.now()
    made: list[tuple[str, str]] = []
    for ident in wanted:
        file = files.get(ident)
        if file is None:
            log.warning("downloads: order %s delivers a file that's gone", heard.order_id)
            # On the admin's Activity, so staff see a paid buyer had nothing to download.
            audit.record(
                db,
                "downloads.file.missing",
                actor=None,
                target=(TYPE, ident),
                details={"source": source},
            )
            continue
        key, key_hash = _new_key()
        inserted = await db.scalar(
            insert(Grant)
            .values(
                id=uuid.uuid4(),
                file_id=ident,
                source=source,
                order_number=heard.number,
                user_id=user_id,
                email=address,
                name=heard.name.strip()[:MAX_NAME] or None,
                uses_left=cfg.per_purchase,
                uses=0,
                key_hash=key_hash,
                created_at=now,
            )
            .on_conflict_do_nothing(index_elements=["file_id", "source"])
            .returning(Grant.id)
        )
        if inserted is not None:
            made.append((file.title, key))
    if made and address is not None and (user_id is not None or cfg.email_guests):
        await _mail(db, address, made)
    if made:
        audit.record(
            db, "downloads.granted", actor=None, details={"source": source, "files": len(made)}
        )
    return len(made)


async def refunded(db: AsyncSession, source: str) -> int:
    """A source refunded: its grants revoked, and the refund kept so a delivery
    heard after makes none. Answers how many it revoked."""
    await _lock_source(db, source)
    now = clock.now()
    await db.execute(insert(Refund).values(source=source, refunded_at=now).on_conflict_do_nothing())
    revoked = await db.execute(
        update(Grant)
        .where(Grant.source == source, Grant.revoked_at.is_(None))
        .values(revoked_at=now)
        .returning(Grant.id)
    )
    count = len(revoked.all())
    if count:
        audit.record(
            db, "downloads.revoked", actor=None, details={"source": source, "grants": count}
        )
    return count


async def held(
    db: AsyncSession, source: str, on: bool, *, as_of: datetime, lost: bool = False
) -> bool:
    """The buyer's bank has this source's payment, or that's over: its grants
    wait or open again. `lost` once the bank has given the buyer the money: they
    stay as closed, in other words. An event emitted before the last one heard
    changes nothing. Answers whether they closed or opened."""
    await _lock_source(db, source)
    before = await db.scalar(select(Hold.held).where(Hold.source == source))
    kept = insert(Hold).values(source=source, held=on, lost=on and lost, as_of=as_of)
    newest = await db.scalar(
        kept.on_conflict_do_update(
            index_elements=["source"],
            set_={
                "held": kept.excluded.held,
                "lost": kept.excluded.lost,
                "as_of": kept.excluded.as_of,
            },
            where=Hold.as_of < kept.excluded.as_of,
        ).returning(Hold.held)
    )
    if newest is None or on is bool(before):
        return False
    audit.record(
        db, "downloads.held" if on else "downloads.let_go", actor=None, details={"source": source}
    )
    return True


#: Whether a grant waits for the buyer's bank, as a column beside it.
_on_hold = exists().where(Hold.source == Grant.source, Hold.held).label("on_hold")
#: Whether that bank has given the buyer the money.
_lost = exists().where(Hold.source == Grant.source, Hold.held, Hold.lost).label("lost")


async def _holding(db: AsyncSession, sources: Collection[str]) -> dict[str, bool]:
    """The sources among these the buyer's bank has, each with whether it's lost."""
    rows = await db.execute(
        select(Hold.source, Hold.lost).where(Hold.source.in_(sources), Hold.held)
    )
    return {row.source: row.lost for row in rows}


def _held_back(lost: bool) -> Problem:
    return Problem("downloads.held", 409, LOST if lost else ON_HOLD, extra={"lost": lost})


async def _sendable(db: AsyncSession, grant: Grant) -> None:
    """409 `downloads.held`, in staff's words, while the buyer's bank has its payment."""
    lost = (await _holding(db, [grant.source])).get(grant.source)
    if lost is not None:
        words = STAFF_LOST if lost else STAFF_ON_HOLD
        raise Problem("downloads.held", 409, words, extra={"lost": lost})


# --- given by another module (`public.py`, decision 0163) ---------------------------------------


async def give(
    db: AsyncSession,
    source: str,
    file_ids: Sequence[uuid.UUID],
    *,
    uses: int,
    name: str = "",
    user_id: uuid.UUID | None = None,
) -> int:
    """A grant of each file from `source`, once: a file it has given already
    keeps what's left of it, and one that's gone is left out. Answers how many
    it made."""
    await _lock_source(db, source)
    there = set(await db.scalars(select(File.id).where(File.id.in_(file_ids))))
    now = clock.now()
    made = 0
    for ident in dict.fromkeys(file_ids):
        if ident not in there:
            continue
        inserted = await db.scalar(
            insert(Grant)
            .values(
                id=uuid.uuid4(),
                file_id=ident,
                source=source,
                user_id=user_id,
                name=name.strip()[:MAX_NAME] or None,
                uses_left=uses,
                uses=0,
                # Nobody is told a key: the source is how it's opened.
                key_hash=_new_key()[1],
                created_at=now,
            )
            .on_conflict_do_nothing(index_elements=["file_id", "source"])
            .returning(Grant.id)
        )
        made += inserted is not None
    return made


async def given(db: AsyncSession, source: str) -> list[dict[str, Any]]:
    """Each file `source` gives and what's left of it, by title."""
    rows = await db.execute(
        select(Grant, File)
        .join(File, File.id == Grant.file_id)
        .where(Grant.source == source)
        .order_by(File.title, File.id)
    )
    return [
        {
            "file_id": str(file.id),
            "title": file.title,
            "kind": kind_of(file.content_type),
            "bytes": file.bytes,
            "uses": grant.uses,
            "uses_left": grant.uses_left,
            "revoked": grant.revoked_at is not None,
        }
        for grant, file in rows
    ]


async def given_link(db: AsyncSession, source: str, file_id: uuid.UUID) -> dict[str, Any]:
    """A link for one file `source` gives, spending one use as an emailed key's does."""
    grant = await db.scalar(
        select(Grant).where(Grant.source == source, Grant.file_id == file_id).with_for_update()
    )
    if grant is None:
        raise _file_not_found()
    return await _spend_one(db, grant, await get_file(db, grant.file_id))


async def allow_more(db: AsyncSession, source: str, uses: int) -> int:
    """`uses` more downloads of each file `source` gives, as staff's Allow more; what was
    revoked stays so. Answers how many files."""
    grants = await db.scalars(
        select(Grant).where(Grant.source == source, Grant.revoked_at.is_(None)).with_for_update()
    )
    changed = 0
    for grant in grants:
        grant.uses_left = min(grant.uses_left + uses, MAX_USES)
        changed += 1
    return changed


async def own(db: AsyncSession, source: str, user_id: uuid.UUID) -> None:
    """What `source` gave to a guest is this account's from now on."""
    await db.execute(
        update(Grant).where(Grant.source == source, Grant.user_id.is_(None)).values(user_id=user_id)
    )


def _theirs(subject: entitlements.Subject) -> list[sa.ColumnElement[bool]]:
    """Whose grants: the account's, and its confirmed address's."""
    found: list[sa.ColumnElement[bool]] = []
    if subject.user_id is not None:
        found.append(Grant.user_id == subject.user_id)
    if subject.email:
        found.append(Grant.email == normal(subject.email))
    return found


async def holds(db: AsyncSession, subject: entitlements.Subject, file_id: uuid.UUID) -> bool:
    """Whether `subject` holds a grant to the file that isn't revoked: used up,
    on hold or not, which the link's route refuses."""
    theirs = _theirs(subject)
    if not theirs:
        return False
    return bool(
        await db.scalar(
            select(
                exists().where(Grant.file_id == file_id, Grant.revoked_at.is_(None), or_(*theirs))
            )
        )
    )


def _used_up() -> Problem:
    return Problem(
        "downloads.used_up",
        409,
        "You've used all your downloads of this file. Ask the site for more.",
    )


async def spend(db: AsyncSession, file_id: uuid.UUID, subject: entitlements.Subject) -> Grant:
    """One use of `subject`'s oldest grant of the file with any left, under the
    grants' row locks, in id order: 409 `downloads.used_up` when none has any,
    409 `downloads.held` when the ones left wait for the buyer's bank, or it has
    given the buyer the money for every one, and 403 `kernel.no_access` when none
    stands any more."""
    theirs = _theirs(subject)
    rows = (
        list(
            (
                await db.scalars(
                    select(Grant)
                    .where(Grant.file_id == file_id, Grant.revoked_at.is_(None), or_(*theirs))
                    .order_by(Grant.id)
                    .with_for_update()
                )
            ).all()
        )
        if theirs
        else []
    )
    if not rows:
        raise Problem("kernel.no_access", 403, "You don't have access to this.")
    closed = await _holding(db, {row.source for row in rows})
    for row in sorted(rows, key=lambda each: (each.created_at, each.id)):
        if row.uses_left > 0 and row.source not in closed:
            row.uses_left -= 1
            row.uses += 1
            row.used_at = clock.now()
            await db.flush()
            return row
    lost = all(closed.values())
    # One bought besides, and used up: that's what to ask for more of. Nothing waits for a lost one.
    if lost and any(row.source not in closed for row in rows):
        raise _used_up()
    raise _held_back(lost)


async def signed_link(db: AsyncSession, file: File) -> dict[str, Any]:
    """A link that downloads the file for `link_minutes`: 503 `downloads.storage_off`
    while storage is off. Signing is local, so a caller makes it before spending a use."""
    cfg = await settings(db)
    seconds = cfg.link_minutes * 60
    try:
        url = await storage.signed_url(file.key, expires_in=seconds, filename=file.filename)
    except storage.StorageNotConfigured:
        raise _storage_off() from None
    return {"url": url, "expires_at": (clock.now() + timedelta(seconds=seconds)).isoformat()}


# --- the buyer's own ----------------------------------------------------------------------------


async def mine(db: AsyncSession, subject: entitlements.Subject) -> dict[str, Any]:
    """The account's downloads, a file once with its grants' uses added up,
    newest purchase first; none while the site keeps them out of accounts. A
    file is `held` when every purchase of it is, and `lost` when every one is;
    one bought again since counts alone."""
    cfg = await settings(db)
    theirs = _theirs(subject)
    if not cfg.in_account or not theirs:
        return {"in_account": cfg.in_account, "items": []}
    rows = (
        await db.execute(
            select(Grant, File, _on_hold, _lost)
            .join(File, File.id == Grant.file_id)
            .where(Grant.revoked_at.is_(None), or_(*theirs))
            .order_by(Grant.created_at.desc(), Grant.id)
        )
    ).all()
    by_file: dict[uuid.UUID, dict[str, Any]] = {}
    for grant, file, on_hold, lost in rows:
        found = by_file.get(file.id)
        if found is not None and on_hold and not found["held"]:
            continue
        if found is None or (found["held"] and not on_hold):
            by_file[file.id] = {
                "file_id": str(file.id),
                "title": file.title,
                "kind": kind_of(file.content_type),
                "bytes": file.bytes,
                "bought_at": grant.created_at.isoformat(),
                "order_number": grant.order_number,
                "uses": grant.uses,
                "uses_left": grant.uses_left,
                "held": on_hold,
                "lost": lost,
            }
        else:
            found["uses"] += grant.uses
            found["uses_left"] += grant.uses_left
            found["lost"] = found["lost"] and lost
    return {"in_account": True, "items": list(by_file.values())}


def _key_not_found() -> Problem:
    return Problem(
        "downloads.key_not_found", 404, "This download link isn't one this site gave out."
    )


async def by_key(db: AsyncSession, key: str, *, lock: bool = False) -> tuple[Grant, File]:
    query = select(Grant).where(Grant.key_hash == _hash(key))
    grant = await db.scalar(query.with_for_update() if lock else query)
    if grant is None:
        raise _key_not_found()
    return grant, await get_file(db, grant.file_id)


async def key_view(db: AsyncSession, key: str) -> dict[str, Any]:
    grant, file = await by_key(db, key)
    lost = (await _holding(db, [grant.source])).get(grant.source)
    return {
        "title": file.title,
        "kind": kind_of(file.content_type),
        "bytes": file.bytes,
        "bought_at": grant.created_at.isoformat(),
        "order_number": grant.order_number,
        "uses": grant.uses,
        "uses_left": grant.uses_left,
        "revoked": grant.revoked_at is not None,
        "held": lost is not None,
        "lost": bool(lost),
    }


async def key_link(db: AsyncSession, key: str) -> dict[str, Any]:
    """A link for the key's file, spending one of its grant's uses under the
    grant's row lock: 410 `downloads.revoked` once refunded or revoked, 409
    `downloads.held` while the buyer's bank has the payment, 409
    `downloads.used_up` with none left."""
    grant, file = await by_key(db, key, lock=True)
    return await _spend_one(db, grant, file)


async def _spend_one(db: AsyncSession, grant: Grant, file: File) -> dict[str, Any]:
    """One use of `grant`, whose row the caller has locked, and its link."""
    if grant.revoked_at is not None:
        raise Problem("downloads.revoked", 410, REVOKED)
    lost = (await _holding(db, [grant.source])).get(grant.source)
    if lost is not None:
        raise _held_back(lost)
    if grant.uses_left <= 0:
        raise _used_up()
    made = await signed_link(db, file)
    grant.uses_left -= 1
    grant.uses += 1
    grant.used_at = clock.now()
    await db.flush()
    return {**made, "uses_left": grant.uses_left}


# --- staff's ------------------------------------------------------------------------------------


def _cursor_of(at: datetime, ident: uuid.UUID) -> str:
    return f"{at.isoformat()}~{ident}"


def _after(cursor: str) -> tuple[datetime, uuid.UUID]:
    at, mark, ident = cursor.partition("~")
    try:
        when = datetime.fromisoformat(at) if mark else None
        if when is None or when.utcoffset() is None:
            raise ValueError
        return when, uuid.UUID(ident)
    except ValueError:
        raise _invalid("cursor", "That isn't a page's cursor.") from None


def _like(words: str) -> str:
    escaped = words.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _customer(grant: Grant, display_name: str | None, account_email: str | None) -> str:
    return grant.name or display_name or grant.email or account_email or "A guest"


async def grants_page(
    db: AsyncSession, *, file_id: uuid.UUID | None, q: str | None, cursor: str | None
) -> dict[str, Any]:
    """Every grant, newest first, 50 a page: of a file, or matching a name,
    address or title."""
    query = (
        select(Grant, File.title, _people.c.display_name, _people.c.email, _on_hold, _lost)
        .join(File, File.id == Grant.file_id)
        .outerjoin(_people, _people.c.id == Grant.user_id)
    )
    if file_id is not None:
        query = query.where(Grant.file_id == file_id)
    words = (q or "").strip()
    if words:
        like = _like(words)
        query = query.where(
            or_(
                Grant.name.ilike(like, escape="\\"),
                Grant.email.ilike(like, escape="\\"),
                File.title.ilike(like, escape="\\"),
                _people.c.display_name.ilike(like, escape="\\"),
            )
        )
    if cursor:
        at, ident = _after(cursor)
        query = query.where(
            or_(Grant.created_at < at, sa.and_(Grant.created_at == at, Grant.id > ident))
        )
    rows = (
        await db.execute(query.order_by(Grant.created_at.desc(), Grant.id).limit(PAGE_SIZE + 1))
    ).all()
    page = rows[:PAGE_SIZE]
    return {
        "items": [
            {
                "id": str(grant.id),
                "file": {"id": str(grant.file_id), "title": title},
                "customer": _customer(grant, display_name, account_email),
                "email": grant.email or account_email,
                "member": grant.user_id is not None,
                "order_number": grant.order_number,
                "uses": grant.uses,
                "uses_left": grant.uses_left,
                "revoked": grant.revoked_at is not None,
                "held": on_hold,
                "lost": lost,
                "bought_at": grant.created_at.isoformat(),
                "used_at": _when(grant.used_at),
            }
            for grant, title, display_name, account_email, on_hold, lost in page
        ],
        "next_cursor": (
            _cursor_of(page[-1][0].created_at, page[-1][0].id) if len(rows) > PAGE_SIZE else None
        ),
    }


def _grant_not_found() -> Problem:
    return Problem("downloads.grant_not_found", 404, "There's no such download grant.")


def _revoked() -> Problem:
    return Problem("downloads.revoked", 409, "This grant was revoked, so it can't download.")


async def _grant(db: AsyncSession, grant_id: uuid.UUID) -> Grant:
    found = await db.scalar(select(Grant).where(Grant.id == grant_id).with_for_update())
    if found is None:
        raise _grant_not_found()
    return found


async def grant_answer(db: AsyncSession, grant_id: uuid.UUID) -> dict[str, Any]:
    row = (
        await db.execute(
            select(Grant, File.title, _people.c.display_name, _people.c.email, _on_hold, _lost)
            .join(File, File.id == Grant.file_id)
            .outerjoin(_people, _people.c.id == Grant.user_id)
            .where(Grant.id == grant_id)
        )
    ).first()
    if row is None:
        raise _grant_not_found()
    grant, title, display_name, account_email, on_hold, lost = row
    return {
        "id": str(grant.id),
        "file": {"id": str(grant.file_id), "title": title},
        "customer": _customer(grant, display_name, account_email),
        "email": grant.email or account_email,
        "member": grant.user_id is not None,
        "order_number": grant.order_number,
        "uses": grant.uses,
        "uses_left": grant.uses_left,
        "revoked": grant.revoked_at is not None,
        "held": on_hold,
        "lost": lost,
        "bought_at": grant.created_at.isoformat(),
        "used_at": _when(grant.used_at),
    }


async def more(db: AsyncSession, grant_id: uuid.UUID, uses: int, *, by: uuid.UUID) -> None:
    """`uses` more downloads, up to 1000 left: 409 `downloads.revoked` for a revoked grant."""
    grant = await _grant(db, grant_id)
    if grant.revoked_at is not None:
        raise _revoked()
    grant.uses_left = min(grant.uses_left + uses, MAX_USES)
    await db.flush()
    audit.record(
        db,
        "downloads.grant.more",
        actor=by,
        target=("downloads.grant", grant.id),
        details={"uses": uses},
    )


async def revoke(db: AsyncSession, grant_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """The grant stops downloading, its key too. Revoking it again changes nothing."""
    grant = await _grant(db, grant_id)
    if grant.revoked_at is None:
        grant.revoked_at = clock.now()
        await db.flush()
        audit.record(db, "downloads.grant.revoked", actor=by, target=("downloads.grant", grant.id))


async def _address_of(db: AsyncSession, grant: Grant) -> str | None:
    if grant.email:
        return grant.email
    if grant.user_id is None:
        return None
    found = (await kernel_people.by_ids(db, [grant.user_id])).get(grant.user_id)
    return normal(found.email) if found is not None else None


async def _resend(db: AsyncSession, grants: Sequence[Grant]) -> int:
    """New keys for `grants` (the old links stop), mailed to each address once."""
    titles = {
        row.id: row.title
        for row in (
            await db.scalars(select(File).where(File.id.in_({grant.file_id for grant in grants})))
        ).all()
    }
    by_address: dict[str, list[tuple[str, str]]] = {}
    sent = 0
    for grant in grants:
        address = await _address_of(db, grant)
        if address is None:
            continue
        key, grant.key_hash = _new_key()
        by_address.setdefault(address, []).append((titles[grant.file_id], key))
        sent += 1
    await db.flush()
    for address, made in by_address.items():
        await _mail(db, address, made)
    return sent


async def resend(db: AsyncSession, grant_id: uuid.UUID, *, by: uuid.UUID) -> int:
    """The grant's link mailed again with a new key: 409 `downloads.revoked`,
    409 `downloads.held` while the buyer's bank has the payment, and
    409 `downloads.no_address` when it has no address to go to."""
    grant = await _grant(db, grant_id)
    if grant.revoked_at is not None:
        raise _revoked()
    await _sendable(db, grant)
    sent = await _resend(db, [grant])
    if not sent:
        raise Problem(
            "downloads.no_address", 409, "There's no address to send this purchase's links to."
        )
    audit.record(db, "downloads.grant.resent", actor=by, target=("downloads.grant", grant.id))
    return sent


async def resend_order(db: AsyncSession, order_id: uuid.UUID, *, by: uuid.UUID) -> int:
    """Every standing grant of shop's order mailed again with new keys: 404
    `downloads.nothing_to_send` when the order has none, 409 `downloads.held`
    while the buyer's bank has its payment."""
    grants = list(
        (
            await db.scalars(
                select(Grant)
                .where(Grant.source == order_source(order_id), Grant.revoked_at.is_(None))
                .order_by(Grant.id)
                .with_for_update()
            )
        ).all()
    )
    if not grants:
        raise Problem("downloads.nothing_to_send", 404, "This order has no downloads to send.")
    await _sendable(db, grants[0])
    sent = await _resend(db, grants)
    audit.record(
        db, "downloads.order.resent", actor=by, details={"order_id": str(order_id), "sent": sent}
    )
    return sent


# --- the Rules -------------------------------------------------------------------------------


async def rules(db: AsyncSession) -> dict[str, Any]:
    form = await module_settings.form(db, MODULE)
    return {"version": form["version"], **form["values"]}


async def save_rules(
    db: AsyncSession, *, version: int, changes: dict[str, Any], by: uuid.UUID
) -> None:
    """The Rules saved from the version read, merged with saves since (409
    `kernel.settings_conflict` when both changed one field)."""
    await module_settings.save(
        db, MODULE, changes, version=version, by=by, via="downloads.rules", commit=False
    )


# --- the Dashboard -----------------------------------------------------------------------------


async def used_up_item(db: AsyncSession) -> attention.Item | None:
    """Purchases that used all their downloads lately: "Someone used all their downloads".
    What another module gave is left out: a printed code is meant to run out."""
    since = clock.now() - timedelta(days=USED_UP_DAYS)
    lately = (
        Grant.uses_left == 0,
        Grant.revoked_at.is_(None),
        Grant.used_at >= since,
        Grant.order_number.is_not(None),
    )
    rows = (
        await db.execute(
            select(Grant, File.title, _people.c.display_name, _people.c.email)
            .join(File, File.id == Grant.file_id)
            .outerjoin(_people, _people.c.id == Grant.user_id)
            .where(*lately)
            .order_by(Grant.used_at.desc(), Grant.id)
            .limit(2)
        )
    ).all()
    if not rows:
        return None
    if len(rows) == 1:
        grant, title, display_name, account_email = rows[0]
        who = _customer(grant, display_name, account_email)
        return attention.Item(
            key="downloads.used_up",
            tone="info",
            what="Someone used all their downloads",
            why=f"{who} used all their downloads of {title}. Allow more, or reply from the Inbox.",
            label="Allow more",
            to=f"{ADMIN_PAGE}?grant={grant.id}",
            permission=MANAGE_ACCESS,
        )
    count = await db.scalar(select(func.count()).select_from(Grant).where(*lately))
    return attention.Item(
        key="downloads.used_up",
        tone="info",
        what=f"{count} people used all their downloads",
        why="Allow more on Downloads, or reply from the Inbox.",
        label="Allow more",
        to=ADMIN_PAGE,
        permission=MANAGE_ACCESS,
    )


# --- export and erase --------------------------------------------------------------------------


async def of_source(db: AsyncSession, source: str) -> list[tuple[Grant, str]]:
    """What a source delivered, revoked or not, with each file's title: for its proof."""
    rows = await db.execute(
        select(Grant, File.title)
        .join(File, File.id == Grant.file_id)
        .where(Grant.source == source)
        .order_by(Grant.created_at, Grant.id)
    )
    return [(grant, title) for grant, title in rows]


async def theirs(db: AsyncSession, user_id: uuid.UUID, address: str) -> list[tuple[Grant, str]]:
    """A person's grants, by their account or their address, with each file's title."""
    rows = await db.execute(
        select(Grant, File.title)
        .join(File, File.id == Grant.file_id)
        .where(or_(Grant.user_id == user_id, Grant.email == normal(address)))
        .order_by(Grant.created_at, Grant.id)
    )
    return [(grant, title) for grant, title in rows]


async def forget(db: AsyncSession, user_id: uuid.UUID, address: str) -> None:
    """A person's grants deleted: who bought what goes, and the downloads with it.
    The erasure is kept, without a name or an address, so a purchase they paid
    before it and heard after makes nothing: `FORGOTTEN_DAYS` at least, and
    longer while a delivery enqueued before it may still run, queued while
    downloads is off or dead and retried (`jobs.oldest`, decision 0100)."""
    found = normal(address)
    await db.execute(sa.delete(Grant).where(or_(Grant.user_id == user_id, Grant.email == found)))
    now = clock.now()
    before = now - timedelta(days=FORGOTTEN_DAYS)
    waiting = await jobs.oldest(db, DELIVER)
    if waiting is not None:
        before = min(before, waiting)
    await db.execute(sa.delete(Forgotten).where(Forgotten.erased_at < before))
    db.add(
        Forgotten(
            id=uuid.uuid4(),
            user_id=user_id,
            digest=_digest(found) if found else None,
            erased_at=now,
        )
    )
    await db.flush()


async def joined(db: AsyncSession, user_id: uuid.UUID, confirmed: str | None = None) -> int:
    """`auth.user.verified`: the guest purchases at the address the account just
    confirmed become the account's, so they stay its when it moves, and an
    erasure finds them (CodeRabbit on #221). `confirmed` is the address the
    event names (v2, decision 0079): the account proved it, so it joins though
    the account has moved since. Without it (a v1 delivery), the account's
    confirmed address now. Answers how many."""
    person = (await kernel_people.by_ids(db, [user_id])).get(user_id)
    if person is None:
        return 0
    if confirmed is None:
        if not person.verified:
            return 0
        confirmed = person.email
    joined_ = await db.execute(
        update(Grant)
        .where(Grant.user_id.is_(None), Grant.email == normal(confirmed))
        .values(user_id=user_id)
        .returning(Grant.id)
    )
    return len(joined_.all())
