"""kernel.uploads, uploads straight to the bucket (decision 0080; contract
`dev plans/contracts/video-and-players.md` §2 A), against moto as the store
and a real Postgres for the tickets.

The browser's PUT is `requests.put` to the ticket's link, which moto answers
as R2 would, though it checks no signature (test_storage_live.py does that
against a real store)."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from moto import mock_aws
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, email, jobs, storage, uploads
from kernel.auth.models import User
from kernel.config import reset_config
from kernel.db import Database
from kernel.errors import Problem
from kernel.models import Upload

from .test_storage import ENDPOINT, KEY_ID, MP4, PRIVATE, PUBLIC, SECRET, _configure

pytestmark = pytest.mark.db

KEY = "probe/videos/{}.mp4"


def _is_mp4(head: bytes) -> bool:
    return head[4:8] == b"ftyp"


@pytest.fixture(autouse=True)
def _fresh() -> Any:
    """The clock and the config as they were: `s3` sets storage up only for its test."""
    clock.reset()
    reset_config()
    storage._client.cache_clear()
    yield
    clock.reset()
    reset_config()
    storage._client.cache_clear()


@pytest.fixture
def s3(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """Both buckets, empty, in a fresh moto, as test_storage.py's `s3`."""
    _configure(monkeypatch)
    with mock_aws():
        client = storage._client(ENDPOINT, "auto", KEY_ID, SECRET)
        for bucket in (PRIVATE, PUBLIC):
            client.create_bucket(
                Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "auto"}
            )
        yield client


async def _user(db: AsyncSession) -> User:
    user_id = uuid.uuid4()
    address = f"{user_id.hex[:12]}@site.test"
    user = User(
        id=user_id,
        email=address,
        email_normal=address,
        email_verified_at=clock.now(),
        session_epoch=0,
        role_version=0,
    )
    db.add(user)
    await db.commit()
    return user


async def _begin(
    db: AsyncSession, user: User, *, size: int = len(MP4), **extra: Any
) -> uploads.Ticket:
    fields: dict[str, Any] = {
        "module": "probe",
        "key": KEY.format(uuid.uuid4()),
        "content_type": "video/mp4",
        "size": size,
        "max_bytes": 500 * 1024 * 1024,
        "public": True,
        "filename": "Clip.mp4",
        "by": user.id,
        **extra,
    }
    ticket = await uploads.begin(db, **fields)
    await db.commit()
    return ticket


async def _put(ticket: uploads.Ticket, data: bytes = MP4) -> None:
    answer = await asyncio.to_thread(
        requests.put, ticket.url, data=data, headers=ticket.headers, timeout=10
    )
    assert answer.status_code == 200


async def _key(db: AsyncSession, ticket: uploads.Ticket) -> str | None:
    return await db.scalar(select(Upload.key).where(Upload.id == ticket.id))


async def _spent(db: AsyncSession, ticket: uploads.Ticket) -> bool:
    db.expunge_all()
    return await db.scalar(select(Upload.finished_at).where(Upload.id == ticket.id)) is not None


def _held(ticket: uploads.Ticket) -> str:
    """Where the browser's PUT lands: the ticket's own key, never the module's."""
    return uploads.holding_key("probe", ticket.id)


def _problem(info: pytest.ExceptionInfo[Problem], code: str, status: int) -> None:
    assert (info.value.code, info.value.status) == (code, status)


async def test_a_file_goes_straight_to_the_bucket_and_is_finished(
    s3: Any, db: AsyncSession
) -> None:
    user = await _user(db)
    ticket = await _begin(db, user)
    key = await _key(db, ticket)
    assert key is not None
    assert key.startswith("probe/videos/")
    assert ticket.headers["Content-Type"] == "video/mp4"
    assert ticket.headers["Content-Disposition"].startswith("attachment")
    assert ticket.expires_at - clock.now() > timedelta(hours=23)
    assert f"/{PUBLIC}/probe/uploads/{ticket.id}?" in ticket.url  # not the module's key

    await _put(ticket)
    landed = await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)
    await db.commit()
    # The name `begin` signed into the download comes back with it (media 0.2.0's file name).
    assert landed == uploads.Landed(key, len(MP4), "video/mp4", True, "Clip.mp4")
    assert await _spent(db, ticket)  # kept, spent, until the prune
    assert await storage.head(key, public=True) is not None  # the file is the module's
    assert await storage.head(_held(ticket), public=True) is not None  # the prune's
    with pytest.raises(Problem) as again:
        await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)
    _problem(again, "kernel.upload_not_found", 404)


