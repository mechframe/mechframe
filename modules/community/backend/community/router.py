"""community's routes (`dev plans/contracts/community.md` §2), mounted by the
kernel at /api/community behind require_module("community"). Reading is
public, as each channel allows; posting is a verified member who may post now
(`moderation.can_post`), against COMMUNITY_RATE_LIMIT; the channels are staff's
(`community.channel.manage`). Direct messages' routes are `dms.py`'s (0.2.0).
Reports go to the kernel's own route, `POST /api/kernel/moderation/reports`."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response, WebSocket
from sqlalchemy.ext.asyncio import AsyncSession

from community import dms, live, pins, service
from community.models import MAX_SLUG
from community.schemas import (
    AdminChannel,
    AdminChannels,
    ChannelIn,
    ChannelOrder,
    Community,
    Edit,
    Mentionable,
    Messages,
    MessageView,
    NewMessage,
    Pins,
    PinView,
    ReadTo,
    ThreadView,
    Ticket,
)
from kernel import (
    Problem,
    answer,
    current_user,
    get_db,
    moderation,
    optional_user,
    public,
    rate_limit,
    require_permission,
)

router = APIRouter()
router.include_router(dms.router)

#: The mention picker's own limit, per account.
PICKER_RATE = "30/1m"
NO_STORE = {"Cache-Control": "no-store"}

Slug = Annotated[str, Path(min_length=1, max_length=MAX_SLUG, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]


async def budget(request: Request) -> None:
    """One message against COMMUNITY_RATE_LIMIT, per account."""
    await rate_limit(service.rate_rule(), key="account", scope="community.post")(request)


async def picker_budget(request: Request) -> None:
    await rate_limit(PICKER_RATE, key="account", scope="community.people")(request)


async def poster(person: Any = Depends(moderation.can_post)) -> Any:
    """The account posting, checked as moderation's `can_post` does: before the
    budget, so a member timed out spends none of it."""
    return person


@router.get("", response_model=Community)
async def overview(
    person: Any = Depends(optional_user), db: AsyncSession = Depends(get_db)
) -> Response:
    """The Community page: the channels, the artists, how many fans, who's online."""
    who = await service.reader(db, person)
    return answer(Community, await service.overview(db, who), headers=NO_STORE)


