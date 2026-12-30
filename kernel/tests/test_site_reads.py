"""The site as a module may read it (decision 0149): `server_copy.listed` and
`read` against what the shell answers a visitor on the same app, the picture a
module makes for a page with none of its own, where a page is written, and a
jobs worker told the site's pages."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, ClassVar

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import revisions, search, server_copy
from kernel.db import Database
from kernel.modules import InstalledModule
from kernel.server_copy import Entry, Moved, Page, Picture, Read
from kernel.settings import settings
from kernel.worker import create_worker

from .conftest import AppFactory, Client, FakePages, make_config, public_module

INDEX = (
    "<!doctype html><html><head><!-- page-head --><!-- /page-head --></head>"
    '<body><div id="root"><!-- page-body --><!-- /page-body --></div></body></html>'
)
MADE = Picture("https://files.test/seo/made.png", 1200, 630)


@pytest.fixture(autouse=True)
def _as_it_was() -> Iterator[None]:
    """What an app in this file leaves behind isn't the next suite's."""
    served, pictures = server_copy._served, dict(server_copy._pictures)
    hidden = server_copy._site.hidden
    server_copy._served = server_copy._Served()
    yield
    server_copy._served = served
    server_copy.install_pictures(pictures)
    server_copy._site.hidden = hidden


class _Breaks(FakePages):
    """Pages that answer, but for `/notes/broken`, a fault in the module's code,
    and `/notes/unread`, a statement Postgres refuses."""

    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> Page | Moved | None:
        if path == "/notes/broken":
            raise KeyError("a name nobody should read")
        if path == "/notes/unread":
            await db.execute(text("SELECT no_such_column FROM kernel_module_state"))
        return await super().page(db, path, params)


class _Drawn(server_copy.Pictures):
    def __init__(self, answers: Mapping[str, Any]) -> None:
        self.answers = answers
        self.asked: list[str] = []

    async def picture(self, db: AsyncSession, path: str) -> Picture | None:
        self.asked.append(path)
        answer = self.answers.get(path)
        if isinstance(answer, Exception):
            raise answer
        return answer  # type: ignore[no-any-return]


NOTES: dict[str, Page | Moved | None] = {
    "/notes": Page("Notes", "Every note.", [server_copy.h1("Notes"), server_copy.p("A & b")]),
    "/notes/own": Page("Own", "It has a picture.", server_copy.h1("Own"), image="/own.png"),
    "/notes/a b": Page("Spaces", "", server_copy.h1("Spaces"), query="?page=2"),
    "/notes/old": Moved("/notes/own#part"),
    "/notes/soon": Moved("/notes", permanent=False),
}
ENTRIES = [Entry("/notes"), Entry("/notes/own"), Entry("/notes"), Entry("/notes/x", noindex=True)]


def _app(
    app_factory: AppFactory, tmp_path: Path, *, drawn: Mapping[str, Any] | None = None, **more: Any
) -> FastAPI:
    built = tmp_path / "dist"
    built.mkdir(exist_ok=True)
    (built / "index.html").write_text(INDEX, "utf-8")
    (built / "guide.pdf").write_text("a file", "utf-8")
    pages = _Breaks(NOTES, entries=ENTRIES)
    modules = [
        public_module(
            "notes",
            public=["/notes", "/notes/:slug"],
            member=["/library"],
            pages=pages,
            name="Notes",
        ),
        public_module("shop", public=["/shop"], pages=FakePages({"/shop": NOTES["/notes"]})),
        public_module("draws", pictures=None if drawn is None else _Drawn(drawn)),
    ]
    values = {"site_name": "Test Site", "modules": "notes,draws", "web_dist": str(built), **more}
    return app_factory(modules, **values)


def _title(answer: httpx.Response) -> str:
    found = re.search("<title>(.*?)</title>", answer.text)
    assert found is not None
    return found.group(1)


@pytest.mark.db
async def test_read_says_what_the_shell_answers(
    app_factory: AppFactory, tmp_path: Path, database: Database
) -> None:
    app = _app(app_factory, tmp_path)
    kinds = {
        "/": "page",  # the kernel's home page
        "/notes": "page",
        "/notes/own": "page",
        "/notes/a b": "page",
        "/notes/old": "moved",
        "/notes/soon": "moved",
        "/notes/": "moved",
        "/notes/nothing": "none",
        "/nowhere": "none",
        "/shop": "none",  # its module is off
        "//elsewhere.test": "none",
        "/guide.pdf": "file",
        "/library": "closed",
        "/sign-in": "closed",
        "/admin/people": "closed",
        "/notes/unread": "failed",
    }
    async with Client(app, drain=False) as client:
        for path, kind in kinds.items():
            answer = await client.get(httpx.URL("http://testserver").copy_with(path=path))
            async with database.sessions() as db:
                found = await server_copy.read(db, path)
                await db.execute(text("SELECT 1"))  # whatever it read, the session is still good
            assert (path, found.kind, found.status) == (path, kind, answer.status_code)
            if found.page is not None:
                assert _title(answer) == found.page.title
                assert f'<link rel="canonical" href="{found.url}" />' in answer.text
                assert found.words in answer.text
            if found.to is not None:
                assert answer.headers["location"] == found.to


@pytest.mark.db
async def test_a_page_whose_code_fails_is_failed_and_named_by_no_message(
    app_factory: AppFactory, tmp_path: Path, database: Database, caplog: pytest.LogCaptureFixture
) -> None:
    async with Client(_app(app_factory, tmp_path), drain=False), database.sessions() as db:
        assert await server_copy.read(db, "/notes/broken") == Read("failed", 500)
        assert (await server_copy.read(db, "/notes")).status == 200
    assert "KeyError" in caplog.text
    assert "nobody should read" not in caplog.text


@pytest.mark.db
async def test_a_page_as_read_holds_its_head_and_words(
    app_factory: AppFactory, tmp_path: Path, database: Database
) -> None:
    async with Client(_app(app_factory, tmp_path), drain=False), database.sessions() as db:
        await settings.save(db, "kernel.site", {"card_image": "/card.png"}, version=0)
        notes = await server_copy.read(db, "/notes")
        own = await server_copy.read(db, "/notes/own")
        away = await server_copy.read(db, "notes")
    assert notes.page is not None
    assert (notes.owner, notes.page.title) == ("notes", "Notes")
    assert notes.words == "<h1>Notes</h1><p>A &amp; b</p>"
    site = server_copy.named().url
    assert (notes.image, notes.image_from) == (f"{site}/card.png", "site")
    assert (own.image, own.image_from) == (f"{site}/own.png", "page")
    assert away == Read("none", 404)


@pytest.mark.db
async def test_listed_is_the_sitemaps_pages_each_once(
    app_factory: AppFactory, tmp_path: Path, database: Database
) -> None:
    async with Client(_app(app_factory, tmp_path), drain=False) as client:
        async with database.sessions() as db:
            found = await server_copy.listed(db)
        sitemap = (await client.get("/sitemap.xml")).text
    assert [(each.path, each.owner, each.owner_name) for each in found] == [
        ("/", "kernel", "kernel"),
        ("/notes", "notes", "Notes"),
        ("/notes/own", "notes", "Notes"),
    ]
    site = server_copy.named().url
    assert set(re.findall("<loc>(.*?)</loc>", sitemap)) == {site + each.path for each in found}


# --- the picture a module makes ---------------------------------------------------------------


@pytest.mark.db
async def test_a_made_picture_is_the_pages_until_it_has_its_own(
    app_factory: AppFactory, tmp_path: Path, database: Database
) -> None:
    app = _app(app_factory, tmp_path, drawn={"/notes": MADE, "/notes/own": MADE, "/": MADE})
    async with Client(app, drain=False) as client:
        notes, own, home = [(await client.get(at)).text for at in ("/notes", "/notes/own", "/")]
        async with database.sessions() as db:
            read = await server_copy.read(db, "/notes")
    for page in (notes, home):
        assert f'<meta property="og:image" content="{MADE.url}" data-made />' in page
        assert '<meta property="og:image:width" content="1200" />' in page
        assert '<meta property="og:image:height" content="630" />' in page
        assert '<meta name="twitter:card" content="summary_large_image" />' in page
    assert (read.image, read.image_from) == (MADE.url, "made")
    assert MADE.url not in own
    assert "og:image:width" not in own


@pytest.mark.db
@pytest.mark.parametrize("answer", [None, "https://files.test/a.png", RuntimeError("secret")])
async def test_no_made_picture_leaves_the_sites_card(
    app_factory: AppFactory, tmp_path: Path, database: Database, answer: Any
) -> None:
    app = _app(app_factory, tmp_path, drawn={"/notes": answer})
    async with Client(app, drain=False) as client:
        async with database.sessions() as db:
            await settings.save(db, "kernel.site", {"card_image": "/card.png"}, version=0)
        page = await client.get("/notes")
    assert page.status_code == 200
    assert f'content="{server_copy.named().url}/card.png" />' in page.text
    assert "data-made" not in page.text


@pytest.mark.db
async def test_a_module_switched_off_makes_no_picture(
    app_factory: AppFactory, tmp_path: Path
) -> None:
    app = _app(app_factory, tmp_path, drawn={"/notes": MADE}, modules="notes")
    async with Client(app, drain=False) as client:
        assert "data-made" not in (await client.get("/notes")).text


def test_the_start_refuses_pictures_that_arent_any(app_factory: AppFactory) -> None:
    wrong: Any = object()
    with pytest.raises(RuntimeError, match=r"draws's PICTURES must be a server_copy\.Pictures"):
        app_factory([public_module("draws", pictures=wrong)])


@pytest.mark.parametrize(
    ("url", "width", "why"),
    [
        ("javascript:alert(1)", 1200, "a path on this site"),
        ("//host/a.png", 1200, "a path on this site"),
        ("/a.png", 0, "whole numbers of pixels"),
    ],
)
def test_a_picture_is_an_address_and_a_size(url: str, width: int, why: str) -> None:
    with pytest.raises(ValueError, match=why):
        Picture(url, width, 630)


async def test_a_preview_shows_the_picture_made_for_the_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    note = uuid.uuid4()

    async def switched_on(db: object) -> frozenset[str]:
        return frozenset({"notes", "draws"})

    async def drew(db: object, page: Page, path: str, on: object) -> Picture | None:
        return MADE if page.image is None and path == "/notes" else None

    class _Source(search.Source):
        content_type = "notes.note"

        async def document(self, db: AsyncSession, content_id: uuid.UUID) -> search.Document | None:
            return search.Document("notes.note", content_id, "Notes", "", "/notes")

        async def documents(self, db: AsyncSession):  # type: ignore[no-untyped-def]  # pragma: no cover
            for _ in ():
                yield _

    module = public_module("notes", public=["/notes"], pages=FakePages(NOTES))
    server_copy.serve(server_copy.build([module]), switched_on)
    monkeypatch.setattr(server_copy, "made_picture", drew)
    monkeypatch.setattr(search, "_sources", {"notes.note": _Source()})
    nothing: Any = object()  # nothing here reads the database
    found = await server_copy.preview(nothing, "notes.note", note)
    assert found is not None
    assert found.image == MADE.url


# --- where a page is written ----------------------------------------------------------------------


class _Kept(revisions.Source):
    type = "notes.note"
    label = "Note"
    edit = delete = "notes.note.write"
    link = "/admin/notes/{id}"
    labels: ClassVar[Mapping[str, str]] = {"title": "Title"}

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> None:
        return None

    async def put_back(self, *args: Any, **kwargs: Any) -> revisions.Restored:
        raise NotImplementedError

    async def make_again(self, *args: Any, **kwargs: Any) -> revisions.Restored:
        raise NotImplementedError

    async def let_go(self, *args: Any, **kwargs: Any) -> None:
        raise NotImplementedError


@pytest.mark.db
async def test_editors_are_where_search_finds_a_thing_with_an_editor(
    app_factory: AppFactory, tmp_path: Path, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    note, other = uuid.uuid4(), uuid.uuid4()
    async with Client(_app(app_factory, tmp_path), drain=False), database.sessions() as db:
        monkeypatch.setattr(revisions, "_sources", {"notes.note": _Kept()})
        for kind, ident, path in (
            ("notes.note", note, "/notes/own"),
            ("notes.song", other, "/notes/song"),
        ):
            row = {"kind": kind, "id": ident, "path": path}
            await db.execute(
                text(
                    "INSERT INTO kernel_search_document "
                    "(content_type, content_id, title, body, path, language, updated_at) "
                    "VALUES (:kind, :id, 'A', '', :path, 'english', now())"
                ),
                row,
            )
        found = await server_copy.editors(db, ["/notes/own", "/notes/song", "/notes"])
    assert found == {"/notes/own": f"/admin/notes/{note}"}


# --- a process that serves no pages ----------------------------------------------------------------


async def test_a_worker_not_told_the_sites_pages_says_so() -> None:
    create_worker(modules=[], config=make_config())
    nothing: Any = object()
    for asked in (server_copy.listed(nothing), server_copy.read(nothing, "/")):
        with pytest.raises(server_copy.NotServed, match=r"app/worker\.py"):
            await asked


@pytest.mark.db
async def test_a_worker_told_the_sites_pages_reads_them(
    app_factory: AppFactory, tmp_path: Path, database: Database
) -> None:
    home = server_copy.SitePages(
        public=("/",),
        pages=FakePages({"/": Page("Home", "Ours.", server_copy.h1("Home"))}, [Entry("/")]),
    )
    module: InstalledModule = public_module("notes", public=["/notes"], pages=FakePages(NOTES))
    create_worker(
        modules=[module],
        config=make_config(web_dist=str(tmp_path)),
        database=database,
        site=home,
    )
    (tmp_path / "a.txt").write_text("a file", "utf-8")
    async with database.sessions() as db:
        assert [(each.path, each.owner) for each in await server_copy.listed(db)] == [("/", "site")]
        assert (await server_copy.read(db, "/")).owner == "site"
        assert (await server_copy.read(db, "/a.txt")).kind == "file"


def test_hidden_is_the_hosts_word(app_factory: AppFactory) -> None:
    app_factory([])
    assert server_copy.hidden() is False
    app_factory([], robots_noindex=True)
    assert server_copy.hidden() is True


@pytest.mark.db
async def test_a_page_read_while_the_switches_cant_be_is_failed(
    app_factory: AppFactory, tmp_path: Path, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unread(db: object) -> frozenset[str]:
        raise OperationalError("SELECT", {}, Exception("down"))

    async with Client(_app(app_factory, tmp_path), drain=False), database.sessions() as db:
        monkeypatch.setattr(server_copy._served, "on", unread)
        assert await server_copy.read(db, "/notes") == Read("failed", 503)