async def test_a_finish_rolled_back_can_be_finished_again(s3: Any, db: AsyncSession) -> None:
    # Its transaction may roll back after finish answered (Codex on #178): the ticket
    # holds again, and what landed is still there to copy.
    user = await _user(db)
    by = user.id  # a rollback expires the row: read it once, before
    ticket = await _begin(db, user)
    await _put(ticket)
    await uploads.finish(db, ticket.id, module="probe", by=by, looks_like=_is_mp4)
    await db.rollback()
    assert not await _spent(db, ticket)
    landed = await uploads.finish(db, ticket.id, module="probe", by=by, looks_like=_is_mp4)
    await db.commit()
    assert await _spent(db, ticket)
    assert await storage.head(landed.key, public=True) is not None


async def test_begin_takes_only_a_key_that_holds_nothing(s3: Any, db: AsyncSession) -> None:
    # The prune deletes an unspent ticket's key, so it must never be one the module keeps.
    user = await _user(db)
    key = KEY.format(uuid.uuid4())
    await storage.put(key, MP4, content_type="video/mp4", public=True)
    with pytest.raises(ValueError, match="taken"):
        await _begin(db, user, key=key)


async def test_a_put_sent_again_after_finish_never_reaches_the_file(
    s3: Any, db: AsyncSession
) -> None:
    # The link works until it runs out, finished or not (Codex on #178): what it sends
    # after the check lands on the ticket's own key, which the module never serves.
    user = await _user(db)
    ticket = await _begin(db, user)
    await _put(ticket)
    landed = await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)
    await db.commit()
    other = b"<html>" + MP4[6:]  # the same length and type, other bytes
    await _put(ticket, other)
    kept = await storage.get(landed.key, public=True)
    assert kept is not None
    assert kept.data == MP4


async def test_a_file_over_its_limit_is_refused_before_any_link(
    s3: Any, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _user(db)
    with pytest.raises(Problem) as over:
        await _begin(db, user, size=101, max_bytes=100)
    _problem(over, "kernel.upload_too_large", 413)
    monkeypatch.setenv("STORAGE_MAX_BYTES", "50")
    reset_config()
    with pytest.raises(Problem) as past_storage:
        await _begin(db, user, size=60, max_bytes=100)
    _problem(past_storage, "kernel.upload_too_large", 413)


async def test_a_callers_mistake_is_a_value_error(s3: Any, db: AsyncSession) -> None:
    user = await _user(db)
    with pytest.raises(ValueError, match="module's own id"):
        await _begin(db, user, key="media/videos/a.mp4")
    with pytest.raises(ValueError, match="max_bytes"):
        await _begin(db, user, max_bytes=uploads.MAX_DIRECT_BYTES + 1)
    with pytest.raises(ValueError, match="size"):
        await _begin(db, user, size=0)


async def test_with_storage_off_nothing_is_begun(db: AsyncSession) -> None:
    reset_config()
    user = await _user(db)
    with pytest.raises(Problem) as off:
        await _begin(db, user)
    _problem(off, "kernel.storage_off", 503)


async def test_only_its_own_person_and_module_finish_a_ticket_in_time(
    s3: Any, db: AsyncSession
) -> None:
    owner, other = await _user(db), await _user(db)
    ticket = await _begin(db, owner)
    await _put(ticket)
    for module, by in (("probe", other.id), ("media", owner.id)):
        with pytest.raises(Problem) as refused:
            await uploads.finish(db, ticket.id, module=module, by=by, looks_like=_is_mp4)
        _problem(refused, "kernel.upload_not_found", 404)
    with pytest.raises(Problem) as unknown:
        await uploads.finish(db, uuid.uuid4(), module="probe", by=owner.id, looks_like=_is_mp4)
    _problem(unknown, "kernel.upload_not_found", 404)
    clock.advance(uploads.TICKET_HOURS * 3600 + 1)
    with pytest.raises(Problem) as expired:
        await uploads.finish(db, ticket.id, module="probe", by=owner.id, looks_like=_is_mp4)
    _problem(expired, "kernel.upload_not_found", 404)


async def test_a_ticket_with_nothing_landed_is_kept(s3: Any, db: AsyncSession) -> None:
    user = await _user(db)
    ticket = await _begin(db, user)
    with pytest.raises(Problem) as missing:
        await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)
    _problem(missing, "kernel.upload_missing", 409)
    await db.rollback()
    assert await _key(db, ticket) is not None  # the PUT may still come


