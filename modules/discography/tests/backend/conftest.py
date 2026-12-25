"""The backend tests' own fixtures: the kernel's registries hold
discography's type, actions and settings, as an app with it on does, for
tests that call the service without an app; storage is a dict in memory; and
events said are kept for the test to read."""

from __future__ import annotations

from typing import Any

import pytest

from kernel import audit, events, lifecycle, search, server_copy, storage, uploads
from kernel.settings import settings

FILES = "https://files.music.test"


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
    """The audit log takes discography's actions; the lifecycle, search and
    settings know it, as an app with it on does; files have addresses."""
    from discography.lifecycle import PUBLISHABLE
    from discography.schemas import Settings
    from discography.search import SEARCH

    monkeypatch.setattr(audit, "_owners", audit._owners | {"discography", "media"})
    monkeypatch.setattr(lifecycle, "_publishable", {"discography.release": PUBLISHABLE[0]})
    monkeypatch.setattr(search, "_sources", {"discography.release": SEARCH[0]})
    monkeypatch.setattr(storage, "public_url", lambda key: f"{FILES}/{key}")
    monkeypatch.setitem(settings.models, "discography", Settings)
    monkeypatch.setitem(settings.models, server_copy.SECTION, server_copy.SiteSettings)
