"""Where an address the site doesn't have went (hook 17, decision 0154): a module's
`server_copy.py`'s `MOVED`, asked last, by the shell and by a module that reads the
site, and what a finder may write down of a visit. Then the names a site used to
have (OLD_SITE_HOSTS)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy
from kernel.config import old_host_problems
from kernel.db import Database
from kernel.security import WwwRedirect
from kernel.server_copy import Moved, Page

from .conftest import AppFactory, Client, FakePages, make_config, public_module

BROWSER = {"Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate"}
GOOGLE = {"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"}


@pytest.fixture(autouse=True)
def _as_it_was() -> Iterator[None]:
    served, finders = server_copy._served, dict(server_copy._finders)
    server_copy._served = server_copy._Served()
    yield
    server_copy._served = served
    server_copy.install_finders(finders)


class _Finds(server_copy.Finder):
    """Answers by path, an error raised, and what it was asked. A visit is written
    down in the audit log, under this test's own word."""

    def __init__(self, answers: Mapping[str, Any]) -> None:
        self.answers = answers
        self.asked: list[tuple[str, str | None]] = []
        self.word = f"test.visit.{uuid.uuid4().hex[:8]}"

    async def find(self, db: AsyncSession, path: str, by: server_copy.By | None) -> Moved | None:
        self.asked.append((path, by))
        if by is not None:
            await db.execute(
                text("INSERT INTO kernel_audit_event (action, result) VALUES (:word, 'ok')"),
                {"word": self.word},
            )
        answer = self.answers.get(path)
        if isinstance(answer, Exception):
            raise answer
        return cast("Moved | None", answer)


def _app(app_factory: AppFactory, tmp_path: Path, finds: _Finds, **more: Any) -> FastAPI:
    (tmp_path / "index.html").write_text(
        "<!doctype html><html><head><!-- page-head --><!-- /page-head --></head>"
        "<body><!-- page-body --><!-- /page-body --></body></html>",
        "utf-8",
    )
    (tmp_path / "old.pdf").write_text("a file", "utf-8")
    notes = Page("Notes", "", server_copy.h1("Notes"))
    modules = [
        public_module(
            "notes",
            public=["/notes", "/notes/:slug"],
            pages=FakePages({"/notes": notes, "/notes/moved": Moved("/notes")}),
        ),
        public_module("finds", moved=finds),
    ]
    return app_factory(modules, **{"web_dist": str(tmp_path), "modules": "*", **more})


@pytest.mark.db
async def test_it_is_asked_only_when_nothing_answers(
    app_factory: AppFactory, tmp_path: Path, database: Database
) -> None:
    everywhere = {
        path: Moved("/elsewhere")
        for path in ("/", "/notes", "/notes/moved", "/old.pdf", "/sign-in", "/admin/x", "/gone")
    }
    finds = _Finds({**everywhere, "/notes/gone": Moved("/notes")})
    async with Client(_app(app_factory, tmp_path, finds), drain=False) as client:
        for path in ("/", "/notes", "/old.pdf", "/sign-in", "/admin/x"):
            assert (await client.get(path, headers=BROWSER)).status_code == 200, path
        own = await client.get("/notes/moved", headers=BROWSER)
        assert (own.status_code, own.headers["location"]) == (301, "/notes")
        assert "cache-control" not in own.headers
        assert (await client.get("/api/nothing")).status_code == 404
        assert finds.asked == []
        # An address no module takes, one a module takes and has nothing at, and one that's nowhere.
        for path, to in (("/gone", "/elsewhere"), ("/notes/gone", "/notes")):
            found = await client.get(f"{path}?from=mail", headers=BROWSER)
            assert (found.status_code, found.headers["location"]) == (301, f"{to}?from=mail")
            assert found.headers["cache-control"] == "max-age=3600"
        assert (await client.get("/nowhere", headers=BROWSER)).status_code == 404
        async with database.sessions() as db:
            read = await server_copy.read(db, "/notes/gone")
            assert (read.kind, read.status, read.to) == ("moved", 301, "/notes")
            assert (read.owner, read.found, read.away) == ("finds", True, False)
            own_move = await server_copy.read(db, "/notes/moved")
            assert (own_move.owner, own_move.found) == ("notes", False)
            assert (await server_copy.read(db, "/notes/other")).owner == "notes"
            there = await server_copy.read(db, "/notes", whole=False)
            assert (there.kind, there.status, there.page) == ("page", 200, None)
    assert [path for path, _ in finds.asked] == [
        "/gone",
        "/notes/gone",
        "/nowhere",
        "/notes/gone",
        "/notes/other",
    ]