@pytest.mark.parametrize("what", ["size", "type", "bytes"])
async def test_what_landed_must_be_what_was_signed(s3: Any, db: AsyncSession, what: str) -> None:
    user = await _user(db)
    ticket = await _begin(db, user)
    key = await _key(db, ticket)
    assert key is not None
    held = _held(ticket)
    # moto checks no signature, so a different file can land, as a store that
    # doesn't sign the length would let it.
    if what == "size":
        s3.put_object(Bucket=PUBLIC, Key=held, Body=MP4 + b"more", ContentType="video/mp4")
    elif what == "type":
        s3.put_object(Bucket=PUBLIC, Key=held, Body=MP4, ContentType="text/html")
    else:
        s3.put_object(Bucket=PUBLIC, Key=held, Body=b"<html>" + MP4[6:], ContentType="video/mp4")
    with pytest.raises(Problem) as mismatch:
        await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)
    _problem(mismatch, "kernel.upload_mismatch", 422)
    # Both copies are gone at once.
    assert await storage.head(key, public=True) is None
    assert await storage.head(held, public=True) is None


async def test_key_of_answers_its_own_person_and_module_alone(s3: Any, db: AsyncSession) -> None:
    """What a module asks before it cancels: which file the ticket is for (decision 0105)."""
    user, other = await _user(db), await _user(db)
    ticket = await _begin(db, user)
    key = await _key(db, ticket)
    assert key is not None
    assert await uploads.key_of(db, ticket.id, module="probe", by=user.id) == key
    assert await uploads.key_of(db, ticket.id, module="probe", by=other.id) is None
    assert await uploads.key_of(db, ticket.id, module="media", by=user.id) is None
    assert await uploads.key_of(db, uuid.uuid4(), module="probe", by=user.id) is None


async def test_a_cancel_takes_the_file_and_the_ticket(s3: Any, db: AsyncSession) -> None:
    user = await _user(db)
    ticket = await _begin(db, user)
    key = await _key(db, ticket)
    assert key is not None
    await _put(ticket)
    with pytest.raises(Problem) as others:
        await uploads.cancel(db, ticket.id, module="probe", by=uuid.uuid4())
    _problem(others, "kernel.upload_not_found", 404)
    await uploads.cancel(db, ticket.id, module="probe", by=user.id)
    await db.commit()
    assert await storage.head(_held(ticket), public=True) is None
    assert await storage.head(key, public=True) is None
    assert await _spent(db, ticket)  # kept for the prune, as its link may still be used
    with pytest.raises(Problem) as cancelled:
        await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)
    _problem(cancelled, "kernel.upload_not_found", 404)


def _context(database: Database) -> jobs.Context:
    return jobs.Context(uuid.uuid4(), uploads.PRUNE.name, 1, database, email.LogMailer())


