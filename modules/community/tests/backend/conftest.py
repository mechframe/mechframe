"""The backend tests' own fixtures: settings know community's section and give
the test's own values; the kernel's registries hold community's moderation
kind and reference source, a source of made-up things (`music.track`) and a
plan that grants channels (hook 9), each put back as it stood after the test;
account pages (hook 11's third part) answer for whom a test gives one; the
filters and notices are stood in and recorded; what's told to the live
sockets is recorded as it goes out; and the clock can move on."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any

import pytest
from community import service
from community.models import Channel
from community.schemas import Settings
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, entitlements, moderation, refs
from kernel.settings import settings

from ..conftest import Who


@pytest.fixture(autouse=True)
def community_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings know community's section, as an app with it on does."""
    monkeypatch.setitem(settings.models, "community", Settings)


@dataclass
class Configured:
    value: Settings = field(default_factory=lambda: Settings(badges=[]))


@pytest.fixture(autouse=True)
def config(monkeypatch: pytest.MonkeyPatch) -> Configured:
    """The test's own settings: the saved ones are the whole database's."""
    found = Configured()

    async def current(db: AsyncSession) -> Settings:
        return found.value

    monkeypatch.setattr(service, "current", current)
    return found


@pytest.fixture(autouse=True)
def kinds() -> Iterator[None]:
    from community.moderation import Reportable, ReportableDm

    previous = dict(moderation._kinds)
    moderation.install(
        {**previous, "community.message": Reportable(), "community.dm": ReportableDm()}
    )
    yield
    moderation.install(previous)


@dataclass
class Things(refs.Source):
    """Things of one type, in memory: `add` one, or make it a draft."""

    type: str = "music.track"
    label: str = "Tracks"
    items: dict[uuid.UUID, refs.Ref] = field(default_factory=dict)

    def add(self, *, live: bool = True, title: str = "Catalyst") -> uuid.UUID:
        ident = uuid.uuid4()
        self.items[ident] = refs.Ref(
            ident, title, "petro", None, f"/music/{ident.hex[:8]}" if live else None, live
        )
        return ident

    def hide(self, ident: uuid.UUID) -> None:
        self.items[ident] = replace(self.items[ident], live=False, path=None)

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        return {each: self.items[each] for each in ids if each in self.items}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        return {"items": list(self.items.values())[:limit], "next_cursor": None}


@pytest.fixture
def tracks() -> Iterator[Things]:
    from community.refs import Messages

    previous = (dict(refs._sources), dict(refs._pointers), dict(refs._pages), refs._switches)
    things = Things()
    refs.install({"music.track": things, "community.message": Messages()}, None)
    yield things
    refs.install(previous[0], previous[3], pointers=previous[1], pages=previous[2])


@dataclass
class People(refs.Pages):
    """The pages the site shows for some accounts: `add` one."""

    found: dict[uuid.UUID, str] = field(default_factory=dict)

    def add(self, person: uuid.UUID, path: str) -> None:
        self.found[person] = path

    async def pages(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        return {
            each: refs.Ref(each, "A page", "", None, self.found[each], True)
            for each in ids
            if each in self.found
        }


@pytest.fixture
def pages() -> Iterator[People]:
    previous = (dict(refs._sources), dict(refs._pointers), dict(refs._pages), refs._switches)
    found = People()
    refs.install(previous[0], None, pointers=previous[1], pages={"roster": [found]})
    yield found
    refs.install(previous[0], previous[3], pointers=previous[1], pages=previous[2])


@dataclass
class Plans(entitlements.Source):
    """A plan whose members open the channels it's given: `allow` one."""

    kind: str = service.ENTITLED
    members: set[tuple[uuid.UUID, str]] = field(default_factory=set)

    def allow(self, person: uuid.UUID, channel: uuid.UUID) -> None:
        self.members.add((person, str(channel)))

    async def grant(
        self, db: AsyncSession, subject: entitlements.Subject, resource_id: str
    ) -> entitlements.Grant | None:
        if subject.user_id is not None and (subject.user_id, resource_id) in self.members:
            return entitlements.Grant("plan")
        return None

    async def offers(self, db: AsyncSession, resource_id: str) -> list[entitlements.Offer]:
        return [entitlements.Offer("Join Gold", "/plans/gold")]


@pytest.fixture
def plans() -> Iterator[Plans]:
    previous = (entitlements._sources, entitlements._switches)
    found = Plans()
    entitlements.install([("plans", found)], None)
    yield found
    entitlements.install(previous[0], previous[1])


@dataclass
class Sent:
    """What went out: the words the filters hold, the notices, what the sockets were told."""

    held_words: tuple[str, ...] = ()
    notices: list[tuple[uuid.UUID, str, dict[str, Any], str | None]] = field(default_factory=list)
    told: list[dict[str, Any]] = field(default_factory=list)

    def to(self, key: str) -> list[uuid.UUID]:
        return [person for person, found, _, _ in self.notices if found == key]


@pytest.fixture(autouse=True)
def sent(monkeypatch: pytest.MonkeyPatch) -> Sent:
    found = Sent()
    tell = service.tell

    async def screen(db: AsyncSession, text: str) -> moderation.Screen:
        held = any(word in text for word in found.held_words)
        return moderation.Screen(held, ("term",) if held else ())

    async def notify(
        db: AsyncSession, user_id: uuid.UUID, key: str, context: Any, *, link: str | None = None
    ) -> None:
        found.notices.append((user_id, key, dict(context), link))

    async def told(db: AsyncSession, what: Any) -> None:
        found.told.append(dict(what))
        await tell(db, what)

    monkeypatch.setattr(service.moderation, "screen", screen)
    monkeypatch.setattr(service.notifications, "notify", notify)
    monkeypatch.setattr(service, "tell", told)
    return found


@dataclass
class Later:
    """The clock, moved on by `by`."""

    offset: timedelta = timedelta()

    def by(self, **amount: float) -> None:
        self.offset += timedelta(**amount)


@pytest.fixture
def later(monkeypatch: pytest.MonkeyPatch) -> Later:
    found = Later()
    real = clock.now

    def now() -> datetime:
        return real() + found.offset

    monkeypatch.setattr(clock, "now", now)
    return found


def slug() -> str:
    """A channel's slug no other test uses."""
    return f"c-{uuid.uuid4().hex[:12]}"


async def make_channel(db: AsyncSession, **fields: Any) -> Channel:
    """A channel, committed: everyone reads, members post, unless `fields` say otherwise."""
    channel = Channel(
        id=uuid.uuid4(),
        slug=fields.pop("slug", None) or slug(),
        position=fields.pop("position", 1000),
        read=fields.pop("read", "everyone"),
        post=fields.pop("post", "members"),
        read_roles=fields.pop("read_roles", []),
        post_roles=fields.pop("post_roles", []),
        slow_seconds=fields.pop("slow_seconds", 0),
        announces=fields.pop("announces", []),
        topic=fields.pop("topic", None),
        archived_at=fields.pop("archived_at", None),
    )
    assert not fields, fields
    db.add(channel)
    await db.commit()
    return channel


async def as_reader(db: AsyncSession, who: Who | None) -> service.Reader:
    return await service.reader(db, who)
