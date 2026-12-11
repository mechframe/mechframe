"""`kernel.session_live` (decision 0101): whether a session still counts, by
the kernel's own rule, for a module that holds a session's hash rather than a
request, such as community's live socket. It checks; it never touches."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import timedelta

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, session_live
from kernel.auth import sessions
from kernel.auth.models import Session, User, UserRole

pytestmark = pytest.mark.db

HOUR = 3600  # clock.advance takes seconds
DAY = 24 * HOUR


@pytest.fixture(autouse=True)
def _clock() -> Iterator[None]:
    clock.reset()
    yield
    clock.reset()


async def _user(db: AsyncSession, *roles: str) -> User:
    user_id = uuid.uuid4()
    email = f"{user_id.hex[:12]}@site.test"
    user = User(
        id=user_id,
        email=email,
        email_normal=email,
        status="active",
        session_epoch=0,
        role_version=0,
    )
    db.add(user)
    await db.flush()
    for role in roles or ("member",):
        db.add(UserRole(user_id=user_id, role_id=role))
    await db.commit()
    return user


async def _signed_in(db: AsyncSession, user: User) -> Session:
    _, row = await sessions.start(db, user, user_agent="Mozilla/5.0 (Windows NT 10.0) Chrome/131")
    await db.commit()
    return row


async def test_a_live_session_counts_and_asking_doesn_t_touch_it(db: AsyncSession) -> None:
    user = await _user(db)
    row = await _signed_in(db, user)
    seen = row.last_seen_at
    clock.advance(2 * HOUR)
    assert await session_live(db, user.id, row.token_hash)
    await db.refresh(row)
    assert row.last_seen_at == seen


async def test_a_session_idle_past_its_limit_doesn_t_count(db: AsyncSession) -> None:
    """Its stored end is 30 days off, so a check of the end alone passes it."""
    user = await _user(db)
    row = await _signed_in(db, user)
    clock.advance(14 * DAY + 60)
    assert not await session_live(db, user.id, row.token_hash)


async def test_a_member_made_staff_ends_at_staff_limits(db: AsyncSession) -> None:
    """A member's session, then a role: the staff idle limit, 8 hours, holds."""
    user = await _user(db)
    row = await _signed_in(db, user)
    db.add(UserRole(user_id=user.id, role_id="editor"))
    await db.commit()
    clock.advance(8 * HOUR - 60)
    assert await session_live(db, user.id, row.token_hash)
    clock.advance(2 * 60)
    assert not await session_live(db, user.id, row.token_hash)


async def test_an_ended_epoch_a_suspension_or_the_end_passed_doesn_t_count(
    db: AsyncSession,
) -> None:
    for change in ("epoch", "status", "end"):
        user = await _user(db)
        row = await _signed_in(db, user)
        if change == "epoch":
            await db.execute(update(User).where(User.id == user.id).values(session_epoch=1))
        elif change == "status":
            await db.execute(update(User).where(User.id == user.id).values(status="suspended"))
        else:
            await db.execute(
                update(Session)
                .where(Session.id == row.id)
                .values(expires_at=clock.now() - timedelta(minutes=1))
            )
        await db.commit()
        assert not await session_live(db, user.id, row.token_hash), change


async def test_another_account_s_or_an_unknown_hash_doesn_t_count(db: AsyncSession) -> None:
    user, other = await _user(db), await _user(db)
    row = await _signed_in(db, user)
    assert not await session_live(db, other.id, row.token_hash)
    assert not await session_live(db, user.id, "0" * 64)
