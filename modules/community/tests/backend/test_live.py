"""The live hub on real Postgres (`dev plans/contracts/community.md` §2, Live; §7):
a change's NOTIFY reaches the hub's LISTEN connection once it commits and goes
to each socket as its reader may see it; a socket that may not read is
refused; tickets are checked; a suspension closes the person's sockets;
typing and who's online go out, and online expires. The sockets here are
stand-ins for Starlette's, so the hub is tested without a server; the route
itself is in the contract suite."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import uuid
from collections.abc import AsyncIterator, Callable
from types import SimpleNamespace
from typing import Any

import pytest
import pytest_asyncio
from community import live, service
from community.models import Channel
from community.schemas import NewMessage
from fastapi import WebSocketDisconnect
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database

from ..conftest import Who, make_person, make_role
from .conftest import Later, Plans, Sent, as_reader, make_channel

pytestmark = [pytest.mark.db, pytest.mark.asyncio(loop_scope="session")]

SESSION = "a-session-token-of-the-test"
#: How long a test waits for what a socket should hear.
WAIT = 5.0


class FakeSocket:
    """What the hub uses of Starlette's WebSocket, recording what it's sent."""

    def __init__(
        self,
        *,
        cookies: dict[str, str] | None = None,
        origin: str | None = None,
        address: str = "203.0.113.7",
    ) -> None:
        self.cookies = cookies or {}
        self.headers = {"host": "mechframe.test", **({"origin": origin} if origin else {})}
        self.client = SimpleNamespace(host=address)
        self.app = SimpleNamespace(state=SimpleNamespace(client_ip_header=""))
        self.accepted = False
        self.closed: int | None = None
        self.sent: list[dict[str, Any]] = []
        self._incoming: asyncio.Queue[str | None] = asyncio.Queue()
        self._arrived = asyncio.Event()

    async def accept(self) -> None:
        self.accepted = True

    async def close(self, code: int = 1000) -> None:
        if self.closed is None:
            self.closed = code
        self._incoming.put_nowait(None)
        self._arrived.set()

    async def send_text(self, data: str) -> None:
        if self.closed is not None:
            raise RuntimeError("closed")
        self.sent.append(json.loads(data))
        self._arrived.set()

    async def receive_text(self) -> str:
        found = await self._incoming.get()
        if found is None:
            raise WebSocketDisconnect(1000)
        return found

    def say(self, what: Any) -> None:
        self._incoming.put_nowait(what if isinstance(what, str) else json.dumps(what))

    async def heard(self, kind: str, **where: Any) -> dict[str, Any]:
        """The first message of `kind` (matching `where`), waiting for it."""

        def found() -> dict[str, Any] | None:
            for each in self.sent:
                if each.get("type") == kind and all(each.get(k) == v for k, v in where.items()):
                    return each
            return None

        async def wait() -> dict[str, Any]:
            while (each := found()) is None:
                self._arrived.clear()
                await self._arrived.wait()
            return each

        return await asyncio.wait_for(wait(), WAIT)

    async def message(self, kind: str, ident: str) -> dict[str, Any]:
        """The first `kind` about the message `ident`."""

        async def wait() -> dict[str, Any]:
            while True:
                for each in self.sent:
                    if each.get("type") == kind and each.get("message", {}).get("id") == ident:
                        return each
                self._arrived.clear()
                await self._arrived.wait()

        return await asyncio.wait_for(wait(), WAIT)

    def about(self, ident: str) -> list[dict[str, Any]]:
        return [each for each in self.sent if each.get("message", {}).get("id") == ident]

    async def closes(self) -> int:
        async def wait() -> int:
            while self.closed is None:
                self._arrived.clear()
                await self._arrived.wait()
            return self.closed

        return await asyncio.wait_for(wait(), WAIT)


@pytest_asyncio.fixture(loop_scope="session")
async def hub(database: Database) -> AsyncIterator[live.Hub]:
    found = live.Hub(database)
    yield found
    for each in list(found.sockets):
        await each.close(1000)
    await asyncio.sleep(0.05)
    if found.running:
        async with found._lock:
            await found._stop()


_serving: set[asyncio.Task[None]] = set()


async def until(check: Callable[[], bool]) -> None:
    """Waits for `check` to hold, as long as WAIT: never a fixed sleep for what must happen."""

    for _ in range(int(WAIT / 0.02)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"Still not so after {WAIT} seconds.")


async def signed_in(database: Database, who: Who) -> str:
    """A live kernel session of the person's, committed: its token, as the cookie holds it."""
    token = f"session-{uuid.uuid4().hex}"
    async with database.sessions() as db:
        await db.execute(
            text(
                "INSERT INTO auth_session (id, user_id, token_hash, epoch, role_version,"
                " started_at, last_seen_at, expires_at, authenticated_at) VALUES"
                " (:id, :user, :hash, 0, 0, now(), now(), now() + interval '1 day', now())"
            ),
            {
                "id": uuid.uuid4(),
                "user": who.id,
                "hash": hashlib.sha256(token.encode("utf-8")).hexdigest(),
            },
        )
        await db.commit()
    return token


