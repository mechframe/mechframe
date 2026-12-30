"""The backend tests' own fixtures: `kernel.refs` holds a source of made-up
things (`music.track`), each live and open unless a test says otherwise;
settings know comments' section; the bot check, the filters, notifications and
mail are stood in and recorded; and people are accounts in the database."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import bot, refs
from kernel.settings import settings

from ..conftest import make_person


@dataclass
class Things(refs.Source):
    """Things of one type, in memory: `add` one, `close` it, or make it a draft."""

    type: str = "music.track"
    label: str = "Tracks"
    items: dict[uuid.UUID, refs.Ref] = field(default_factory=dict)

    def add(self, *, live: bool = True) -> uuid.UUID:
        ident = uuid.uuid4()
        self.items[ident] = refs.Ref(
            ident, "Catalyst", "petro", None, f"/music/{ident.hex[:8]}" if live else None, live
        )
        return ident

    def close(self, ident: uuid.UUID) -> None:
        self.items[ident] = replace(self.items[ident], open=False)

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        return {each: self.items[each] for each in ids if each in self.items}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        return {"items": list(self.items.values())[:limit], "next_cursor": None}


class Switches:
    async def on(self, db: AsyncSession, *, fresh: bool = False) -> frozenset[str]:
        return frozenset({"music", "comments"})


@pytest.fixture
def tracks() -> Iterator[Things]:
    from comments.refs import Comments

    things = Things()
    refs.install({"music.track": things, "comments.comment": Comments()}, Switches())
    yield things
    refs.install({}, None)


@pytest.fixture(autouse=True)
def comments_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings know comments' section, as an app with it on does."""
    from comments.schemas import Settings

    monkeypatch.setitem(settings.models, "comments", Settings)


@dataclass
class Sent:
    """What went out: the bot check's verdict to give, notices and mails."""

    verdict: Any = field(default_factory=bot.Pass)
    held_words: tuple[str, ...] = ()
    notices: list[tuple[uuid.UUID, str, dict[str, Any], str | None]] = field(default_factory=list)
    mails: list[dict[str, Any]] = field(default_factory=list)


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> Sent:
    from comments import service

    found = Sent()

    async def verify(request: Any, proof: Any, *, form: str, db: AsyncSession) -> Any:
        assert form == "comments.comment"
        return found.verdict

    async def screen(db: AsyncSession, text: str) -> Any:
        from kernel import moderation

        held = tuple(word for word in found.held_words if word in text)
        return moderation.Screen(bool(held), ("term",) if held else ())

    async def notify(
        db: AsyncSession, user_id: uuid.UUID, key: str, context: Any, *, link: str | None = None
    ) -> None:
        found.notices.append((user_id, key, dict(context), link))

    def render(template: str, values: Any) -> Any:
        return type(
            "Rendered", (), {"subject": template, "text": repr(dict(values)), "html": None}
        )()

    async def queue_message(
        db: AsyncSession,
        to: str,
        subject: str,
        text: str,
        html: Any = None,
        headers: Any = None,
        *,
        kind: str | None = None,
    ) -> None:
        assert kind == subject, "an email's kind is its template's name"
        found.mails.append(
            {"to": to, "template": subject, "values": text, "headers": dict(headers or {})}
        )

    monkeypatch.setattr(service.bot, "verify", verify)
    monkeypatch.setattr(service.moderation, "screen", screen)
    monkeypatch.setattr(service.notifications, "notify", notify)
    monkeypatch.setattr(service.email, "render", render)
    monkeypatch.setattr(service.email, "queue_message", queue_message)
    monkeypatch.setattr(service.email, "site_url", lambda: "https://mechframe.test")
    return found


@dataclass(frozen=True)
class Who:
    """A person as the routes hand one to the service."""

    id: uuid.UUID
    email: str
    email_verified_at: datetime | None


async def member(db: AsyncSession, *, verified: bool = True, name: str | None = None) -> Who:
    ident, email = await make_person(db, name=name)
    return Who(ident, email, datetime(2026, 11, 1, tzinfo=UTC) if verified else None)
