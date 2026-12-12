"""`kernel.people` (decision 0105): accounts and roles as a module may read them."""

from __future__ import annotations

import dataclasses
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import people
from kernel.auth import permissions
from kernel.auth.models import Role, RolePermission, User, UserRole

pytestmark = pytest.mark.db

CONFIRMED = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


async def _user(
    db: AsyncSession,
    *roles: str,
    name: str | None = "Ada",
    status: str = "active",
    confirmed: bool = True,
    email: str | None = None,
) -> User:
    user_id = uuid.uuid4()
    address = email or f"{user_id.hex[:12]}@site.test"
    user = User(
        id=user_id,
        email=address,
        email_normal=address.lower(),
        email_verified_at=CONFIRMED if confirmed else None,
        display_name=name,
        status=status,
        session_epoch=0,
        role_version=0,
    )
    db.add(user)
    await db.flush()
    for role in roles:
        db.add(UserRole(user_id=user_id, role_id=role))
    await db.flush()
    return user


async def _role(db: AsyncSession, *permissions: str, name: str = "Artist") -> str:
    role_id = f"r{uuid.uuid4().hex[:12]}"
    db.add(Role(id=role_id, name=name))
    await db.flush()
    for permission in permissions:
        db.add(RolePermission(role_id=role_id, permission=permission))
    await db.flush()
    return role_id


def _permission() -> str:
    return f"probe.item.p{uuid.uuid4().hex[:12]}"


# --- by_ids -----------------------------------------------------------------------------------


async def test_by_ids_answers_each_account_whatever_its_status(db: AsyncSession) -> None:
    ada = await _user(db)
    gone = await _user(db, name=None, status="suspended", confirmed=False)
    found = await people.by_ids(db, [ada.id, gone.id, ada.id, uuid.uuid4()])
    assert set(found) == {ada.id, gone.id}  # an id with no account is left out
    assert found[ada.id] == people.Person(
        ada.id, "Ada", ada.email, CONFIRMED, "active", found[ada.id].created_at
    )
    assert (found[ada.id].active, found[ada.id].verified) == (True, True)
    assert (found[gone.id].display_name, found[gone.id].active, found[gone.id].verified) == (
        None,
        False,
        False,
    )


async def test_a_person_holds_nothing_secret() -> None:
    """The six columns are the promise: no password hash, session epoch or time-out."""
    six = ["id", "display_name", "email", "email_verified_at", "status", "created_at"]
    assert [each.name for each in dataclasses.fields(people.Person)] == six
    assert list(people.accounts.c.keys()) == six


async def test_no_ids_ask_the_database_nothing(db: AsyncSession) -> None:
    assert await people.by_ids(db, []) == {}
    assert await people.roles(db, []) == {}
    assert await people.holding(db, _permission(), ids=[]) == []


# --- at_address -------------------------------------------------------------------------------


async def test_at_address_finds_a_confirmed_address_alone(db: AsyncSession) -> None:
    stem = uuid.uuid4().hex[:12]
    ada = await _user(db, email=f"Ada.{stem}@Site.test")
    await _user(db, email=f"new.{stem}@site.test", confirmed=False)
    found = await people.at_address(db, f"  ada.{stem}@SITE.test ")
    assert found is not None
    assert found.id == ada.id
    assert await people.at_address(db, f"new.{stem}@site.test") is None
    assert await people.at_address(db, f"nobody.{stem}@site.test") is None
    assert await people.at_address(db, "") is None


# --- can, holding and roles -------------------------------------------------------------------


async def test_can_is_an_owner_or_a_role_that_grants_it(db: AsyncSession) -> None:
    permission = _permission()
    writer = await _role(db, permission)
    owner, holder, member = (
        await _user(db, "owner"),
        await _user(db, writer),
        await _user(db, "member"),
    )
    for user_id, may in ((owner.id, True), (holder.id, True), (member.id, False)):
        assert await people.can(db, user_id, permission) is may
        assert await permissions.can(db, user_id, permission) is may  # require_permission's own
    assert not await people.can(db, uuid.uuid4(), permission)


async def test_holding_is_every_active_holder_once(db: AsyncSession) -> None:
    permission = _permission()
    first, second = await _role(db, permission), await _role(db, permission)
    other = await _role(db, _permission())
    owner = await _user(db, "owner")
    both = await _user(db, first, second)
    suspended = await _user(db, first, status="suspended")
    without = await _user(db, other, "member")
    ids = [owner.id, both.id, suspended.id, without.id]
    held = await people.holding(db, permission, ids=ids)
    assert sorted(each.id for each in held) == sorted([owner.id, both.id])
    everyone = [each.id for each in await people.holding(db, permission)]
    assert everyone.count(both.id) == 1
    assert owner.id in everyone
    assert suspended.id not in everyone
    assert without.id not in everyone


async def test_roles_answers_each_account_s_roles_by_name(db: AsyncSession) -> None:
    artist = await _role(db, name="Artist")
    ada, none = await _user(db, artist, "member"), await _user(db)
    found = await people.roles(db, [ada.id, none.id, uuid.uuid4()])
    assert found == {ada.id: {artist: "Artist", "member": "Member"}}


# --- accounts and holders, for a module's own query -------------------------------------------


async def test_accounts_and_holders_join_a_module_s_own_query(db: AsyncSession) -> None:
    artist = await _role(db)
    ben, ada = await _user(db, artist, name="Ben"), await _user(db, artist, name="Ada")
    fan = await _user(db, "member")
    mine = people.accounts.c.id.in_([ben.id, ada.id, fan.id])
    named = await db.scalars(
        select(people.accounts.c.display_name)
        .where(mine, people.accounts.c.id.in_(people.holders(artist)))
        .order_by(people.accounts.c.display_name)
    )
    assert list(named) == ["Ada", "Ben"]
    others = select(func.count()).where(mine, people.accounts.c.id.not_in(people.holders()))
    assert await db.scalar(others) == 3  # no roles: nobody holds one
