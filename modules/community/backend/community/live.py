"""The live socket (`dev plans/contracts/community.md` §2, Live; decision 0085):
`WEBSOCKET /api/community/live?ticket=`.

**How a change gets here.** Every change calls `service.tell`, a `pg_notify`
on `community_live` in the change's own transaction, so a socket hears
nothing that didn't commit, and a worker's change (an announcement) arrives the
same way. Each web process has one `Hub`: one asyncpg connection that LISTENs,
opened with the process's first socket and closed with its last, and the
sockets open in that process. What it hears names ids only; the hub reads the
row once and decides per reader what each socket may see, as the routes do.

**Who's on the socket.** A visitor's socket reads the channels everyone may
read. A signed-in one shows a ticket (`ticket_for`, from `POST /live/ticket`):
the account, the session it came from (its cookie's hash, checked against the
cookie the socket arrives with) and when it ends, sealed with the kernel's key
(`kernel.crypto`), good for 60 seconds. A signed-in socket lives 10 minutes,
then closes 4401 for a new ticket, which checks the session again; the
kernel's suspension, role change and deletion close the person's sockets on
every process at once (`events.py`). The session itself is checked as the
socket opens and at each ping: signed out, or every session ended, closes it
4401 within 30 seconds.

**What a client sends:** `{"watch": slug}`, `{"typing": slug, "thread"?: id}`
at most every 3 seconds, `{"pong": n}`. **What it gets:** `message.new`,
`message.changed` (`message`), `message.gone` (`id`), `thread.changed` (`id`,
`count`, `last_at`), `typing` (`id`, `name`, `thread`), each naming the `channel` it's
from, and going only to a socket still on it, so a page that has moved on
drops what was on its way; `online` (`names`,
`count`), `channels.changed`, and `ping` (`n`) every 30 seconds; no pong by the next
ping closes it. **`watching` (`channel`, 0.4.2)** comes once a watch is in place, so
the page reads again for what was sent between its read and the watch.

**Unread counts (0.3.0):** a signed-in socket gets `channel.count` (`channel`, `unread`),
its reader's count as it is now in a channel they've opened and may read, the one it's
watching included: when someone else's message first shows in its feed (`message.new`
carries the words), when one that showed goes or comes back, and in each of their tabs
once they read further in one. Always the count, never "one more": one told late has
already counted what came since. A visitor's gets none.

**Pinned messages (0.4.0):** every socket that may read a channel, a visitor's too, gets
`channel.pins` (`channel`, `pins`), how many are pinned there now, when someone pins or
unpins one, or a pinned one goes. The message itself comes as `message.changed`.

**Direct messages (0.2.0):** a signed-in socket gets its account's DM events
without a `watch`: `dm.new` and `dm.changed` (`conversation`, `message`),
`dm.gone` (`conversation`, `id`), `dm.read` (`conversation`, to the
reader's own sockets) and `dm.card` (`conversation`, to both, after a block or
an unblock: read the card again; 0.2.1). A held one goes to its author alone; an edit that
holds one sends the other `dm.gone`, and a dismissal `dm.new`.
`{"typing": "dm", "conversation": id}` sends the other participant `typing`
(`conversation`, `id`, `name`); it's dropped with no answer for a socket not
in the conversation, while either has blocked the other or with DMs off, so
typing never tells of a block. `online` carries `people` (each an author with
a badge and page) for a signed-in reader, and `count`. **Closes:** 4401 a ticket that's bad, ended or another
session's, or a signed-in socket's 10 minutes; 4403 a channel it may not read;
4404 a channel that isn't there; 4408 no pong; 4429 past 5 sockets for an
account or 20 for an address in one process; 1008 a frame it can't read;
1012 the hub lost Postgres (reconnect and read again).
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, cast
from urllib.parse import urlsplit

import asyncpg
from fastapi import Request, WebSocket, WebSocketDisconnect

from community import dms, reads, service
from community.models import Channel, Conversation, DirectMessage, Message
from kernel import Database, Problem, client_address, clock, crypto, server_copy

log = logging.getLogger(__name__)

#: The kernel's session cookie (SPEC 14.5): a ticket names the session by its hash.
SESSION_COOKIE = "__Host-mf_session"
TICKET_LIFE = timedelta(seconds=60)
SIGNED_IN_LIFE = timedelta(minutes=10)
PING_EVERY = 30.0
PRESENCE_EVERY = 30.0
TYPING_EVERY = timedelta(seconds=3)
MOST_PER_ACCOUNT = 5
MOST_PER_ADDRESS = 20
#: The longest frame a client sends: a slug and a thread's id with their keys.
MOST_FRAME = 512

BAD_TICKET = 4401
MAY_NOT_READ = 4403
NOT_THERE = 4404
NO_PONG = 4408
TOO_MANY = 4429
CANT_READ = 1008
RESTART = 1012


# --- the ticket -------------------------------------------------------------------------------


def _session_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:32]


def ticket_for(user_id: uuid.UUID, session_token: str) -> str:
    """A sealed ticket for the account's socket from this session, for 60 seconds."""
    ends = clock.now() + TICKET_LIFE
    return crypto.seal(
        json.dumps(
            {"u": str(user_id), "s": _session_key(session_token), "x": int(ends.timestamp())},
            separators=(",", ":"),
        )
    )