async def test_the_prune_takes_expired_tickets_and_their_files(
    s3: Any, db: AsyncSession, database: Database
) -> None:
    user = await _user(db)
    old, finished, fresh = await _begin(db, user), await _begin(db, user), await _begin(db, user)
    for ticket in (old, finished, fresh):
        await _put(ticket)
    landed = await uploads.finish(db, finished.id, module="probe", by=user.id, looks_like=_is_mp4)
    await db.commit()
    await _put(finished)  # sent again after its finish
    for ticket in (old, finished):
        stale = await db.get(Upload, ticket.id)
        assert stale is not None
        stale.expires_at = clock.now() - timedelta(seconds=1)
    await db.commit()

    await uploads.PRUNE.run(_context(database), {})
    db.expunge_all()
    for ticket in (old, finished):
        assert await _key(db, ticket) is None
        assert await storage.head(_held(ticket), public=True) is None
    assert await storage.head(landed.key, public=True) is not None  # the module's file stays
    assert await _key(db, fresh) is not None
    assert await storage.head(_held(fresh), public=True) is not None


async def test_the_prune_keeps_a_spent_ticket_until_its_day_is_out(
    s3: Any, db: AsyncSession, database: Database
) -> None:
    # A PUT may start in its link's last second and land long after (Codex on #178):
    # the ticket stays until its day is out, so what lands late is still the prune's.
    user = await _user(db)
    ticket = await _begin(db, user)
    await _put(ticket)
    landed = await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)
    await db.commit()
    clock.advance(uploads.LINK_SECONDS + 1)
    await uploads.PRUNE.run(_context(database), {})
    db.expunge_all()
    assert await _key(db, ticket) is not None
    await _put(ticket, b"<html>" + MP4[6:])  # landing late, after the link ran out

    clock.advance(uploads.TICKET_HOURS * 3600)
    await uploads.PRUNE.run(_context(database), {})
    db.expunge_all()
    assert await _key(db, ticket) is None
    assert await storage.head(_held(ticket), public=True) is None
    kept = await storage.get(landed.key, public=True)
    assert kept is not None
    assert kept.data == MP4


async def test_a_cancel_after_a_finish_rolled_back_takes_its_copy(
    s3: Any, db: AsyncSession
) -> None:
    # The ticket was never spent, and begin took an empty key: the copy is nobody's.
    user = await _user(db)
    by = user.id  # a rollback expires the row: read it once, before
    ticket = await _begin(db, user)
    await _put(ticket)
    landed = await uploads.finish(db, ticket.id, module="probe", by=by, looks_like=_is_mp4)
    await db.rollback()
    await uploads.cancel(db, ticket.id, module="probe", by=by)
    await db.commit()
    assert await storage.head(landed.key, public=True) is None
    assert await storage.head(_held(ticket), public=True) is None


async def test_the_prune_takes_the_copy_of_a_finish_rolled_back(
    s3: Any, db: AsyncSession, database: Database
) -> None:
    # Nobody finished it again: the copy at the module's key is nobody's.
    user = await _user(db)
    by = user.id  # a rollback expires the row: read it once, before
    ticket = await _begin(db, user)
    await _put(ticket)
    landed = await uploads.finish(db, ticket.id, module="probe", by=by, looks_like=_is_mp4)
    await db.rollback()
    clock.advance(uploads.LINK_SECONDS + 1)
    await uploads.PRUNE.run(_context(database), {})
    assert await storage.head(landed.key, public=True) is not None  # unspent, its day not out

    clock.advance(uploads.TICKET_HOURS * 3600)
    await uploads.PRUNE.run(_context(database), {})
    db.expunge_all()
    assert await _key(db, ticket) is None
    assert await storage.head(_held(ticket), public=True) is None
    assert await storage.head(landed.key, public=True) is None


async def test_the_prune_waits_while_storage_is_off(db: AsyncSession, database: Database) -> None:
    user = await _user(db)
    row = Upload(
        module="probe",
        key=KEY.format(uuid.uuid4()),
        content_type="video/mp4",
        size=10,
        public=True,
        uploaded_by=user.id,
        created_at=clock.now() - timedelta(days=2),
        expires_at=clock.now() - timedelta(days=1),
    )
    db.add(row)
    await db.commit()
    await uploads.PRUNE.run(_context(database), {})
    db.expunge_all()
    assert await db.scalar(select(Upload.id).where(Upload.id == row.id)) == row.id