async def signed_socket(hub: live.Hub, who: Who) -> tuple[FakeSocket, str]:
    """A socket with the cookie of a live session of the person's, and its ticket."""
    token = await signed_in(hub.database, who)
    return FakeSocket(cookies={live.SESSION_COOKIE: token}), live.ticket_for(who.id, token)


async def open_socket(
    hub: live.Hub, who: Who | None = None, *, watch: Channel | None = None, **socket: Any
) -> FakeSocket:
    token = await signed_in(hub.database, who) if who else None
    fake = FakeSocket(cookies={live.SESSION_COOKIE: token} if token else None, **socket)
    ticket = live.ticket_for(who.id, token) if who and token else None
    task = asyncio.create_task(hub.serve(fake, ticket))  # type: ignore[arg-type]
    _serving.add(task)
    task.add_done_callback(_serving.discard)
    await fake.heard("online")
    if watch is not None:
        fake.say({"watch": watch.slug})
        await until(
            lambda: any(
                each.socket is fake and each.channel is not None and each.channel.id == watch.id
                for each in hub.sockets
            )
        )
    return fake


async def say(
    db: AsyncSession, who: Who, channel: Channel, body: str, **extra: Any
) -> dict[str, Any]:
    found = await service.post(
        db, await as_reader(db, who), channel.slug, NewMessage(body=body, **extra)
    )
    await db.commit()
    return found


async def test_a_committed_message_reaches_each_watching_socket_as_its_reader_sees_it(
    db: AsyncSession, hub: live.Hub, sent: Sent
) -> None:
    channel = await make_channel(db)
    author = await make_person(db, "Ada")
    visitor = await open_socket(hub, watch=channel)
    mine = await open_socket(hub, author, watch=channel)
    posted = await say(db, author, channel, "Hello, live")
    heard = await visitor.message("message.new", posted["id"])
    assert not heard["message"]["mine"]
    assert heard["channel"] == channel.slug  # a page that moved on drops it (CodeRabbit on #214)
    assert (await mine.message("message.new", posted["id"]))["message"]["mine"]
    sent.held_words = ("spoiler",)
    held = await say(db, author, channel, "a spoiler")
    assert (await mine.message("message.new", held["id"]))["message"]["held"]
    await asyncio.sleep(0.3)
    assert visitor.about(held["id"]) == []


async def test_an_edit_deletes_and_threads_go_out(db: AsyncSession, hub: live.Hub) -> None:
    channel = await make_channel(db)
    author = await make_person(db)
    visitor = await open_socket(hub, watch=channel)
    root = await say(db, author, channel, "root")
    await visitor.message("message.new", root["id"])
    reply = await say(db, author, channel, "in the thread", thread=root["id"])
    changed = await visitor.heard("thread.changed", id=root["id"])
    assert changed["count"] == 1
    assert changed["channel"] == channel.slug
    await service.edit(db, await as_reader(db, author), uuid.UUID(root["id"]), "root, edited")
    await db.commit()
    assert (await visitor.message("message.changed", root["id"]))["message"]["edited"]
    await service.delete_own(db, await as_reader(db, author), uuid.UUID(reply["id"]))
    await db.commit()
    assert (await visitor.heard("message.gone", id=reply["id"]))["channel"] == channel.slug


async def test_a_socket_that_may_not_read_a_channel_is_refused(
    db: AsyncSession, hub: live.Hub
) -> None:
    role = await make_role(db)
    members = await make_channel(db, read="members")
    roles = await make_channel(db, read="roles", read_roles=[role])
    visitor = await open_socket(hub)
    visitor.say({"watch": members.slug})
    assert await visitor.closes() == live.MAY_NOT_READ
    other = await open_socket(hub)
    other.say({"watch": roles.slug})
    assert await other.closes() == live.NOT_THERE
    member = await make_person(db)
    signed_in = await open_socket(hub, member)
    signed_in.say({"watch": members.slug})
    signed_in.say({"pong": 0})
    await asyncio.sleep(0.2)
    assert signed_in.closed is None


