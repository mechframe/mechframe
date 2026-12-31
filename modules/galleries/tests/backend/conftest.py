"""The backend tests' own fixtures: the kernel's registries hold galleries'
type, its versions and its search, as an app with galleries on does, for tests
that call the service without an app; and the media library's files have
addresses."""

from __future__ import annotations

import pytest

from kernel import audit, lifecycle, revisions, search, server_copy, storage
from kernel.settings import settings

FILES = "https://files.galleries.test"


@pytest.fixture(autouse=True)
def galleries_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    from galleries.lifecycle import PUBLISHABLE
    from galleries.revisions import REVISIONS
    from galleries.search import SEARCH

    monkeypatch.setattr(audit, "_owners", audit._owners | {"galleries", "media"})
    monkeypatch.setattr(lifecycle, "_publishable", {"galleries.album": PUBLISHABLE[0]})
    monkeypatch.setattr(search, "_sources", {"galleries.album": SEARCH[0]})
    monkeypatch.setattr(revisions, "_sources", {"galleries.album": REVISIONS[0]})
    monkeypatch.setattr(revisions, "_switches", None)
    monkeypatch.setattr(storage, "public_url", lambda key: f"{FILES}/{key}")
    monkeypatch.setitem(settings.models, server_copy.SECTION, server_copy.SiteSettings)
