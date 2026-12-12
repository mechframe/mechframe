"""Accounts and roles as a module may read them (SPEC.md section 6; decision
0105; contract `dev plans/contracts/kernel-people.md`).

    found = await people.by_ids(db, [post.author_id])
    writers = await people.holding(db, "blog.post.write")

A module never names the kernel's tables: it asks here, so the kernel may
change them. This only reads.

- **`by_ids`, `at_address`, `can`, `holding` and `roles`** answer the common
  questions. No ids ask the database nothing.
- **`accounts` and `holders`** are for a module's own query, where a page is
  sorted or searched by a person's name and so can't be put together in
  Python: `select(Grant, people.accounts.c.display_name).outerjoin(
  people.accounts, people.accounts.c.id == Grant.user_id)`.
- **Six columns are the promise,** `Person`'s: never the password hash, the
  session epoch or a time-out.
- **An address is the person's own.** A name shown to the public is the
  module's choice, and never an address.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel.auth.accounts import normal_email
from kernel.auth.models import Role, RolePermission, User, UserRole
from kernel.auth.permissions import OWNER

_COLUMNS = (
    User.id,
    User.display_name,
    User.email,
    User.email_verified_at,
    User.status,
    User.created_at,
)

#: Every account, whatever its status, as `Person`'s six columns: for a join in a module's own query.
accounts = select(*_COLUMNS).subquery("people")


@dataclass(frozen=True)
class Person:
    """An account, as a module may read it."""

    id: uuid.UUID
    #: What they chose to be called, or None.
    display_name: str | None
    email: str
    email_verified_at: datetime | None
    status: str
    created_at: datetime

    @property
    def active(self) -> bool:
        """Not suspended, deleting or deleted."""
        return self.status == "active"

    @property
    def verified(self) -> bool:
        """Whether they confirmed their address."""
        return self.email_verified_at is not None


def holders(*roles: str) -> Select[uuid.UUID]:
    """The ids of the accounts holding any of `roles`, whatever their status: for
    a filter in a module's own query (`accounts.c.id.in_(holders("editor"))`).
    An account holding two of them is there twice. No roles: nobody."""
    return select(UserRole.user_id).where(UserRole.role_id.in_(roles))


def _granted(permission: str) -> Select[uuid.UUID]:
    """The ids of the accounts holding `permission`: an owner's, or one with a
    role that grants it (SPEC.md 14.8; overrides are per resource, so they play
    no part)."""
    granting = select(RolePermission.role_id).where(RolePermission.permission == permission)
    return select(UserRole.user_id).where(
        or_(UserRole.role_id == OWNER, UserRole.role_id.in_(granting))
    )


async def by_ids(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Person]:
    """Each account by its id, whatever its status; an id with no account is left out."""
    wanted = set(ids)
    if not wanted:
        return {}
    rows = await db.execute(select(*_COLUMNS).where(User.id.in_(wanted)))
    return {row.id: Person(*row) for row in rows}


async def at_address(db: AsyncSession, address: str) -> Person | None:
    """The account whose confirmed address is `address`, however it's typed. An
    address nobody confirmed is nobody's: whoever typed it may not own it."""
    row = (
        await db.execute(
            select(*_COLUMNS).where(
                User.email_normal == normal_email(address), User.email_verified_at.is_not(None)
            )
        )
    ).one_or_none()
    return None if row is None else Person(*row)


async def can(db: AsyncSession, user_id: uuid.UUID, permission: str) -> bool:
    """Whether the account holds `permission` on the site as a whole, as
    `require_permission` decides it, for code with no request. It doesn't ask
    whether the account is active."""
    held = _granted(permission).where(UserRole.user_id == user_id)
    return bool(await db.scalar(select(held.exists())))


async def holding(
    db: AsyncSession, permission: str, ids: Iterable[uuid.UUID] | None = None
) -> list[Person]:
    """Every active account holding `permission`, each once, in id order: an
    owner, or anyone with a role that grants it. With `ids`, only those among them."""
    query = select(*_COLUMNS).where(User.status == "active", User.id.in_(_granted(permission)))
    if ids is not None:
        wanted = set(ids)
        if not wanted:
            return []
        query = query.where(User.id.in_(wanted))
    return [Person(*row) for row in await db.execute(query.order_by(User.id))]


async def roles(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict[str, str]]:
    """Each account's roles as `{id: name}`; one that holds none is left out."""
    wanted = set(ids)
    if not wanted:
        return {}
    rows = await db.execute(
        select(UserRole.user_id, Role.id, Role.name)
        .join(Role, Role.id == UserRole.role_id)
        .where(UserRole.user_id.in_(wanted))
        .order_by(UserRole.user_id, Role.id)
    )
    found: dict[uuid.UUID, dict[str, str]] = {}
    for user_id, role_id, name in rows:
        found.setdefault(user_id, {})[role_id] = name
    return found
