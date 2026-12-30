"""Reading a site's pages after an update (`tools/site_pages.py`; decision 0131), on a small
site served here, wall and all."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import pytest

from tools.site_pages import HEALTH, HOME, MOST, Pages, WallError, assets, broke, said

HTML = "text/html; charset=utf-8"
INDEX = (
    '<!doctype html><html><head><link rel="stylesheet" crossorigin href="/assets/index-1.css">'
    '<link rel="icon" href="/favicon.svg">'
    '<script type="module" crossorigin src="/assets/index-1.js"></script>'
    '<script src="https://elsewhere.example/tag.js"></script></head><body></body></html>'
)


class Site:
    """What each path answers: a status, a content type and a body."""

    def __init__(self) -> None:
        self.url = ""
        self.password = ""
        self.tries: list[str] = []
        self.asked: list[str] = []
        self.pages: dict[str, tuple[int, str, str]] = {
            HEALTH: (200, "application/json", json.dumps({"status": "ok"})),
            HOME: (200, HTML, INDEX),
            "/assets/index-1.css": (200, "text/css", "body{}"),
            "/assets/index-1.js": (200, "text/javascript", "1"),
            "/about": (200, HTML, INDEX),
        }

    def map(self, *paths: str) -> None:
        listed = "".join(f"<url><loc>{self.url}{path}</loc></url>" for path in paths)
        self.pages["/sitemap.xml"] = (200, "application/xml", f"<urlset>{listed}</urlset>")


@pytest.fixture
def site() -> Iterator[Site]:
    here = Site()

    class Handler(BaseHTTPRequestHandler):
        def _answer(self, status: int, kind: str, body: str, **headers: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            for name, value in headers.items():
                self.send_header(name.replace("_", "-"), value)
            self.end_headers()
            self.wfile.write(body.encode())

        def do_GET(self) -> None:
            here.asked.append(self.path)
            if here.password and "wall=open" not in self.headers.get("Cookie", ""):
                self._answer(401, HTML, "<html>Password?</html>")
                return
            # As a site's server does: an address it doesn't know gets the app's page, a 404.
            self._answer(*here.pages.get(self.path, (404, HTML, INDEX)))

        def do_POST(self) -> None:
            form = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
            here.tries.append(form["password"][0])
            if form["password"][0] == here.password:
                self._answer(303, HTML, "", Location=form["next"][0], Set_Cookie="wall=open")
            else:
                self._answer(401, HTML, "<html>No.</html>")

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    here.url = f"http://127.0.0.1:{server.server_port}"
    here.map(HOME, "/about")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield here
    server.shutdown()
    server.server_close()


def test_a_well_site_has_nothing_wrong(site: Site) -> None:
    looked = Pages(site.url).look()
    assert set(looked) == {HEALTH, HOME, "/assets/index-1.js", "/assets/index-1.css", "/about"}
    assert not any(looked.values())


@pytest.mark.parametrize(
    ("path", "answer", "says"),
    [
        (HEALTH, (503, "application/json", "{}"), "answered 503"),
        (HEALTH, (200, "application/json", '{"status": "unavailable"}'), "says it isn't well"),
        (HEALTH, (200, HTML, INDEX), "didn't answer as a health check does"),
        (HOME, (500, HTML, ""), "answered 500"),
        (HOME, (200, HTML, "<html><body>half a pa"), "came back cut short"),
        ("/about", (404, HTML, INDEX), "answered 404"),
        ("/assets/index-1.js", (200, HTML, INDEX), "isn't there"),
        ("/assets/index-1.css", (404, "text/plain", ""), "answered 404"),
    ],
)
def test_each_fault_is_said_by_its_address(
    site: Site, path: str, answer: tuple[int, str, str], says: str
) -> None:
    site.pages[path] = answer
    assert {each: why for each, why in Pages(site.url).look().items() if why}[path] == says


def test_a_site_that_doesnt_answer_is_said(site: Site) -> None:
    looked = Pages("http://127.0.0.1:9").look()
    assert looked[HOME].startswith("didn't answer (")


def test_the_same_pages_are_read_each_time(site: Site) -> None:
    """A page gone from the sitemap after an update is a page that stopped answering."""
    pages = Pages(site.url)
    before = pages.look()
    site.map(HOME)
    del site.pages["/about"]
    assert broke(before, pages.look()) == {"/about": "answered 404"}


def test_a_long_sitemap_is_read_in_part_and_other_sites_never(site: Site) -> None:
    site.map(*(f"/post/{number}" for number in range(MOST * 2)))
    listed = site.pages["/sitemap.xml"][2]
    elsewhere = "<url><loc>https://elsewhere.example/page</loc></url>"
    site.pages["/sitemap.xml"] = (200, "application/xml", elsewhere + listed)
    looked = Pages(site.url).look()
    assert len([path for path in looked if path.startswith("/post/")]) == MOST
    assert "/page" not in looked


def test_a_site_with_no_sitemap_is_read_by_its_home_page(site: Site) -> None:
    site.pages["/sitemap.xml"] = (404, HTML, INDEX)
    assert "/about" not in Pages(site.url).look()


def test_a_wall_is_opened_once(site: Site) -> None:
    site.password = "a password"
    pages = Pages(site.url, wall="/_wall", password="a password")
    pages.enter()
    assert not any(pages.look().values())
    assert not any(pages.look().values())
    assert site.tries == ["a password"]


def test_a_wall_that_stays_shut_stops_the_run(site: Site) -> None:
    site.password = "a password"
    pages = Pages(site.url, wall="/_wall", password="another")
    with pytest.raises(WallError, match="answered 401"):
        pages.enter()
    assert site.tries == ["another"]


def test_a_wall_nobody_said_was_there_reads_as_a_site_that_isnt_well(site: Site) -> None:
    site.password = "a password"
    pages = Pages(site.url)
    pages.enter()
    assert site.tries == []
    assert pages.look()[HOME] == "answered 401"


def test_only_what_changed_is_blamed() -> None:
    before = {HOME: "", "/old": "answered 404"}
    now = {HOME: "answered 500", "/old": "answered 404", "/assets/new.js": "isn't there"}
    assert broke(before, now) == {HOME: "answered 500", "/assets/new.js": "isn't there"}


def test_a_fault_reads_as_a_sentence() -> None:
    assert list(said({HEALTH: "answered 503", HOME: "answered 500", "/a": "isn't there"})) == [
        "The health check answered 503.",
        "The home page answered 500.",
        "/a isn't there.",
    ]


def test_a_pages_scripts_and_stylesheets() -> None:
    assert assets(INDEX) == [
        "/assets/index-1.js",
        "https://elsewhere.example/tag.js",
        "/assets/index-1.css",
    ]
