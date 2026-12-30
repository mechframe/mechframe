"""Fixtures for docs' tests: a folder of guides written for one test, the
site's options given and taken back, and a session on the migrated test
database (the root conftest's `migrated_url`)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from textwrap import dedent
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, options

HEAD = "---\ntitle: {title}\nsummary: What {title} is for.\n---\n"

#: Writes guides by name: `{"install": "## One"}`. Words alone get a title and a summary.
Write = Callable[[dict[str, str]], Path]


@pytest.fixture
def write(tmp_path: Path) -> Write:
    def written(files: dict[str, str]) -> Path:
        folder = tmp_path / "guides"
        for name, body in files.items():
            at = folder / f"{name}.md"
            at.parent.mkdir(parents=True, exist_ok=True)
            text = dedent(body).strip("\n") + "\n"
            if not text.startswith("---"):
                text = HEAD.format(title=name.rpartition("/")[2].title()) + text
            at.write_text(text, encoding="utf-8")
        return folder

    return written


@pytest.fixture(autouse=True)
def give() -> Iterator[Callable[[object | None], None]]:
    """Gives docs its options, as the site's code does; none until it's called."""
    before = dict(options._installed)

    def given(value: object | None) -> None:
        options.install({} if value is None else {"docs": value})

    given(None)
    yield given
    options.install(before)


@pytest_asyncio.fixture(loop_scope="session")
async def db(migrated_url: str) -> AsyncIterator[AsyncSession]:
    database = Database(migrated_url, pool_size=2, max_overflow=2)
    async with database.sessions() as session:
        yield session
    await database.dispose()


@pytest.fixture
def searched(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Site search holding docs' type, as an app with docs on does."""
    from docs.search import SEARCH

    from kernel import search

    monkeypatch.setattr(search, "_sources", {"docs.page": SEARCH[0]})
    return SEARCH[0]