async def test_a_watch_is_said_back_once_it_is_in_place(db: AsyncSession, hub: live.Hub) -> None:
    """`watching` comes once the socket is on the channel, so a page can read again
    for what was sent between its read and the watch; a refused watch gets none."""
    channel = await make_channel(db)
    other = await make_channel(db)
    author = await make_person(db)
    visitor = await open_socket(hub)
    visitor.say({"watch": channel.slug})
    await visitor.heard("watching", channel=channel.slug)
    assert any(
        each.socket is visitor and each.channel is not None and each.channel.id == channel.id
        for each in hub.sockets
    )
    posted = await say(db, author, channel, "after the watch")
    await visitor.message("message.new", posted["id"])
    visitor.say({"watch": other.slug})
    await visitor.heard("watching", channel=other.slug)
    members = await make_channel(db, read="members")
    refused = await open_socket(hub)
    refused.say({"watch": members.slug})
    assert await refused.closes() == live.MAY_NOT_READ
    assert [each for each in refused.sent if each.get("type") == "watching"] == []


async def test_a_ticket_thats_altered_expired_or_another_sessions_is_refused(
    db: AsyncSession, hub: live.Hub, later: Later
) -> None:
    member = await make_person(db)
    good = live.ticket_for(member.id, SESSION)
    assert live.read_ticket(good, SESSION) == member.id
    assert live.read_ticket(good, "another-session") is None
    assert live.read_ticket(good, None) is None
    assert live.read_ticket(good[:-4] + "AAAA", SESSION) is None
    assert live.read_ticket("é" * 10, SESSION) is None
    fake = FakeSocket(cookies={live.SESSION_COOKIE: "another-session"})
    await hub.serve(fake, good)  # type: ignore[arg-type]
    assert fake.closed == live.BAD_TICKET
    later.by(seconds=61)
    assert live.read_ticket(good, SESSION) is None


async def test_another_sites_page_cant_open_a_socket(hub: live.Hub) -> None:
    fake = FakeSocket(origin="https://evil.example")
    await hub.serve(fake, None)  # type: ignore[arg-type]
    assert fake.closed == live.MAY_NOT_READ
    assert not fake.accepted


async def test_a_suspension_closes_the_persons_sockets_on_every_process(
    db: AsyncSession, hub: live.Hub
) -> None:
    member = await make_person(db)
    other = await make_person(db)
    theirs = await open_socket(hub, member)
    staying = await open_socket(hub, other)
    await service.close_sockets(db, member.id)
    await db.commit()
    assert await theirs.closes() == live.BAD_TICKET
    await asyncio.sleep(0.2)
    assert staying.closed is None


