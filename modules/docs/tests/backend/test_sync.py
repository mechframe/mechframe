"""What site search and `docs_page` keep of the guides, and the server copy
crawlers read (`dev plans/contracts/docs.md` §2 and §3)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
import pytest_asyncio
from docs.public import Docs, Folder, Section
from docs.server_copy import PAGES
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from docs import jobs, service
from kernel import Database, clock, server_copy
from kernel import jobs as kernel_jobs
from kernel.email import LogMailer
from kernel.settings import settings

from ..conftest import Write

pytestmark = pytest.mark.db

Give = Callable[[object | None], None]


@pytest_asyncio.fixture(autouse=True, loop_scope="session")
async def nothing_kept(db: AsyncSession, searched: Any) -> AsyncIterator[None]:
    """`docs_page` is the whole site's, so each test starts and ends with none."""
    await service.sync(db)
    await db.commit()
    yield
    await db.rollback()
    await db.execute(text("DELETE FROM docs_page"))
    await db.execute(text("DELETE FROM kernel_search_document WHERE content_type = 'docs.page'"))
    await db.commit()


@pytest.fixture(autouse=True)
def site(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(settings.models, server_copy.SECTION, server_copy.SiteSettings)


async def _found(db: AsyncSession) -> dict[str, tuple[str, str]]:
    rows = await db.execute(
        text(
            "SELECT path, title, body FROM kernel_search_document "
            "WHERE content_type = 'docs.page'"
        )
    )
    return {row.path: (row.title, row.body) for row in rows}


def _guides(write: Write, **files: str) -> Docs:
    return Docs(write(files), (Section("Start", tuple(files)),))


async def test_a_sync_keeps_search_as_the_guides_are(
    db: AsyncSession, write: Write, give: Give, monkeypatch: pytest.MonkeyPatch
) -> None:
    give(_guides(write, one="Boil it.", two="Pour it."))
    await service.sync(db)
    assert await _found(db) == {
        "/docs/one": ("One", "What One is for. Boil it."),
        "/docs/two": ("Two", "What Two is for. Pour it."),
    }
    before = await service.changes(db)

    # One changes, and the other keeps its date.
    later = clock.now() + (clock.now() - before["/docs/one"])
    monkeypatch.setattr(clock, "now", lambda: later)
    give(_guides(write, one="Boil it twice.", two="Pour it."))
    await service.sync(db)
    after = await service.changes(db)
    assert (after["/docs/one"], after["/docs/two"]) == (later, before["/docs/two"])
    assert (await _found(db))["/docs/one"][1] == "What One is for. Boil it twice."

    # A second run with nothing new writes nothing.
    await service.sync(db)
    assert await service.changes(db) == after


async def test_a_guide_thats_gone_is_taken_out(db: AsyncSession, write: Write, give: Give) -> None:
    give(_guides(write, one="Boil it."))
    await service.sync(db)
    give(None)
    await service.sync(db)
    assert await _found(db) == {}
    assert await service.changes(db) == {}


async def test_a_worker_s_first_run_puts_back_what_search_lost(
    db: AsyncSession,
    migrated_url: str,
    write: Write,
    give: Give,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """docs taken off a site and put back finds its table as it was, and none of its
    guides in search, since the kernel's reindex dropped them meanwhile."""
    give(_guides(write, one="Boil it."))
    await service.sync(db)
    await db.commit()
    dated = await service.changes(db)
    database = Database(migrated_url, pool_size=1, max_overflow=0)
    ctx = kernel_jobs.Context(uuid.uuid4(), "docs.sync", 1, database, LogMailer())
    monkeypatch.setattr(jobs, "_started", False)
    for restored in (True, False):
        await db.execute(text("DELETE FROM kernel_search_document"))
        await db.commit()
        await jobs.sync.run(ctx, {})
        # The runs after it look only for what changed.
        assert list(await _found(db)) == (["/docs/one"] if restored else [])
        assert await service.changes(db) == dated
        await db.commit()
    await database.dispose()


async def test_a_reindex_reads_every_guide(
    db: AsyncSession, write: Write, give: Give, searched: Any
) -> None:
    site = _guides(write, one="Boil it.", two="Pour it.")
    give(site)
    await service.sync(db)
    every = [each async for each in searched.documents(db)]
    assert [(each.path, each.title) for each in every] == [
        ("/docs/one", "One"),
        ("/docs/two", "Two"),
    ]
    assert await searched.document(db, every[0].id) == every[0]
    give(None)
    assert await searched.document(db, every[0].id) is None
    assert [each async for each in searched.documents(db)] == []


# --- the server copy --------------------------------------------------------------------------

EVERYTHING = """
---
title: One
summary: What it's for.
badge: Stable
detail: Version 0.1.14
---
## Add it
```
a < b
```
![A kettle](/pictures/kettle.png "On the hob.") 1200x785

::: say
Boil & pour.
:::
::: note
Hot.
:::
::: tabs Your computer
== Windows
Left.
== Mac
Right.
:::
::: choose
== Yes
- Now
== No
- Later
:::
::: rows
== For you
A cup.
:::
"""


async def _page(db: AsyncSession, path: str, **params: str) -> Any:
    assert PAGES is not None
    return await PAGES.page(db, path, params)


async def test_a_crawler_reads_every_part(db: AsyncSession, write: Write, give: Give) -> None:
    folder = write({"one": EVERYTHING, "two": "Pour it."})
    give(Docs(folder, (Section("Start", ("one", "two")),), edit="https://git.test/edit/{file}"))
    await service.sync(db)
    page = await _page(db, "/docs/one", page="one")
    assert page.title.startswith("One")
    assert page.description == "What it's for."
    assert str(page.words) == (
        "<article><h1>One</h1><p>Stable · Version 0.1.14</p><p>What it&#x27;s for.</p>"
        '<h2 id="add-it">Add it</h2><pre><code>a &lt; b</code></pre>'
        '<figure><img src="/pictures/kettle.png" alt="A kettle" width="1200" height="785">'
        "<figcaption>On the hob.</figcaption></figure>"
        "<p>Boil &amp; pour.</p><p>Note</p><p>Hot.</p>"
        "<section><h3>Windows</h3><p>Left.</p></section>"
        "<section><h3>Mac</h3><p>Right.</p></section>"
        '<section><h2 id="yes">Yes</h2><ul>\n<li>Now</li>\n</ul></section>'
        '<section><h2 id="no">No</h2><ul>\n<li>Later</li>\n</ul></section>'
        "<section><h3>For you</h3><p>A cup.</p></section>"
        '<p><a href="/docs/two">Next: Two</a></p>'
        '<p><a href="https://git.test/edit/one.md">Suggest a change to this page</a></p>'
        "</article>"
    )
    (data,) = page.data
    assert (data["@type"], data["headline"]) == ("TechArticle", "One")
    assert data["url"].endswith("/docs/one")
    assert data["dateModified"] == page.modified.isoformat()
    assert page.image == "/pictures/kettle.png"


async def test_where_an_address_goes(db: AsyncSession, write: Write, give: Give) -> None:
    folder = write({"one": "Hi.", "parts/index": "All.", "parts/lid": "Lid."})
    give(
        Docs(
            folder,
            (Section("Start", ("one", Folder("parts"))),),
            moved={"setup": "one", "bits/lid": "parts/lid"},
        )
    )
    # Tomorrow's first guide may be another, so nobody should remember today's for good.
    assert await _page(db, "/docs") == server_copy.Moved("/docs/one", permanent=False)
    assert await _page(db, "/docs/setup", page="setup") == server_copy.Moved("/docs/one")
    moved = await _page(db, "/docs/bits/lid", folder="bits", page="lid")
    assert moved == server_copy.Moved("/docs/parts/lid")
    assert (await _page(db, "/docs/parts", page="parts")).title.startswith("Index")
    assert (await _page(db, "/docs/parts/lid", folder="parts", page="lid")) is not None
    assert await _page(db, "/docs/gone", page="gone") is None


async def test_the_sitemap_lists_every_guide(db: AsyncSession, write: Write, give: Give) -> None:
    assert PAGES is not None
    assert list(await PAGES.sitemap(db)) == []
    give(_guides(write, one="Hi.", two="Hi."))
    await service.sync(db)
    entries = list(await PAGES.sitemap(db))
    assert [(each.path, each.title, each.description) for each in entries] == [
        ("/docs/one", "One", "What One is for."),
        ("/docs/two", "Two", "What Two is for."),
    ]
    assert all(each.modified is not None for each in entries)


async def test_a_site_with_no_guides_answers_nothing(db: AsyncSession) -> None:
    assert await _page(db, "/docs") is None
    assert service.menu().model_dump() == {"sections": []}
