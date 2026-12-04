"""What community hears (SPEC.md section 11): it emits nothing.

- `kernel.content.published`: a card in each open channel that announces the
  thing's type, once per channel and thing (`service.announce`), whatever
  module gave it; a delivery tried again adds none.
- `auth.user.suspended`, `auth.user.role_changed` and `auth.user.deleted`: the
  person's live sockets close on every web process (`service.close_sockets`),
  so a socket never keeps showing what they may no longer read; a socket that
  comes back asks for a new ticket and is checked again.
"""

from __future__ import annotations

from community import service
from kernel import events, jobs


async def _announce(ctx: jobs.Context, event: events.Event) -> None:
    heard = event.parse(events.ContentPublished)
    async with ctx.sessions() as db:
        if await service.announce(db, heard.type, heard.id):
            await db.commit()


async def _suspended(ctx: jobs.Context, event: events.Event) -> None:
    heard = event.parse(events.UserSuspended)
    async with ctx.sessions() as db:
        await service.close_sockets(db, heard.user_id)
        await db.commit()


async def _roles(ctx: jobs.Context, event: events.Event) -> None:
    heard = event.parse(events.UserRoleChanged)
    async with ctx.sessions() as db:
        await service.close_sockets(db, heard.user_id)
        await db.commit()


async def _deleted(ctx: jobs.Context, event: events.Event) -> None:
    heard = event.parse(events.UserDeleted)
    async with ctx.sessions() as db:
        await service.close_sockets(db, heard.user_id)
        await db.commit()


ANNOUNCE = events.on("kernel.content.published", "community.announce")(_announce)
SUSPENDED = events.on("auth.user.suspended", "community.close_suspended")(_suspended)
ROLES = events.on("auth.user.role_changed", "community.close_roles_changed")(_roles)
DELETED = events.on("auth.user.deleted", "community.close_deleted")(_deleted)