async def test_a_suspension_while_a_socket_is_admitted_still_closes_it(
    database: Database, db: AsyncSession, hub: live.Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The account is read, then suspended and told before the socket has joined:
    the socket reads the account again once it's in, and closes (CodeRabbit on #214)."""
    member = await make_person(db)
    joining = hub.join

    async def suspended_first(socket: live.Socket) -> bool:
        async with database.sessions() as other:
            await other.execute(
                text("UPDATE auth_user SET status = 'suspended' WHERE id = :id"),
                {"id": member.id},
            )
            await service.close_sockets(other, member.id)
            await other.commit()
        await asyncio.sleep(0.2)  # the close is heard while no socket of theirs is in
        return await joining(socket)

    fake, ticket = await signed_socket(hub, member)
    monkeypatch.setattr(hub, "join", suspended_first)
    task = asyncio.create_task(hub.serve(fake, ticket))  # type: ignore[arg-type]
    _serving.add(task)
    task.add_done_callback(_serving.discard)
    assert await fake.closes() == live.BAD_TICKET
    await until(lambda: not any(each.socket is fake for each in hub.sockets))


async def test_a_session_that_ends_closes_its_sockets_and_opens_none(
    database: Database, db: AsyncSession, hub: live.Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Signing out (the session's row gone) closes its sockets at the next tick,
    and a ticket from it opens none (CodeRabbit on #214)."""
    member = await make_person(db)
    fake, ticket = await signed_socket(hub, member)
    monkeypatch.setattr(live, "PING_EVERY", 0.05)
    task = asyncio.create_task(hub.serve(fake, ticket))  # type: ignore[arg-type]
    _serving.add(task)
    task.add_done_callback(_serving.discard)
    await fake.heard("online")
    async with database.sessions() as db:
        await db.execute(text("DELETE FROM auth_session WHERE user_id = :id"), {"id": member.id})
        await db.commit()
    assert await fake.closes() == live.BAD_TICKET
    again = FakeSocket(cookies=fake.cookies)
    await hub.serve(again, ticket)  # type: ignore[arg-type]
    assert again.closed == live.BAD_TICKET


async def test_a_check_that_fails_after_joining_leaves_the_hub(
    db: AsyncSession, hub: live.Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    member = await make_person(db)
    fake, ticket = await signed_socket(hub, member)

    async def broken(reader: Any) -> bool:
        raise ConnectionError("Postgres went for a moment")

    monkeypatch.setattr(hub, "_still", broken)
    with pytest.raises(ConnectionError):
        await hub.serve(fake, ticket)  # type: ignore[arg-type]
    assert fake.closed is not None
    assert not any(each.socket is fake for each in hub.sockets)


async def test_a_frame_goes_only_to_a_socket_still_on_its_channel(
    db: AsyncSession, hub: live.Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A socket that moves to another channel while a message is read for it
    hears nothing of the first channel's (CodeRabbit on #214)."""
    first = await make_channel(db)
    second = await make_channel(db)
    author = await make_person(db)
    moving = await open_socket(hub, watch=first)
    one = service.one

    async def moved_meanwhile(session: AsyncSession, row: Any, who: Any) -> Any:
        if who.id is None:  # the hub reading it for the visitor's socket, not the post's answer
            for each in hub.sockets:
                if each.socket is moving:
                    each.channel = second
        return await one(session, row, who)

    monkeypatch.setattr(service, "one", moved_meanwhile)
    posted = await say(db, author, first, "for the first channel")
    await asyncio.sleep(0.5)
    assert moving.about(posted["id"]) == []


async def test_a_frame_waiting_to_be_sent_goes_only_if_its_socket_is_still_on_the_channel(
    db: AsyncSession, hub: live.Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The socket is busy sending when a frame for its channel comes, and it
    watches another before the frame's turn: the frame doesn't go (CodeRabbit on #214)."""
    first = await make_channel(db)
    second = await make_channel(db)
    author = await make_person(db)
    busy = await open_socket(hub, watch=first)
    socket = next(each for each in hub.sockets if each.socket is busy)
    sending = live.Socket.send
    waiting, sent = asyncio.Event(), asyncio.Event()

    async def watched(self: live.Socket, what: Any, about: str | None = None) -> bool:
        if self is socket and about is not None:
            waiting.set()  # the frame is here, and waits for the lock
            try:
                return await sending(self, what, about)
            finally:
                sent.set()
        return await sending(self, what, about)

    monkeypatch.setattr(live.Socket, "send", watched)
    async with socket.lock:
        posted = await say(db, author, first, "while it's busy")
        await asyncio.wait_for(waiting.wait(), WAIT)
        socket.channel = second
    await asyncio.wait_for(sent.wait(), WAIT)
    assert busy.about(posted["id"]) == []


def serving(hub: live.Hub, fake: FakeSocket, ticket: str | None) -> None:
    task = asyncio.create_task(hub.serve(fake, ticket))  # type: ignore[arg-type]
    _serving.add(task)
    task.add_done_callback(_serving.discard)


async def answering(fake: FakeSocket) -> None:
    """Answers each ping the socket hears, as a page does."""
    n = 0
    while True:
        n += 1
        await fake.heard("ping", n=n)
        fake.say({"pong": n})


async def test_a_session_past_its_end_closes_its_socket_at_the_next_tick(
    database: Database, db: AsyncSession, hub: live.Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The session's end passes while its socket is open: the next ping's check
    closes it, as the kernel's would refuse the cookie (CodeRabbit on #214)."""
    member = await make_person(db)
    fake, ticket = await signed_socket(hub, member)
    monkeypatch.setattr(live, "PING_EVERY", 0.2)
    serving(hub, fake, ticket)
    await fake.heard("online")
    # It answers its pings, so a slow update can't close it for a missed pong.
    keeping = asyncio.create_task(answering(fake))
    try:
        async with database.sessions() as other:
            await other.execute(
                text(
                    "UPDATE auth_session SET expires_at = now() - interval '1 minute'"
                    " WHERE user_id = :id"
                ),
                {"id": member.id},
            )
            await other.commit()
        assert await fake.closes() == live.BAD_TICKET
    finally:
        keeping.cancel()
        with contextlib.suppress(asyncio.CancelledError, TimeoutError):
            await keeping


async def test_a_session_idle_past_its_limit_closes_its_socket_at_the_next_tick(
    database: Database, db: AsyncSession, hub: live.Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its stored end is still a day off, but it's been idle 15 days: the
    kernel's `session_live` says it no longer counts (decision 0101), so the
    socket closes as the cookie would be refused, not 10 minutes later."""
    member = await make_person(db)
    fake, ticket = await signed_socket(hub, member)
    monkeypatch.setattr(live, "PING_EVERY", 0.2)
    serving(hub, fake, ticket)
    await fake.heard("online")
    # It answers its pings, so a slow update can't close it for a missed pong.
    keeping = asyncio.create_task(answering(fake))
    try:
        async with database.sessions() as other:
            await other.execute(
                text(
                    "UPDATE auth_session SET started_at = now() - interval '15 days',"
                    " last_seen_at = now() - interval '15 days' WHERE user_id = :id"
                ),
                {"id": member.id},
            )
            await other.commit()
        assert await fake.closes() == live.BAD_TICKET
    finally:
        keeping.cancel()
        with contextlib.suppress(asyncio.CancelledError, TimeoutError):
            await keeping


async def test_a_plan_that_ends_closes_a_socket_on_its_channel_at_the_next_tick(
    db: AsyncSession, hub: live.Hub, plans: Plans, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A plan's channel is read again at each ping: once the plan ends, its
    socket closes 4403, and the same person's socket on an open channel stays
    (CodeRabbit on #214)."""
    paid = await make_channel(db, read="entitled")
    open_ = await make_channel(db)
    member = await make_person(db)
    plans.allow(member.id, paid.id)
    monkeypatch.setattr(live, "PING_EVERY", 0.2)
    on_paid = await open_socket(hub, member, watch=paid)
    on_open = await open_socket(hub, member, watch=open_)
    keeping = asyncio.create_task(answering(on_open))
    try:
        plans.members.clear()
        assert await on_paid.closes() == live.MAY_NOT_READ
        await asyncio.sleep(0.5)
        assert on_open.closed is None
    finally:
        keeping.cancel()
        with contextlib.suppress(asyncio.CancelledError, TimeoutError):
            await keeping


async def test_a_plan_check_that_fails_closes_the_socket_to_come_back(
    db: AsyncSession, hub: live.Hub, plans: Plans, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hook 9 can't be asked at a ping: the socket closes to reconnect, where
    it's asked again, rather than go on unchecked (CodeRabbit on #214)."""
    paid = await make_channel(db, read="entitled")
    member = await make_person(db)
    plans.allow(member.id, paid.id)
    monkeypatch.setattr(live, "PING_EVERY", 0.2)
    on_paid = await open_socket(hub, member, watch=paid)

    async def unreachable(*_: Any) -> dict[uuid.UUID, bool]:
        raise ConnectionError("the plans module's database went for a moment")

    monkeypatch.setattr(service, "readable", unreachable)
    assert await on_paid.closes() == live.RESTART


async def test_a_plan_check_that_fails_after_the_socket_moved_leaves_it_open(
    db: AsyncSession, hub: live.Hub, plans: Plans, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The socket watches an open channel while its old plan channel's check
    fails: it stays open, on the channel it moved to (CodeRabbit on #214)."""
    paid = await make_channel(db, read="entitled")
    open_ = await make_channel(db)
    member = await make_person(db)
    plans.allow(member.id, paid.id)
    on_paid = await open_socket(hub, member, watch=paid)
    socket = next(each for each in hub.sockets if each.socket is on_paid)

    async def moved_then_failed(*_: Any) -> dict[uuid.UUID, bool]:
        socket.channel = open_  # it watched the open channel while hook 9 was asked
        raise ConnectionError("the plans module's database went for a moment")

    monkeypatch.setattr(service, "readable", moved_then_failed)
    assert await hub._plan_check(socket) is None
    assert on_paid.closed is None


async def test_a_channel_refresh_never_takes_a_socket_back_to_the_channel_it_left(
    db: AsyncSession, hub: live.Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The channels change, and while the hub reads a socket's channel again the
    socket watches another: the refresh leaves it on the new one (CodeRabbit on #214)."""
    first = await make_channel(db)
    second = await make_channel(db)
    fake = await open_socket(hub, watch=first)
    opening = service.open_channel
    paused, go = asyncio.Event(), asyncio.Event()

    async def slow(session: AsyncSession, who: Any, slug: str) -> Channel:
        if slug == first.slug and not paused.is_set():
            paused.set()
            await go.wait()
        return await opening(session, who, slug)

    monkeypatch.setattr(service, "open_channel", slow)
    refresh = asyncio.create_task(hub._channels())
    try:
        await asyncio.wait_for(paused.wait(), WAIT)
        fake.say({"watch": second.slug})
        await until(
            lambda: any(
                each.socket is fake and each.channel is not None and each.channel.id == second.id
                for each in hub.sockets
            )
        )
        go.set()
        await refresh
    finally:  # a failure above leaves no refresh parked on the shared loop (CodeRabbit on #214)
        if not refresh.done():
            refresh.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await refresh
    assert [
        each.channel.id for each in hub.sockets if each.socket is fake and each.channel is not None
    ] == [second.id]
    assert fake.closed is None


async def test_who_is_online_keeps_going_after_a_database_error(
    hub: live.Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []

    async def presence() -> None:
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError("Postgres went for a moment")

    monkeypatch.setattr(live, "PRESENCE_EVERY", 0.02)
    monkeypatch.setattr(hub, "presence", presence)
    task = asyncio.create_task(hub._presence())
    try:
        await until(lambda: len(calls) >= 3)
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


async def test_typing_goes_to_the_others_watching_at_most_every_3_seconds(
    db: AsyncSession, hub: live.Hub, later: Later
) -> None:
    channel = await make_channel(db)
    typist = await make_person(db, "Typist")
    typing = await open_socket(hub, typist, watch=channel)
    watching = await open_socket(hub, watch=channel)
    typing.say({"typing": channel.slug})
    found = await watching.heard("typing")
    assert found == {
        "type": "typing",
        "channel": channel.slug,
        "id": str(typist.id),
        "name": "Typist",
        "thread": None,
    }
    typing.say({"typing": channel.slug, "thread": str(uuid.uuid4())})
    await asyncio.sleep(0.3)
    assert len([each for each in watching.sent if each["type"] == "typing"]) == 1
    later.by(seconds=3)
    typing.say({"typing": channel.slug})
    await until(lambda: len([each for each in watching.sent if each["type"] == "typing"]) == 2)
    assert not [each for each in typing.sent if each["type"] == "typing"]


async def test_who_is_online_goes_out_when_it_changes_and_expires(
    db: AsyncSession, hub: live.Hub, later: Later
) -> None:
    def last(socket: FakeSocket) -> dict[str, Any]:
        return [each for each in socket.sent if each["type"] == "online"][-1]

    def ids(socket: FakeSocket) -> set[str]:
        return {each["id"] for each in last(socket)["people"]}

    # "0" sorts first: the people are the first 50 by name, and other tests' are online too.
    name = f"0 Online {uuid.uuid4().hex[:6]}"
    member = await make_person(db, name)
    signed_in = await open_socket(hub, member)
    other = await make_person(db, f"0 Also {uuid.uuid4().hex[:6]}")
    await service.mark_seen(db, [other.id])
    await db.commit()
    await hub.presence()
    assert {str(member.id), str(other.id)} <= ids(signed_in)
    assert {"id": str(member.id), "name": name, "badge": "Fan", "page": None} in last(signed_in)[
        "people"
    ]
    visitor = await open_socket(hub)
    assert last(visitor)["people"] == []
    assert last(visitor)["count"] >= 2
    later.by(seconds=76)
    await hub.presence()
    assert str(member.id) in ids(signed_in)
    assert str(other.id) not in ids(signed_in)


async def test_past_5_sockets_for_an_account_the_next_is_refused(
    db: AsyncSession, hub: live.Hub
) -> None:
    member = await make_person(db)
    for _ in range(live.MOST_PER_ACCOUNT):
        await open_socket(hub, member)
    fake, ticket = await signed_socket(hub, member)
    await hub.serve(fake, ticket)  # type: ignore[arg-type]
    assert fake.closed == live.TOO_MANY


async def test_a_frame_it_cant_read_closes_the_socket_and_the_last_stops_the_hub(
    hub: live.Hub,
) -> None:
    for frame in ("not json", json.dumps({"shout": 1}), "x" * 600, json.dumps([1])):
        fake = await open_socket(hub)
        fake.say(frame)
        assert await fake.closes() == live.CANT_READ
    await until(lambda: not hub.sockets and not hub.running)