@pytest.mark.db
@pytest.mark.parametrize(
    ("method", "headers", "by"),
    [
        ("GET", BROWSER, "person"),
        ("GET", GOOGLE, "search"),
        ("GET", {"User-Agent": "Mozilla/5.0 (compatible; bingbot/2.0)", **BROWSER}, "search"),
        ("GET", {}, None),  # a script, or a scanner looking for a way in
        ("GET", {"Sec-Fetch-Dest": "image"}, None),
        ("GET", {**BROWSER, "Sec-Purpose": "prefetch;prerender"}, None),  # nobody opened it yet
        ("HEAD", {"Sec-Fetch-Dest": "empty"}, None),  # the app, asking whether one moved
    ],
)
async def test_a_visit_is_kept_and_anything_else_writes_nothing(
    app_factory: AppFactory,
    tmp_path: Path,
    database: Database,
    method: str,
    headers: dict[str, str],
    by: str | None,
) -> None:
    finds = _Finds({"/gone": Moved("/notes")})
    async with Client(_app(app_factory, tmp_path, finds), drain=False) as client:
        for path, status in (("/gone", 301), ("/nowhere", 404)):
            assert (await client.request(method, path, headers=headers)).status_code == status
        async with database.sessions() as db:
            await server_copy.read(db, "/gone")
    assert finds.asked == [("/gone", by), ("/nowhere", by), ("/gone", None)]
    async with database.sessions() as db:
        kept = await db.scalar(
            text("SELECT count(*) FROM kernel_audit_event WHERE action = :word"),
            {"word": finds.word},
        )
    assert kept == (0 if by is None else 2)


@pytest.mark.db
async def test_one_that_fails_or_is_off_leaves_a_404_and_the_database_down_a_503(
    app_factory: AppFactory, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    down = OperationalError("SELECT 1", {}, Exception("gone away"))
    finds = _Finds({"/breaks": KeyError("a name nobody reads"), "/odd": "/notes", "/unread": down})
    async with Client(_app(app_factory, tmp_path, finds), drain=False) as client:
        assert (await client.get("/breaks", headers=BROWSER)).status_code == 404
        assert "KeyError" in caplog.text
        assert "a name nobody reads" not in caplog.text
        assert (await client.get("/odd", headers=BROWSER)).status_code == 404
        unread = await client.get("/unread", headers=BROWSER)
        assert (unread.status_code, unread.headers["retry-after"]) == (503, "60")
    off = _Finds({"/gone": Moved("/notes")})
    async with Client(_app(app_factory, tmp_path, off, modules="notes"), drain=False) as client:
        assert (await client.get("/gone", headers=BROWSER)).status_code == 404
    assert off.asked == []


@pytest.mark.db
async def test_a_move_away_takes_no_query_with_it(
    app_factory: AppFactory, tmp_path: Path, database: Database
) -> None:
    finds = _Finds({"/tickets": Moved("https://tickets.test/show", away=True, permanent=False)})
    async with Client(_app(app_factory, tmp_path, finds), drain=False) as client:
        found = await client.get("/tickets?code=secret", headers=BROWSER)
        assert (found.status_code, found.headers["location"]) == (302, "https://tickets.test/show")
        async with database.sessions() as db:
            read = await server_copy.read(db, "/tickets")
    assert (read.kind, read.away, read.to) == ("moved", True, "https://tickets.test/show")


@pytest.mark.parametrize(
    "to",
    [
        "http://plain.test/",
        "/notes",
        "//other.test",
        "javascript:alert(1)",
        "https://a b",
        "https://a.test:65536/",
    ],
)
def test_a_move_away_is_an_https_address(to: str) -> None:
    with pytest.raises(ValueError, match="https address"):
        Moved(to, away=True)
    with pytest.raises(ValueError, match="path on this site"):
        Moved("https://other.test/")
    assert Moved("https://other.test:8443/a", away=True).away


def test_moved_is_a_finder() -> None:
    wrong = public_module("finds", moved=cast(Any, lambda path: path))
    with pytest.raises(ValueError, match=r"finds's MOVED must be a server_copy\.Finder"):
        server_copy.build_finders([wrong])


# --- a name the site used to have -----------------------------------------------------------------


def _hosts(*old: str) -> httpx.AsyncClient:
    app = FastAPI()

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    async def any_path(path: str) -> str:
        return path

    app.add_middleware(WwwRedirect, site_url="https://new.test/", old_hosts=old)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app))


