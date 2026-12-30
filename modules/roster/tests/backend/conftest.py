"""The backend tests' own fixtures: the kernel's registries hold roster's
type, its versions, its vocabulary and its settings, as an app with roster on does, for
tests that call the service without an app; the media library's files have
addresses; `kernel.refs` holds roster's members and a stand-in module's
things (`probe.thing` and `probe.other`) to point at; and events said are
kept for the test to read. The contract suite, which runs the app, never has them."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import audit, events, refs, revisions, search, server_copy, storage, taxonomy
from kernel.settings import settings

FILES = "https://files.roster.test"


class Things(refs.Source):
    """A stand-in module's things, held in memory: `add` puts one there."""

    def __init__(self, kind: str, label: str) -> None:
        self.type = kind
        self.label = label
        self.held: dict[uuid.UUID, refs.Ref] = {}

    def add(self, title: str, *, live: bool = True, line: str = "") -> uuid.UUID:
        ident = uuid.uuid4()
        self.held[ident] = refs.Ref(
            id=ident,
            title=title,
            line=line,
            image=None,
            path=f"/things/{ident.hex[:8]}" if live else None,
            live=live,
        )
        return ident

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        return {each: self.held[each] for each in ids if each in self.held}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        # A page from the cursor's offset, and the next page's when there's more (cubic on #177).
        if cursor is not None and not cursor.isdigit():
            raise ValueError("not a page")
        start = int(cursor or 0)
        found = [ref for ref in self.held.values() if not q or q.lower() in ref.title.lower()]
        more = start + limit < len(found)
        return {
            "items": found[start : start + limit],
            "next_cursor": str(start + limit) if more else None,
        }


@pytest.fixture(autouse=True)
def said(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    """Every event roster says, by name and payload."""
    heard: list[tuple[str, Any]] = []

    async def emit(db: Any, name: str, payload: Any) -> int:
        heard.append((name, payload))
        return 1

    monkeypatch.setattr(events, "emit", emit)
    return heard


@pytest.fixture
def things() -> Things:
    return Things("probe.thing", "Things")


@pytest.fixture
def others() -> Things:
    return Things("probe.other", "Others")


@pytest.fixture(autouse=True)
def roster_installed(monkeypatch: pytest.MonkeyPatch, things: Things, others: Things) -> None:
    """The audit log takes roster's actions, and search, taxonomy, refs and
    settings know it, as an app with roster on does."""
    from roster.refs import REFS
    from roster.revisions import REVISIONS
    from roster.schemas import Settings
    from roster.search import SEARCH

    monkeypatch.setattr(audit, "_owners", audit._owners | {"roster", "media"})
    monkeypatch.setattr(search, "_sources", {"roster.profile": SEARCH[0]})
    monkeypatch.setattr(revisions, "_sources", {"roster.profile": REVISIONS[0]})
    monkeypatch.setattr(revisions, "_switches", None)
    discipline = taxonomy.Vocabulary("roster_discipline", "Disciplines", False, ("roster",))
    monkeypatch.setattr(
        taxonomy,
        "_declared",
        taxonomy.Declared(
            {"roster_discipline": discipline},
            {"roster.profile": frozenset({"roster_discipline"})},
        ),
    )
    monkeypatch.setattr(
        refs, "_sources", {"roster.profile": REFS[0], things.type: things, others.type: others}
    )
    monkeypatch.setattr(refs, "_switches", None)
    monkeypatch.setattr(storage, "public_url", lambda key: f"{FILES}/{key}")
    monkeypatch.setitem(settings.models, "roster", Settings)
    monkeypatch.setitem(settings.models, server_copy.SECTION, server_copy.SiteSettings)
