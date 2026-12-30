"""The backend tests' own fixtures: the kernel's registries hold
discography's type, actions and settings, as an app with it on does, for
tests that call the service without an app; storage is a dict in memory; events
said are kept for the test to read; and `collective` gives members to link a
name to."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import (
    audit,
    events,
    lifecycle,
    refs,
    revisions,
    search,
    server_copy,
    storage,
    uploads,
)
from kernel.settings import settings

FILES = "https://files.music.test"
PICTURE = f"{FILES}/petro.jpg"


class Store:
    """The two buckets, in memory: `storage`'s `put`, `download` and `delete`,
    and what `kernel.uploads` asks of it for a file of one PUT."""

    def __init__(self) -> None:
        self.files: dict[tuple[str, bool], bytes] = {}
        #: Each file's type and download name, as it was stored.
        self.told: dict[tuple[str, bool], tuple[str, str | None]] = {}
        self.on = True

    async def put(
        self,
        key: str,
        data: Any,
        *,
        content_type: str,
        public: bool = False,
        filename: str | None = None,
    ) -> storage.StoredFile:
        if not self.on:
            raise storage.StorageNotConfigured("Storage is off.")
        body = data if isinstance(data, bytes) else data.read()
        self.files[(key, public)] = body
        self.told[(key, public)] = (content_type, storage._named(storage._attachment(filename)))
        return storage.StoredFile(key, len(body), content_type, False)

    async def signed_put(
        self, key: str, *, content_type: str, size: int, filename: str | None = None, **_: Any
    ) -> storage.SignedPut:
        named = storage._attachment(filename)
        return storage.SignedPut(
            f"https://bucket.test/{key}",
            {"Content-Type": content_type, "Content-Disposition": named},
        )

    async def head(self, key: str, *, public: bool = False) -> storage.StoredFile | None:
        found = self.files.get((key, public))
        if found is None:
            return None
        content_type, name = self.told[(key, public)]
        return storage.StoredFile(key, len(found), content_type, False, name)

    async def peek(self, key: str, n: int, *, public: bool = False) -> bytes | None:
        found = self.files.get((key, public))
        return None if found is None else found[:n]

    async def copy(self, source: str, key: str, *, public: bool = False) -> None:
        self.files[(key, public)] = self.files[(source, public)]
        self.told[(key, public)] = self.told[(source, public)]

    async def download(self, key: str, into: Any, *, public: bool = False) -> bool:
        found = self.files.get((key, public))
        if found is None:
            return False
        into.write(found)
        into.seek(0)
        return True

    async def delete(self, key: str, *, public: bool = False) -> None:
        self.files.pop((key, public), None)

    def keys(self, public: bool) -> list[str]:
        return sorted(key for key, is_public in self.files if is_public == public)

    def masters(self) -> list[str]:
        """The masters kept, a ticket's own file aside: that one's the prune's."""
        return [key for key in self.keys(public=False) if key.startswith("discography/masters/")]


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    found = Store()
    for name in ("put", "download", "delete", "signed_put", "head", "peek", "copy"):
        monkeypatch.setattr(storage, name, getattr(found, name))
    monkeypatch.setattr(
        uploads, "storage_missing", lambda _: [] if found.on else ["STORAGE_BUCKET"]
    )
    return found


@pytest.fixture(autouse=True)
def said(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    """Every event discography says, by name and payload."""
    heard: list[tuple[str, Any]] = []

    async def emit(db: Any, name: str, payload: Any) -> int:
        heard.append((name, payload))
        return 1

    monkeypatch.setattr(events, "emit", emit)
    return heard


@pytest.fixture(autouse=True)
def discography_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The audit log takes discography's actions; the lifecycle, search, versions and
    settings know it, as an app with it on does; files have addresses."""
    from discography.lifecycle import PUBLISHABLE
    from discography.revisions import REVISIONS
    from discography.schemas import Settings
    from discography.search import SEARCH

    monkeypatch.setattr(audit, "_owners", audit._owners | {"discography", "media"})
    monkeypatch.setattr(lifecycle, "_publishable", {"discography.release": PUBLISHABLE[0]})
    monkeypatch.setattr(search, "_sources", {"discography.release": SEARCH[0]})
    monkeypatch.setattr(revisions, "_sources", {each.type: each for each in REVISIONS})
    monkeypatch.setattr(revisions, "_switches", None)
    monkeypatch.setattr(storage, "public_url", lambda key: f"{FILES}/{key}")
    monkeypatch.setitem(settings.models, "discography", Settings)
    monkeypatch.setitem(settings.models, server_copy.SECTION, server_copy.SiteSettings)


@dataclass
class Members(refs.Source):
    """Members, in memory: `add` one, `hide` it or `drop` it."""

    type: str = "roster.profile"
    label: str = "Members"
    items: dict[uuid.UUID, refs.Ref] = field(default_factory=dict)
    asked: list[Any] = field(default_factory=list)

    def add(self, name: str = "petroTHAdestroyer", *, shown: bool = True) -> uuid.UUID:
        ident = uuid.uuid4()
        path = f"/collective/m-{ident.hex[:8]}" if shown else None
        self.items[ident] = refs.Ref(ident, name, "MC and producer", PICTURE, path, shown)
        return ident

    def hide(self, ident: uuid.UUID) -> None:
        self.items[ident] = replace(self.items[ident], live=False, path=None)

    def drop(self, ident: uuid.UUID) -> None:
        del self.items[ident]

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        self.asked.append(("find", sorted(ids)))
        return {each: self.items[each] for each in ids if each in self.items}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        self.asked.append(("pick", q, cursor, limit))
        found = [each for each in self.items.values() if not q or q.lower() in each.title.lower()]
        if cursor is not None and not cursor.isdecimal():
            raise ValueError(f"{cursor!r} isn't a page of these members.")
        start = int(cursor) if cursor else 0
        end = start + limit
        return {"items": found[start:end], "next_cursor": str(end) if end < len(found) else None}


class Switches:
    """Whether roster is on: it is until a test turns it off."""

    def __init__(self) -> None:
        self.off = False

    async def on(self, db: AsyncSession, *, fresh: bool = False) -> frozenset[str]:
        return frozenset() if self.off else frozenset({"roster"})


@dataclass
class Collective:
    members: Members
    switches: Switches


@pytest.fixture
def collective() -> Iterator[Collective]:
    found = Collective(Members(), Switches())
    refs.install({"roster.profile": found.members}, found.switches)
    yield found
    refs.install({}, None)