async def test_an_old_name_goes_to_the_same_address_at_the_new_one() -> None:
    async with _hosts("old.test") as client:
        for host in ("old.test", "www.old.test", "OLD.test:443", "www.new.test"):
            found = await client.get("https://any.test/blog/a%20b?x=1", headers={"Host": host})
            assert (found.status_code, found.headers["location"]) == (
                301,
                "https://new.test/blog/a%20b?x=1",
            ), host
        for host in ("new.test", "older.test", "old.test.evil.test", "a.old.test"):
            assert (await client.get("https://any.test/x", headers={"Host": host})).is_success, host


async def test_a_webhook_still_answers_at_the_old_name() -> None:
    async with _hosts("old.test") as client:
        sent = await client.post(
            "https://any.test/api/payments/webhooks/stripe", headers={"Host": "old.test"}
        )
        assert sent.status_code == 200
        other = await client.post("https://any.test/api/auth/sign-in", headers={"Host": "old.test"})
        assert other.status_code == 301


def test_a_whole_address_on_this_site_is_its_path() -> None:
    before = replace(server_copy._site)
    try:
        server_copy.install(site_name="New", site_url="https://new.test/", old_hosts=["old.test"])
        for own in ("https://new.test", "http://www.new.test:80", "https://WWW.old.test"):
            assert server_copy.own_path(own) == "/"
            assert server_copy.own_path(f"{own}/a%20b?x=1#top") == "/a%20b?x=1#top"
        others = ("https://new.test:8080/", "https://a.new.test/", "https://new.test:port/")
        for other in (*others, "ftp://new.test/", "/blog", "", "https://[oops"):
            assert server_copy.own_path(other) is None, other
    finally:
        server_copy._site = before


def test_old_names_are_names_and_not_the_sites_own() -> None:
    config = make_config(
        site_url="https://www.new.test", old_site_hosts=" Old.test, www.older.test ,, new.test"
    )
    assert config.old_site_hosts_list == ["old.test", "older.test", "new.test"]
    assert old_host_problems(config) == ["OLD_SITE_HOSTS names SITE_URL's own host."]
    dotted = make_config(site_url="https://new.test./", old_site_hosts="new.test")
    assert old_host_problems(dotted) == ["OLD_SITE_HOSTS names SITE_URL's own host."]
    for wrong in ("https://old.test", "old.test/blog", "old", "*.old.test", "old.test:8080"):
        found = old_host_problems(make_config(site_url="https://new.test", old_site_hosts=wrong))
        assert found == ["OLD_SITE_HOSTS takes names alone, such as old.example.com."], wrong
    assert old_host_problems(make_config()) == []