def read_ticket(ticket: str, session_token: str | None) -> uuid.UUID | None:
    """The account a ticket names, if it's sealed here, unexpired and from this
    session; None otherwise."""
    if not session_token or len(ticket) > 1000:
        return None
    try:
        found = json.loads(crypto.open(ticket))
        account = uuid.UUID(found["u"])
        session = found["s"]
        ends = int(found["x"])
    except (crypto.SealError, ValueError, KeyError, TypeError):
        return None
    if session != _session_key(session_token) or ends <= clock.now().timestamp():
        return None
    return account


def session_token(request: Request) -> str | None:
    return request.cookies.get(SESSION_COOKIE)


def _same_site(socket: WebSocket) -> bool:
    """A browser sends Origin on every socket: it must be this site's, the one
    the socket came in on, so another site's page can't open one with the
    person's cookies (no ticket would come with it, but a visitor's socket
    either way)."""
    origin = socket.headers.get("origin")
    if origin is None:
        return True
    host = (socket.headers.get("host") or "").lower()
    parts = urlsplit(origin.strip().lower())
    site = urlsplit(server_copy.named().url.lower())
    return bool(parts.netloc) and parts.netloc in (host, site.netloc)


# --- one socket -------------------------------------------------------------------------------


@dataclass(eq=False)
class Socket:
    socket: WebSocket
    reader: service.Reader
    name: str
    address: str
    ends: datetime | None
    #: The SHA-256 of its session's token, as the kernel keeps it: None for a visitor.
    session: str | None = None
    channel: Channel | None = None
    typed: datetime | None = None
    pinged: int = 0
    ponged: int = 0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def send(self, what: Mapping[str, Any], about: str | None = None) -> bool:
        """Sends `what`; False once the socket is gone. A frame `about` a channel
        (its id) goes only if the socket still watches it once its turn to send
        comes, named by its slug (CodeRabbit on #214)."""
        try:
            async with self.lock:
                if about is not None:
                    slug = _on(self, about)
                    if slug is None:
                        return True
                    what = {**what, "channel": slug}
                await self.socket.send_text(json.dumps(what, separators=(",", ":")))
        except Exception:
            return False
        return True

    async def close(self, code: int) -> None:
        with contextlib.suppress(Exception):
            await self.socket.close(code=code)


def _on(socket: Socket, channel_id: str) -> str | None:
    """The slug of the channel `channel_id` while the socket still watches it,
    else None: a frame about one channel goes only to a socket still on it, and
    names it (CodeRabbit on #214)."""
    channel = socket.channel
    return channel.slug if channel is not None and str(channel.id) == channel_id else None


# --- the hub ----------------------------------------------------------------------------------