def test_the_kernel_exports_uploads_and_runs_its_prune() -> None:
    import kernel
    from kernel.app import KERNEL_JOBS

    assert kernel.uploads is uploads
    assert "uploads" in kernel.__all__
    assert uploads.PRUNE in KERNEL_JOBS


# --- a big file, in parts (decision 0115, contract `dev plans/contracts/uploads-in-parts.md`) ---

#: The least any part but the last may be, at R2 and in moto.
PART = 5 * 1024 * 1024
#: Two whole parts and a short one.
BIG = MP4 + b"\x01" * (2 * PART + 700 - len(MP4))


@pytest.fixture
def small_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(uploads, "PART_BYTES", PART)


async def _send(
    db: AsyncSession, ticket: uploads.Ticket, by: uuid.UUID, *numbers: int, data: bytes = BIG
) -> None:
    links = await uploads.part_links(db, ticket.id, module="probe", by=by, numbers=list(numbers))
    assert [link.number for link in links] == list(numbers)
    for link in links:
        piece = data[(link.number - 1) * PART : link.number * PART]
        answer = await asyncio.to_thread(requests.put, link.url, data=piece, timeout=20)
        assert answer.status_code == 200


def _unfinished(client: Any, bucket: str = PUBLIC) -> int:
    """How many uploads in parts the bucket still holds."""
    return len(client.list_multipart_uploads(Bucket=bucket).get("Uploads", []))


async def test_a_big_file_goes_in_parts_and_is_joined_at_its_key(
    s3: Any, db: AsyncSession, small_parts: None
) -> None:
    user = await _user(db)
    ticket = await _begin(db, user, size=len(BIG), parts=True)
    assert ticket.parts == uploads.Parts(PART, 3)
    assert ticket.url is None
    assert ticket.headers == {}
    await _send(db, ticket, user.id, 3, 1)
    await _send(db, ticket, user.id, 2)
    landed = await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)
    await db.commit()
    key = await _key(db, ticket)
    assert landed == uploads.Landed(str(key), len(BIG), "video/mp4", True, "Clip.mp4")
    kept = await storage.get(landed.key, public=True)
    assert kept is not None
    assert kept.data == BIG
    assert _unfinished(s3) == 0
    assert await storage.head(_held(ticket), public=True) is None  # no second copy


async def test_only_a_module_that_asks_gets_parts_and_only_past_one(
    s3: Any, db: AsyncSession, small_parts: None
) -> None:
    # A module from before parts calls `begin` as it did, on this kernel too: one PUT.
    user = await _user(db)
    before = await _begin(db, user, size=len(BIG))
    small = await _begin(db, user, size=PART, parts=True)
    for ticket in (before, small):
        assert ticket.parts is None
        assert ticket.url is not None
        with pytest.raises(Problem) as whole:
            await uploads.part_links(db, ticket.id, module="probe", by=user.id, numbers=[1])
        _problem(whole, "kernel.upload_part", 422)
    assert _unfinished(s3) == 0


