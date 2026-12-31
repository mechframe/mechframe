"""A file a module makes, such as a feed (hook 19, decision 0161): its
`server_copy.py`'s `MADE_FILES` at its manifest's `routes.files`, the tag a reader says it
has, and what every public page's head tells readers of."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy
from kernel.db import Database
from kernel.server_copy import Alternate, Entry, File, Moved, Page

from .conftest import AppFactory, Client, FakePages, public_module

RSS = "application/rss+xml"
FEED = '<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>é</channel></rss>'


@pytest.fixture(autouse=True)
def _as_it_was() -> Iterator[None]:
    served = server_copy._served
    server_copy._served = server_copy._Served()
    yield
    server_copy._served = served


class _Makes(server_copy.Files):
    """Answers by path, an error raised, and what it was asked."""

    def __init__(self, answers: Mapping[str, Any], others: Sequence[Any] | Exception = ()) -> None:
        self.answers = answers
        self.others = others
        self.asked: list[tuple[str, dict[str, str]]] = []

    async def file(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> File | Moved | None:
        self.asked.append((path, dict(params)))
        answer = self.answers.get(path)
        if isinstance(answer, Exception):
            raise answer
        assert answer is None or isinstance(answer, File | Moved)
        return answer

    async def alternates(self, db: AsyncSession) -> Sequence[Alternate]:
        if isinstance(self.others, Exception):
            await db.execute(text("SELECT no_such_column"))
        return self.others  # type: ignore[return-value]


def _app(app_factory: AppFactory, tmp_path: Path, *makes: _Makes, **more: Any) -> FastAPI:
    (tmp_path / "index.html").write_text(
        "<!doctype html><html><head><!-- page-head --><!-- /page-head --></head>"
        "<body><!-- page-body --><!-- /page-body --></body></html>",
        "utf-8",
    )
    notes = Page("Notes", "", server_copy.h1("Notes"))
    modules = [
        public_module(
            "notes",
            public=["/:slug"],
            pages=FakePages(
                {"/notes": notes, "/feed": notes},
                entries=[Entry("/notes", title="Notes"), Entry("/feed", title="Feed")],
            ),
        ),
        *(
            public_module(
                f"makes{at or ''}", makes=[f"/feed{at or ''}", f"/feed{at or ''}/:of"], files=each
            )
            for at, each in enumerate(makes)
        ),
    ]
    return app_factory(modules, **{"web_dist": str(tmp_path), "modules": "*", **more})


@pytest.mark.db
async def test_a_made_file_is_sent_as_its_own_type_and_only_once_to_who_has_it(
    app_factory: AppFactory, tmp_path: Path
) -> None:
    makes = _Makes({"/feed": File(FEED, RSS), "/feed/art": File(b"\x89PNG", "image/png")})
    async with Client(_app(app_factory, tmp_path, makes), drain=False) as client:
        sent = await client.get("/feed?utm_source=x")
        assert sent.status_code == 200
        assert sent.headers["content-type"] == "application/rss+xml; charset=utf-8"
        assert sent.headers["cache-control"] == "no-cache"
        assert sent.content == FEED.encode()
        tag = sent.headers["etag"]
        assert tag.startswith('W/"')
        for held in (tag, tag.removeprefix("W/"), f'"other", {tag}', "*"):
            again = await client.get("/feed", headers={"If-None-Match": held})
            assert (again.status_code, again.content) == (304, b""), held
            assert again.headers["etag"] == tag
        assert (await client.get("/feed", headers={"If-None-Match": '"other"'})).status_code == 200
        makes.answers = {**makes.answers, "/feed": File(FEED + "\n", RSS)}
        changed = await client.get("/feed", headers={"If-None-Match": tag})
        assert (changed.status_code, changed.headers["etag"] != tag) == (200, True)

        picture = await client.get("/feed/art")
        assert (picture.headers["content-type"], picture.content) == ("image/png", b"\x89PNG")
        assert makes.asked[-1] == ("/feed/art", {"of": "art"})
        head = await client.head("/feed")
        assert (head.status_code, head.content) == (200, b"")
        assert head.headers["content-type"].startswith(RSS)


@pytest.mark.db
async def test_nothing_there_is_a_404_a_move_is_a_move_and_no_database_is_a_503(
    app_factory: AppFactory, tmp_path: Path
) -> None:
    down = OperationalError("SELECT 1", {}, OSError("down"))
    makes = _Makes({"/feed/old": Moved("/feed"), "/feed/down": down})
    async with Client(_app(app_factory, tmp_path, makes), drain=False) as client:
        gone = await client.get("/feed/gone")
        assert gone.status_code == 404
        assert gone.headers["content-type"].startswith("text/html")
        moved = await client.get("/feed/old")
        assert (moved.status_code, moved.headers["location"]) == (301, "/feed")
        slash = await client.get("/feed/")
        assert (slash.status_code, slash.headers["location"]) == (301, "/feed")
        assert (await client.get("/feed/down")).status_code == 503


@pytest.mark.db
async def test_with_its_module_off_the_address_is_whoever_else_takes_it(
    app_factory: AppFactory, tmp_path: Path
) -> None:
    makes = _Makes({"/feed": File(FEED, RSS)}, [Alternate("New", "/feed", RSS)])
    app = _app(app_factory, tmp_path, makes, modules="notes")
    async with Client(app, drain=False) as client:
        page = await client.get("/feed")
        assert "<title>Notes" in page.text
        assert "alternate" not in page.text
    assert makes.asked == []


@pytest.mark.db
async def test_a_reader_of_the_site_is_told_its_a_file_and_no_list_of_pages_has_it(
    app_factory: AppFactory, tmp_path: Path, database: Database
) -> None:
    makes = _Makes({"/feed": File(FEED, RSS)})
    async with Client(_app(app_factory, tmp_path, makes), drain=False) as client:
        for listing in ("/sitemap.xml", "/llms.txt"):
            said = (await client.get(listing)).text
            assert "/notes" in said
            assert "/feed" not in said
        async with database.sessions() as db:
            read = await server_copy.read(db, "/feed")
            assert (read.kind, read.status, read.owner) == ("file", 200, "makes")
            assert (await server_copy.read(db, "/feed/none")).kind == "none"


@pytest.mark.db
async def test_every_public_page_names_them_and_a_failure_leaves_the_page(
    app_factory: AppFactory, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    first = _Makes({}, [Alternate('What\'s "new" & more', "/feed/a b", RSS), "not one"])
    broken = _Makes({}, RuntimeError("no"))
    last = _Makes({}, [Alternate("Notes", "/feed2", "application/atom+xml")])
    app = _app(app_factory, tmp_path, first, broken, last)
    said = [
        '<link rel="alternate" type="application/rss+xml" title="What&#x27;s &quot;new&quot; '
        '&amp; more" href="https://mechframe.test/feed/a%20b" />',
        '<link rel="alternate" type="application/atom+xml" title="Notes" '
        'href="https://mechframe.test/feed2" />',
    ]
    async with Client(app, drain=False) as client:
        for path in ("/notes", "/"):
            page = await client.get(path)
            assert page.status_code == 200
            assert page.text.count('rel="alternate"') == 2
            assert all(each in page.text for each in said), page.text
        for path in ("/nowhere", "/admin", "/sign-in"):
            assert 'rel="alternate"' not in (await client.get(path)).text, path
    assert "makes1's alternates couldn't be read (ProgrammingError)." in caplog.text


def test_a_modules_files_and_its_manifest_agree() -> None:
    makes = _Makes({})
    assert server_copy.build([public_module("feeds", makes=["/feed"], files=makes)])
    for wrong in (
        public_module("feeds", files=makes),
        public_module("feeds", makes=["/feed"]),
        public_module("feeds", makes=[], files=makes),
    ):
        with pytest.raises(ValueError, match="or neither does"):
            server_copy.build([wrong])
    with pytest.raises(ValueError, match=r"must be a server_copy\.Files"):
        server_copy.build([public_module("feeds", makes=["/feed"], files=object())])  # type: ignore[arg-type]
    for loose in ("/:anything", "/"):
        with pytest.raises(ValueError, match="fixed segment"):
            server_copy.build([public_module("feeds", makes=[loose], files=makes)])
    with pytest.raises(ValueError, match="kernel"):
        server_copy.build([public_module("feeds", makes=["/sitemap.xml"], files=makes)])
    with pytest.raises(ValueError, match="/feed"):
        server_copy.build(
            [
                public_module("feeds", makes=["/feed"], files=makes),
                public_module("pages", public=["/feed"], pages=FakePages()),
            ]
        )


@pytest.mark.parametrize(
    "media_type", ["text/html", "application/xhtml+xml", "rss", "text/xml; charset=x", "", "A/B"]
)
def test_a_made_file_is_never_a_page_and_names_its_type(media_type: str) -> None:
    with pytest.raises(ValueError, match="media type"):
        File("", media_type)


def test_a_made_file_is_text_or_bytes_and_an_alternate_is_on_this_site() -> None:
    with pytest.raises(ValueError, match="text or bytes"):
        File(None, RSS)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="isn't a path"):
        Alternate("Feed", "https://elsewhere.test/feed", RSS)
    with pytest.raises(ValueError, match="media type"):
        Alternate("Feed", "/feed", "rss")