class Hub:
    """One process's sockets and its one LISTEN connection."""

    def __init__(self, database: Database) -> None:
        self.database = database
        self.sockets: set[Socket] = set()
        self._connection: Any = None
        self._inbox: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._tasks: list[asyncio.Task[None]] = []
        self._lock = asyncio.Lock()
        #: One round of who's online at a time, so an older read is never sent after a newer one.
        self._presence_lock = asyncio.Lock()
        self._online: tuple[int, tuple[tuple[Any, ...], ...]] | None = None

    @property
    def running(self) -> bool:
        return self._connection is not None

    async def _listen(self) -> None:
        url = self.database.engine.url.set(drivername="postgresql")
        connection = await asyncpg.connect(url.render_as_string(hide_password=False))
        await connection.add_listener(service.LIVE, self._heard)
        connection.add_termination_listener(self._lost)
        self._connection = connection
        self._tasks = [
            asyncio.create_task(self._dispatch(), name="community.live.dispatch"),
            asyncio.create_task(self._presence(), name="community.live.presence"),
        ]

    async def _stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        self._tasks = []
        connection, self._connection = self._connection, None
        if connection is not None:
            with contextlib.suppress(Exception):
                await connection.close(timeout=5)
        self._online = None

    def _heard(self, connection: Any, pid: int, channel: str, payload: str) -> None:
        try:
            what = json.loads(payload)
        except ValueError:
            return
        if isinstance(what, dict):
            self._inbox.put_nowait(what)

    def _lost(self, connection: Any) -> None:
        """Postgres went: every socket here closes to reconnect and read again."""
        if connection is self._connection:
            log.warning("community's live connection to Postgres closed; closing its sockets")
            asyncio.get_running_loop().create_task(self._restart())

    async def _restart(self) -> None:
        async with self._lock:
            sockets = list(self.sockets)
            self.sockets.clear()
            await self._stop()
        for each in sockets:
            await each.close(RESTART)

    # --- joining and leaving

    async def join(self, socket: Socket) -> bool:
        """Adds the socket, starting the hub with the first: False past a limit."""
        async with self._lock:
            mine = [each for each in self.sockets if each.reader.id == socket.reader.id]
            if socket.reader.id is not None and len(mine) >= MOST_PER_ACCOUNT:
                return False
            if sum(each.address == socket.address for each in self.sockets) >= MOST_PER_ADDRESS:
                return False
            if not self.running:
                await self._listen()
            self.sockets.add(socket)
        return True

    async def leave(self, socket: Socket) -> None:
        async with self._lock:
            self.sockets.discard(socket)
            if not self.sockets and self.running:
                await self._stop()

    # --- what it hears

    async def _dispatch(self) -> None:
        while True:
            what = await self._inbox.get()
            try:
                await self.handle(what)
            except Exception:  # one bad delivery never stops the next
                log.exception("community's live hub couldn't deliver %s", what.get("k"))

    def _watching(self, channel_id: str | None) -> list[Socket]:
        return [
            each
            for each in self.sockets
            if each.channel is not None and str(each.channel.id) == channel_id
        ]

    async def handle(self, what: Mapping[str, Any]) -> None:
        """Sends one notification to the sockets it concerns, each as its reader sees it."""
        kind = what.get("k")
        if kind == "close":
            for each in [s for s in self.sockets if str(s.reader.id) == what.get("u")]:
                await each.close(BAD_TICKET)
            return
        if kind == "channels":
            await self._channels()
            return
        if isinstance(kind, str) and kind.startswith("dm"):
            await self._dm(kind, what)
            return
        source = str(what.get("c"))
        if kind == "recount":
            await self._recount(source, what.get("u"), what.get("but"))
            return
        if kind == "pins":
            await self._pins(source)
            return
        watchers = self._watching(source)
        if not watchers:
            return
        if kind == "typing":
            for each in watchers:
                if str(each.reader.id) != what.get("u"):
                    await each.send(
                        {
                            "type": "typing",
                            "id": what.get("u"),
                            "name": what.get("n"),
                            "thread": what.get("t"),
                        },
                        source,
                    )
        elif kind == "gone":
            for each in watchers:
                await each.send({"type": "message.gone", "id": what.get("m")}, source)
        elif kind == "thread":
            await self._thread(watchers, source, str(what.get("r")))
        elif kind == "message":
            await self._message(watchers, source, str(what.get("m")), str(what.get("e")))

    async def _thread(self, watchers: list[Socket], source: str, root: str) -> None:
        async with self.database.sessions() as db:
            found = await service.threads(db, [uuid.UUID(root)])
        count, last = found.get(uuid.UUID(root), (0, None))
        for each in watchers:
            await each.send(
                {
                    "type": "thread.changed",
                    "id": root,
                    "count": count,
                    "last_at": last.isoformat() if last else None,
                },
                source,
            )

    async def _message(self, watchers: list[Socket], source: str, ident: str, event: str) -> None:
        async with self.database.sessions() as db:
            row = await db.get(Message, uuid.UUID(ident))
            if row is None:
                for each in watchers:
                    await each.send({"type": "message.gone", "id": ident}, source)
                return
            drawn: dict[uuid.UUID | None, dict[str, Any] | None] = {}
            for each in watchers:
                key = each.reader.id
                if key not in drawn:
                    drawn[key] = await service.one(db, row, each.reader)
        for each in watchers:  # each frame goes only to a socket still on the channel (`send`)
            view = drawn[each.reader.id]
            if event == "new":
                if view is not None:
                    await each.send({"type": "message.new", "message": view}, source)
            elif event == "again" and view is not None and not view["mine"]:
                await each.send({"type": "message.new", "message": view}, source)
            elif view is None:
                await each.send({"type": "message.gone", "id": ident}, source)
            else:
                await each.send({"type": "message.changed", "message": view}, source)

    async def _recount(self, source: str, reader: Any, author: Any) -> None:
        """A channel's unread count as it is now: in each tab of `reader`, who read it
        further; or, with none named, of every member who has opened it but the `author`
        of a message new to the rest. Asked once a reader, however many sockets."""
        sockets = (
            self._of([reader])
            if reader is not None
            else [
                each
                for each in self.sockets
                if each.reader.id is not None and str(each.reader.id) != author
            ]
        )
        if not sockets:
            return
        async with self.database.sessions() as db:
            channel = await db.get(Channel, uuid.UUID(source))
            if channel is None or channel.archived_at is not None:
                return
            counts = await reads.counts_in(
                db, channel.id, {each.reader.id for each in sockets if each.reader.id is not None}
            )
            readers = {each.reader.id: each.reader for each in sockets if each.reader.id in counts}
            may = {
                ident: (await service.readable(db, who, [channel]))[channel.id]
                for ident, who in readers.items()
            }
        for each in sockets:
            if each.reader.id is not None and may.get(each.reader.id):
                await each.send(
                    {
                        "type": "channel.count",
                        "channel": channel.slug,
                        "unread": counts[each.reader.id],
                    }
                )

    async def _pins(self, source: str) -> None:
        """How many messages are pinned in a channel now, to every socket that may read
        it. Asked once a reader, however many sockets."""
        sockets = list(self.sockets)
        if not sockets:
            return
        async with self.database.sessions() as db:
            channel = await db.get(Channel, uuid.UUID(source))
            if channel is None or channel.archived_at is not None:
                return
            count = (await service.pin_counts(db, [channel.id])).get(channel.id, 0)
            may = {
                who.id: (await service.readable(db, who, [channel]))[channel.id]
                for who in {each.reader.id: each.reader for each in sockets}.values()
            }
        for each in sockets:
            if may[each.reader.id]:
                await each.send({"type": "channel.pins", "channel": channel.slug, "pins": count})

    def _of(self, people: Any) -> list[Socket]:
        """The signed-in sockets of the accounts `people` names, by id."""
        wanted = {str(each) for each in people if each is not None}
        return [each for each in self.sockets if str(each.reader.id) in wanted]

    async def _dm(self, kind: str, what: Mapping[str, Any]) -> None:
        """A direct message's event, to the participants' sockets alone."""
        conversation = str(what.get("v"))
        if kind == "dm_read":
            for each in self._of([what.get("u")]):
                await each.send({"type": "dm.read", "conversation": conversation})
        elif kind == "dm_typing":
            for each in self._of([what.get("to")]):
                await each.send(
                    {
                        "type": "typing",
                        "conversation": conversation,
                        "id": what.get("u"),
                        "name": what.get("n"),
                    }
                )
        elif kind == "dm_card":
            people = what.get("p")
            for each in self._of(people if isinstance(people, list) else []):
                await each.send({"type": "dm.card", "conversation": conversation})
        elif kind == "dm_gone":
            people = what.get("p")
            for each in self._of(people if isinstance(people, list) else []):
                await each.send(
                    {"type": "dm.gone", "conversation": conversation, "id": what.get("m")}
                )
        elif kind == "dm":
            await self._dm_message(conversation, str(what.get("m")), str(what.get("e")))

    async def _dm_message(self, conversation: str, ident: str, event: str) -> None:
        async with self.database.sessions() as db:
            found = await db.get(Conversation, uuid.UUID(conversation))
            if found is None:
                return
            sockets = self._of([found.a_id, found.b_id])
            if not sockets:
                return
            row = await db.get(DirectMessage, uuid.UUID(ident))
            drawn: dict[uuid.UUID | None, dict[str, Any] | None] = {}
            for each in sockets:
                if row is not None and each.reader.id not in drawn:
                    drawn[each.reader.id] = await dms.one(db, row, each.reader)
        for each in sockets:
            view = drawn.get(each.reader.id)
            if view is None:
                if event != "new":
                    await each.send({"type": "dm.gone", "conversation": conversation, "id": ident})
            elif event == "new" or (event == "again" and not view["mine"]):
                await each.send({"type": "dm.new", "conversation": conversation, "message": view})
            else:  # an edit, a hide, or its author's own held one let through
                await each.send(
                    {"type": "dm.changed", "conversation": conversation, "message": view}
                )

    async def _channels(self) -> None:
        """The channels changed: each socket hears so, and one watching a channel
        it may no longer read (or that's archived) closes. A socket that watches
        another channel while its own is read again keeps the new one (CodeRabbit
        on #214)."""
        async with self.database.sessions() as db:
            for each in list(self.sockets):
                await each.send({"type": "channels.changed"})
                watched = each.channel
                if watched is None:
                    continue
                try:
                    found = await service.open_channel(db, each.reader, watched.slug)
                except Problem as problem:
                    if each.channel is watched:
                        await each.close(NOT_THERE if problem.status == 404 else MAY_NOT_READ)
                    continue
                if each.channel is watched:
                    each.channel = found

    # --- who's online

    async def _presence(self) -> None:
        while True:
            try:
                await self.presence()
            except Exception:  # Postgres away a moment: the next round tries again
                log.exception("community's live hub couldn't mark who's online")
            await asyncio.sleep(PRESENCE_EVERY)

    async def presence(self) -> None:
        """Marks this process's signed-in sockets seen, and tells every socket
        who's online when that changed: one round at a time."""
        async with self._presence_lock:
            people = {each.reader.id for each in self.sockets if each.reader.id is not None}
            async with self.database.sessions() as db:
                await service.mark_seen(db, [each for each in people if each is not None])
                await db.commit()
                found = await service.online_now(db)
            now = (found.count, tuple(tuple(each.values()) for each in found.people))
            if now == self._online:
                return
            self._online = now
            for each in list(self.sockets):
                await each.send({"type": "online", **service.online_for(found, each.reader)})

    # --- one socket's life

    async def serve(self, socket: WebSocket, ticket: str | None) -> None:
        if not _same_site(socket):
            await socket.close(code=MAY_NOT_READ)  # before accepting: the browser sees a 403
            return
        await socket.accept()
        found = await self._arrive(socket, ticket)
        if found is None:
            return
        try:
            await self.presence_for(found)
            await self._listen_to(found)
        finally:
            await self.leave(found)

    async def _arrive(self, socket: WebSocket, ticket: str | None) -> Socket | None:
        reader, name, ends, session = service.VISITOR, "", None, None
        if ticket:
            token = socket.cookies.get(SESSION_COOKIE)
            account = read_ticket(ticket, token)
            found: service.Reader | None = None
            if account is not None and token:
                session = hashlib.sha256(token.encode("utf-8")).hexdigest()
                async with self.database.sessions() as db:
                    # The ticket's session must still count: signed out, it opens nothing (#214).
                    if await service.session_counts(db, account, session):
                        found = await service.account(db, account)
                    names = await service.names(db, [account]) if found else {}
            if account is None or found is None:
                await socket.close(code=BAD_TICKET)
                return None
            reader, name, ends = found, names.get(account, "A member"), clock.now() + SIGNED_IN_LIFE
        address = client_address(cast(Request, socket))
        joined = Socket(socket, reader, name, address, ends, session)
        if not await self.join(joined):
            await socket.close(code=TOO_MANY)
            return None
        try:
            if reader.id is not None and not await self._still(joined):
                # A suspension or role change told while the socket was joining found
                # no socket to close; it's committed, so this read sees it.
                await self.leave(joined)
                await socket.close(code=BAD_TICKET)
                return None
        except BaseException:
            # Until `serve` has it, the socket is this method's to let go (CodeRabbit on #214).
            await self.leave(joined)
            await joined.close(RESTART)
            raise
        return joined

    async def _still(self, socket: Socket) -> bool:
        """Whether the account is still active with the roles the socket read,
        and its session still counts."""
        reader = socket.reader
        account = cast(uuid.UUID, reader.id)
        async with self.database.sessions() as db:
            if socket.session is not None and not await service.session_counts(
                db, account, socket.session
            ):
                return False
            now = await service.account(db, account)
        return now is not None and now.roles == reader.roles

    async def presence_for(self, socket: Socket) -> None:
        """A socket that just came: its account is seen now, and it hears who's online."""
        async with self.database.sessions() as db:
            if socket.reader.id is not None:
                await service.mark_seen(db, [socket.reader.id])
                await db.commit()
            found = await service.online_now(db)
        await socket.send({"type": "online", **service.online_for(found, socket.reader)})

    async def _listen_to(self, socket: Socket) -> None:
        ticker = asyncio.create_task(self._tick(socket))
        try:
            while True:
                try:
                    frame = await socket.socket.receive_text()
                except (WebSocketDisconnect, RuntimeError):
                    return
                code = await self._frame(socket, frame)
                if code is not None:
                    await socket.close(code)
                    return
        finally:
            ticker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await ticker

    async def _tick(self, socket: Socket) -> None:
        """A ping every 30 seconds; its session no longer counting, a plan's
        channel it no longer holds the plan for, no pong to the last one, or a
        signed-in socket's 10 minutes over, closes it."""
        while True:
            await asyncio.sleep(PING_EVERY)
            if socket.session is not None and not await self._session_counts(socket):
                await socket.close(BAD_TICKET)  # signed out, its end passed, or every session ended
                return
            refused = await self._plan_check(socket)
            if refused is not None:
                await socket.close(refused)
                return
            if socket.ponged < socket.pinged:
                await socket.close(NO_PONG)
                return
            if socket.ends is not None and clock.now() >= socket.ends:
                await socket.close(BAD_TICKET)
                return
            socket.pinged += 1
            if not await socket.send({"type": "ping", "n": socket.pinged}):
                return

    async def _session_counts(self, socket: Socket) -> bool:
        try:
            async with self.database.sessions() as db:
                return await service.session_counts(
                    db, cast(uuid.UUID, socket.reader.id), cast(str, socket.session)
                )
        except Exception:  # Postgres away a moment: the next tick asks again
            log.exception("community's live hub couldn't check a socket's session")
            return True

    async def _plan_check(self, socket: Socket) -> int | None:
        """Whether a signed-in socket on a plan's channel still holds the plan, as
        hook 9 says now (CodeRabbit on #214): None to go on, MAY_NOT_READ once it
        doesn't (no event says a plan ended), and RESTART when it can't be asked,
        so the socket comes back and is asked again as it opens rather than go on
        unchecked. Every other channel goes on: roles and suspensions close
        sockets when they change, and an open channel's readers stay."""
        channel = socket.channel
        if channel is None or channel.read != "entitled" or socket.reader.id is None:
            return None
        try:
            async with self.database.sessions() as db:
                may = (await service.readable(db, socket.reader, [channel]))[channel.id]
        except Exception:
            log.exception("community's live hub couldn't check a socket's plan")
            # Only while it still watches that channel: one it moved to stays (CodeRabbit on #214).
            return RESTART if socket.channel is channel else None
        return None if may or socket.channel is not channel else MAY_NOT_READ

    async def _frame(self, socket: Socket, frame: str) -> int | None:
        """What the client sent: None to go on, or the code to close with."""
        if len(frame) > MOST_FRAME:
            return CANT_READ
        try:
            sent = json.loads(frame)
        except ValueError:
            return CANT_READ
        if not isinstance(sent, dict) or len(sent) > 2:
            return CANT_READ
        if "pong" in sent:
            if not isinstance(sent["pong"], int) or isinstance(sent["pong"], bool):
                return CANT_READ
            socket.ponged = max(socket.ponged, min(sent["pong"], socket.pinged))
            return None
        if isinstance(sent.get("watch"), str):
            return await self._watch(socket, sent["watch"])
        if "conversation" in sent:
            if sent.get("typing") != "dm":
                return CANT_READ
            return await self._dm_typing(socket, sent["conversation"])
        if isinstance(sent.get("typing"), str):
            return await self._typing(socket, sent["typing"], sent.get("thread"))
        return CANT_READ

    async def _watch(self, socket: Socket, slug: str) -> int | None:
        async with self.database.sessions() as db:
            try:
                socket.channel = await service.open_channel(db, socket.reader, slug)
            except Problem as problem:
                socket.channel = None
                return NOT_THERE if problem.status == 404 else MAY_NOT_READ
        # Said once the socket is on the channel: what's sent from now on reaches it, so a
        # page reads again for what was sent between its read and the watch (0.4.2).
        await socket.send({"type": "watching", "channel": slug})
        return None

    async def _typing(self, socket: Socket, slug: str, thread: Any) -> int | None:
        channel = socket.channel
        if channel is None or channel.slug != slug:
            return CANT_READ
        if thread is not None:
            if not isinstance(thread, str):
                return CANT_READ
            try:
                thread = str(uuid.UUID(thread))
            except ValueError:
                return CANT_READ
        now = clock.now()
        if socket.reader.id is None or not service.post_scope(channel, socket.reader):
            return None  # only someone who may post there is ever typing
        if socket.typed is not None and now - socket.typed < TYPING_EVERY:
            return None
        socket.typed = now
        async with self.database.sessions() as db:
            await service.tell(
                db,
                {
                    "k": "typing",
                    "c": str(channel.id),
                    "u": str(socket.reader.id),
                    "n": socket.name,
                    "t": thread,
                },
            )
            await db.commit()
        return None

    async def _dm_typing(self, socket: Socket, conversation: Any) -> int | None:
        """The other participant hears the reader typing, at most every 3 seconds;
        dropped with no answer for anyone else, under a block or with DMs off."""
        if not isinstance(conversation, str):
            return CANT_READ
        try:
            ident = uuid.UUID(conversation)
        except ValueError:
            return CANT_READ
        me = socket.reader.id
        now = clock.now()
        if me is None or (socket.typed is not None and now - socket.typed < TYPING_EVERY):
            return None
        socket.typed = now
        async with self.database.sessions() as db:
            if not (await service.current(db)).direct_messages:
                return None
            found = await db.get(Conversation, ident)
            if found is None or me not in (found.a_id, found.b_id):
                return None
            if not await dms.may_write(db, found, me):
                return None
            await service.tell(
                db,
                {
                    "k": "dm_typing",
                    "v": str(found.id),
                    "u": str(me),
                    "n": socket.name,
                    "to": str(dms.other_of(found, me)),
                },
            )
            await db.commit()
        return None


_hubs: dict[int, Hub] = {}


def hub_for(database: Database) -> Hub:
    """The process's hub for this database."""
    found = _hubs.get(id(database))
    if found is None or found.database is not database:
        found = _hubs[id(database)] = Hub(database)
    return found