def _runs_out(url: str) -> datetime:
    signed = parse_qs(urlsplit(url).query)
    at = datetime.strptime(signed["X-Amz-Date"][0], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    return at + timedelta(seconds=int(signed["X-Amz-Expires"][0]))


async def test_a_part_link_runs_out_and_is_asked_for_again(
    s3: Any, db: AsyncSession, small_parts: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The signer reads the computer's clock, so it's given the kernel's, which this test moves.
    monkeypatch.setattr(
        "botocore.auth.get_current_datetime", lambda: clock.now().replace(tzinfo=None)
    )
    user = await _user(db)
    ticket = await _begin(db, user, size=len(BIG), parts=True)
    (first,) = await uploads.part_links(db, ticket.id, module="probe", by=user.id, numbers=[3])
    clock.advance(uploads.LINK_SECONDS + 1)
    assert _runs_out(first.url) < clock.now()
    (again,) = await uploads.part_links(db, ticket.id, module="probe", by=user.id, numbers=[3])
    assert _runs_out(again.url) > clock.now()


@pytest.mark.parametrize("numbers", [[], [0], [4], [1, 1], list(range(1, 10))])
async def test_only_the_tickets_own_parts_are_linked(
    s3: Any, db: AsyncSession, small_parts: None, numbers: list[int]
) -> None:
    user = await _user(db)
    ticket = await _begin(db, user, size=len(BIG), parts=True)
    with pytest.raises(Problem) as refused:
        await uploads.part_links(db, ticket.id, module="probe", by=user.id, numbers=numbers)
    _problem(refused, "kernel.upload_part", 422)


async def test_only_its_own_person_and_module_link_a_part_in_time(
    s3: Any, db: AsyncSession, small_parts: None
) -> None:
    owner, other = await _user(db), await _user(db)
    ticket = await _begin(db, owner, size=len(BIG), parts=True)
    for module, by in (("probe", other.id), ("media", owner.id)):
        with pytest.raises(Problem) as refused:
            await uploads.part_links(db, ticket.id, module=module, by=by, numbers=[1])
        _problem(refused, "kernel.upload_not_found", 404)
    clock.advance(uploads.TICKET_HOURS * 3600 + 1)
    with pytest.raises(Problem) as expired:
        await uploads.part_links(db, ticket.id, module="probe", by=owner.id, numbers=[1])
    _problem(expired, "kernel.upload_not_found", 404)


async def test_a_finish_names_the_parts_that_never_came(
    s3: Any, db: AsyncSession, small_parts: None
) -> None:
    user = await _user(db)
    by = user.id
    ticket = await _begin(db, user, size=len(BIG), parts=True)
    await _send(db, ticket, by, 1)
    # A part of another length isn't the part (moto checks no signature).
    links = await uploads.part_links(db, ticket.id, module="probe", by=by, numbers=[3])
    await asyncio.to_thread(requests.put, links[0].url, data=b"short", timeout=10)
    with pytest.raises(Problem) as missing:
        await uploads.finish(db, ticket.id, module="probe", by=by, looks_like=_is_mp4)
    _problem(missing, "kernel.upload_missing", 409)
    assert missing.value.extra == {"missing": [2, 3]}
    await db.rollback()
    await _send(db, ticket, by, 2, 3)  # only those, and the same ticket finishes
    landed = await uploads.finish(db, ticket.id, module="probe", by=by, looks_like=_is_mp4)
    await db.commit()
    kept = await storage.get(landed.key, public=True)
    assert kept is not None
    assert kept.data == BIG


async def test_a_finish_in_parts_rolled_back_can_be_finished_again(
    s3: Any, db: AsyncSession, small_parts: None
) -> None:
    user = await _user(db)
    by = user.id
    ticket = await _begin(db, user, size=len(BIG), parts=True)
    await _send(db, ticket, by, 1, 2, 3)
    await uploads.finish(db, ticket.id, module="probe", by=by, looks_like=_is_mp4)
    await db.rollback()
    landed = await uploads.finish(db, ticket.id, module="probe", by=by, looks_like=_is_mp4)
    await db.commit()
    assert await _spent(db, ticket)
    assert await storage.head(landed.key, public=True) is not None


async def test_a_join_whose_answer_was_lost_still_finishes(
    s3: Any, db: AsyncSession, small_parts: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The store joined the parts and its answer never came: a second try says there's no
    # such upload, though the file is there.
    user = await _user(db)
    ticket = await _begin(db, user, size=len(BIG), parts=True)
    await _send(db, ticket, user.id, 1, 2, 3)
    join = storage.join_parts

    async def lost(*args: Any, **kwargs: Any) -> None:
        await join(*args, **kwargs)
        raise storage.StorageError("Couldn't reach the store.")

    monkeypatch.setattr(storage, "join_parts", lost)
    landed = await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)
    assert landed.size == len(BIG)


async def test_another_file_at_the_key_isnt_taken_for_the_joined_parts(
    s3: Any, db: AsyncSession, small_parts: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # `begin` took an empty key; something else was written there since (cubic on #291).
    user = await _user(db)
    by = user.id
    ticket = await _begin(db, user, size=len(BIG), parts=True)
    await db.commit()
    key = await uploads.key_of(db, ticket.id, module="probe", by=by)
    s3.put_object(Bucket=PUBLIC, Key=key, Body=BIG, ContentType="video/mp4")
    with pytest.raises(Problem) as early:
        await uploads.finish(db, ticket.id, module="probe", by=by, looks_like=_is_mp4)
    _problem(early, "kernel.upload_missing", 409)
    assert early.value.extra == {"missing": [1, 2, 3]}
    await _send(db, ticket, by, 1, 2, 3)

    async def refused(*args: Any, **kwargs: Any) -> None:
        raise storage.StorageError("The store refused.")

    with monkeypatch.context() as patch:
        patch.setattr(storage, "join_parts", refused)
        with pytest.raises(storage.StorageError):
            await uploads.finish(db, ticket.id, module="probe", by=by, looks_like=_is_mp4)


async def test_a_join_that_fails_is_the_stores_failure(
    s3: Any, db: AsyncSession, small_parts: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _user(db)
    ticket = await _begin(db, user, size=len(BIG), parts=True)
    await _send(db, ticket, user.id, 1, 2, 3)

    async def refused(*args: Any, **kwargs: Any) -> None:
        raise storage.StorageError("The store refused.")

    monkeypatch.setattr(storage, "join_parts", refused)
    with pytest.raises(storage.StorageError):
        await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)


async def test_parts_that_make_another_kind_of_file_are_deleted(
    s3: Any, db: AsyncSession, small_parts: None
) -> None:
    user = await _user(db)
    ticket = await _begin(db, user, size=len(BIG), parts=True)
    key = await _key(db, ticket)
    assert key is not None
    await _send(db, ticket, user.id, 1, 2, 3, data=b"<html>" + BIG[6:])
    with pytest.raises(Problem) as mismatch:
        await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)
    _problem(mismatch, "kernel.upload_mismatch", 422)
    assert await storage.head(key, public=True) is None


async def test_a_cancel_leaves_no_parts(s3: Any, db: AsyncSession, small_parts: None) -> None:
    user = await _user(db)
    ticket = await _begin(db, user, size=len(BIG), parts=True)
    await _send(db, ticket, user.id, 1)
    assert _unfinished(s3) == 1
    await uploads.cancel(db, ticket.id, module="probe", by=user.id)
    await db.commit()
    assert _unfinished(s3) == 0
    with pytest.raises(Problem) as cancelled:
        await uploads.part_links(db, ticket.id, module="probe", by=user.id, numbers=[2])
    _problem(cancelled, "kernel.upload_not_found", 404)


async def test_the_prune_leaves_no_parts_and_keeps_a_finished_file(
    s3: Any, db: AsyncSession, database: Database, small_parts: None
) -> None:
    user = await _user(db)
    left = await _begin(db, user, size=len(BIG), parts=True)
    finished = await _begin(db, user, size=len(BIG), parts=True)
    await _send(db, left, user.id, 1)
    await _send(db, finished, user.id, 1, 2, 3)
    landed = await uploads.finish(db, finished.id, module="probe", by=user.id, looks_like=_is_mp4)
    await db.commit()
    clock.advance(uploads.TICKET_HOURS * 3600 + 1)
    await uploads.PRUNE.run(_context(database), {})
    db.expunge_all()
    assert _unfinished(s3) == 0
    for ticket in (left, finished):
        assert await _key(db, ticket) is None
    assert await storage.head(landed.key, public=True) is not None


async def test_parts_the_store_cleared_are_an_upload_run_out(
    s3: Any, db: AsyncSession, small_parts: None
) -> None:
    # A bucket's own clean-up rule may take unfinished parts: sending more can't help.
    user = await _user(db)
    ticket = await _begin(db, user, size=len(BIG), parts=True)
    key = await _key(db, ticket)
    (held,) = s3.list_multipart_uploads(Bucket=PUBLIC)["Uploads"]
    s3.abort_multipart_upload(Bucket=PUBLIC, Key=key, UploadId=held["UploadId"])
    with pytest.raises(Problem) as gone:
        await uploads.finish(db, ticket.id, module="probe", by=user.id, looks_like=_is_mp4)
    _problem(gone, "kernel.upload_not_found", 404)
