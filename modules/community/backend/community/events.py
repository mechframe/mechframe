"""What community hears (SPEC.md section 11): it emits nothing.

- `kernel.content.published`: a card in each open channel that announces the
  thing's type, once per channel and thing (`service.announce`), whatever
  module gave it; a delivery tried again adds none. Not for a blog post:
- `blog.post.published` (v1 and v2), with `post_to_community` true: a blog
  post is announced only when its writer chose "Post to community" (the
  owner, 2026-12-03). Read into community's own view of blog's payload, since
  modules don't import each other; blog sends it once a post.
- `kernel.content.published` again, and `kernel.content.unpublished`, of a thing
  whose card is pinned: its channel's count of pinned messages is told anew, as
  the card comes back or goes (`service.thing_moved`, 0.4.0).
- `auth.user.suspended`, `auth.user.role_changed` and `auth.user.deleted`: the
  person's live sockets close on every web process (`service.close_sockets`),
  so a socket never keeps showing what they may no longer read; a socket that
  comes back asks for a new ticket and is checked again.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict

from community import service
from kernel import events, jobs

#: A type whose own module says whether to announce it, by the event it sends.
BLOG_POST = "blog.post"


class PostPublished(BaseModel):
    """community's view of blog's `blog.post.published`: what announcing needs."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    post_id: uuid.UUID
    post_to_community: bool


async def _announce(ctx: jobs.Context, event: events.Event) -> None:
    heard = event.parse(events.ContentPublished)
    async with ctx.sessions() as db:
        moved = await service.thing_moved(db, heard.type, heard.id)
        # blog's own event says whether its writer chose to announce a post.
        made = 0 if heard.type == BLOG_POST else await service.announce(db, heard.type, heard.id)
        if moved or made:
            await db.commit()


async def _unpublished(ctx: jobs.Context, event: events.Event) -> None:
    heard = event.parse(events.ContentUnpublished)
    async with ctx.sessions() as db:
        if await service.thing_moved(db, heard.type, heard.id):
            await db.commit()


async def _blog_post(ctx: jobs.Context, event: events.Event) -> None:
    heard = event.parse(PostPublished)
    if not heard.post_to_community:
        return
    async with ctx.sessions() as db:
        if await service.announce(db, BLOG_POST, heard.post_id):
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
UNPUBLISHED = events.on("kernel.content.unpublished", "community.thing_unpublished")(_unpublished)
BLOG_POST_PUBLISHED = events.on("blog.post.published", "community.announce_blog_post")(_blog_post)
SUSPENDED = events.on("auth.user.suspended", "community.close_suspended")(_suspended)
ROLES = events.on("auth.user.role_changed", "community.close_roles_changed")(_roles)
DELETED = events.on("auth.user.deleted", "community.close_deleted")(_deleted)