@router.get("/channels/{slug}/messages", response_model=Messages)
async def messages(
    slug: Slug,
    before: Annotated[str | None, Query(max_length=80)] = None,
    person: Any = Depends(optional_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """A page of the channel, oldest first: the newest 50, or the 50 before `before`."""
    who = await service.reader(db, person)
    return answer(Messages, await service.page(db, who, slug, before), headers=NO_STORE)


@router.get("/channels/{slug}/pins", response_model=Pins)
async def pinned(
    slug: Slug, person: Any = Depends(optional_user), db: AsyncSession = Depends(get_db)
) -> Response:
    """The channel's pinned messages, the newest pin first."""
    who = await service.reader(db, person)
    return answer(Pins, await pins.listed(db, who, slug), headers=NO_STORE)


@router.put("/messages/{id}/pin", response_model=PinView)
async def pin(
    id: uuid.UUID, person: Any = Depends(poster), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Pins a message in its channel, for those who may there."""
    who = await service.reader(db, person)
    found = await pins.pin(db, who, id)
    await db.commit()
    return found


@router.delete("/messages/{id}/pin", status_code=204)
async def unpin(
    id: uuid.UUID, person: Any = Depends(poster), db: AsyncSession = Depends(get_db)
) -> Response:
    """Takes the pin off a message, whoever put it there."""
    who = await service.reader(db, person)
    await pins.unpin(db, who, id)
    await db.commit()
    return Response(status_code=204)


@router.post("/channels/{slug}/read", status_code=204)
async def read(
    slug: Slug,
    body: ReadTo,
    person: Any = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The reader has read the channel up to a message, in every tab they have open."""
    who = await service.reader(db, person)
    await service.read(db, who, slug, uuid.UUID(body.message) if body.message else None)
    await db.commit()
    return Response(status_code=204)


@router.get("/messages/{id}/thread", response_model=ThreadView)
async def thread(
    id: uuid.UUID, person: Any = Depends(optional_user), db: AsyncSession = Depends(get_db)
) -> Response:
    """A channel message and its thread, oldest first."""
    who = await service.reader(db, person)
    return answer(ThreadView, await service.thread(db, who, id), headers=NO_STORE)


@router.post("/channels/{slug}/messages", status_code=201, response_model=MessageView)
async def post(
    slug: Slug,
    body: NewMessage,
    person: Any = Depends(poster),
    _: None = Depends(budget),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A message, a reply or a thread reply: shown now, or held for a moderator."""
    who = await service.reader(db, person)
    found = await service.post(db, who, slug, body)
    await db.commit()
    return found


@router.patch("/messages/{id}", response_model=MessageView)
async def edit(
    id: uuid.UUID,
    body: Edit,
    person: Any = Depends(poster),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The author's new words, within 15 minutes of posting."""
    who = await service.reader(db, person)
    found = await service.edit(db, who, id, body.body)
    await db.commit()
    return found


@router.delete("/messages/{id}", status_code=204)
async def delete(
    id: uuid.UUID, person: Any = Depends(current_user), db: AsyncSession = Depends(get_db)
) -> Response:
    """The author's own message, any time."""
    who = await service.reader(db, person)
    await service.delete_own(db, who, id)
    await db.commit()
    return Response(status_code=204)


@router.get("/channels/{slug}/people", response_model=Mentionable)
async def people(
    slug: Slug,
    q: Annotated[str | None, Query(max_length=service.MAX_QUERY)] = None,
    person: Any = Depends(current_user),
    _: None = Depends(picker_budget),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The mention picker: up to 8 who may read the channel, by name."""
    if person.email_verified_at is None:
        raise Problem("community.email_unverified", 403, "Verify your email address first.")
    who = await service.reader(db, person)
    return answer(Mentionable, {"items": await service.people(db, who, slug, q)}, headers=NO_STORE)


@router.post("/live/ticket", response_model=Ticket)
async def ticket(request: Request, person: Any = Depends(current_user)) -> Response:
    """A ticket for the live socket, from this session, for 60 seconds."""
    token = live.session_token(request)
    if token is None:  # signed in by cookie, so there's one; never otherwise
        raise Problem("kernel.not_signed_in", 401, "Sign in to continue.")
    found = {
        "ticket": live.ticket_for(person.id, token),
        "expires_in": int(live.TICKET_LIFE.total_seconds()),
    }
    return answer(Ticket, found, headers=NO_STORE)


@router.websocket("/live", dependencies=[Depends(public)])
async def socket(
    websocket: WebSocket,
    ticket: Annotated[str | None, Query(max_length=1000)] = None,
) -> None:
    """New messages, edits, deletes, threads, typing and who's online."""
    await live.hub_for(websocket.app.state.database).serve(websocket, ticket)


# --- the admin's channels -------------------------------------------------------------------

MANAGE = require_permission(service.MANAGE)


@router.get("/admin/channels", response_model=AdminChannels)
async def admin_channels(_: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)) -> Response:
    """Every channel, open ones in order, then the archived."""
    return answer(AdminChannels, await service.admin_channels(db), headers=NO_STORE)


@router.post("/admin/channels", status_code=201, response_model=AdminChannel)
async def create_channel(
    body: ChannelIn, _: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    found = await service.create_channel(db, body)
    await db.commit()
    return found


@router.put("/admin/channels/order", response_model=AdminChannels)
async def order_channels(
    body: ChannelOrder, _: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The open channels in their new order."""
    found = await service.order_channels(db, body.ids)
    await db.commit()
    return found


@router.put("/admin/channels/{id}", response_model=AdminChannel)
async def update_channel(
    id: uuid.UUID, body: ChannelIn, _: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    found = await service.update_channel(db, id, body)
    await db.commit()
    return found


@router.post("/admin/channels/{id}/archive", response_model=AdminChannel)
async def archive_channel(
    id: uuid.UUID, _: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Off the page, its messages kept."""
    found = await service.archive(db, id, archived=True)
    await db.commit()
    return found


@router.post("/admin/channels/{id}/restore", response_model=AdminChannel)
async def restore_channel(
    id: uuid.UUID, _: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Back on the page, at the end."""
    found = await service.archive(db, id, archived=False)
    await db.commit()
    return found
