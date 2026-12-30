"""Whether a site's pages answer, read the way a visitor's browser asks for them
(`dev plans/contracts/site-updates.md`, part 4; decision 0131).

`Pages.look()` reads the health check, the home page, the scripts and stylesheets the home
page loads, and the pages the site's own sitemap names, up to `MOST`. It says what's wrong
with each, or nothing. `broke` names the pages that answered before a change and don't now,
so a page that was already wrong isn't blamed on it.

It reads, and never runs, a page: a fault that only shows once a browser runs the script is
the end-to-end tests' to find, before anything goes live.

A site behind a password wall gives its form's path and the password, sent once.
"""

from __future__ import annotations

import html
import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable, Mapping
from http.cookiejar import CookieJar
from typing import Any

HEALTH = "/api/kernel/health"
HOME = "/"
SITEMAP = "/sitemap.xml"
#: How many of the sitemap's pages are read each time.
MOST = 20
SECONDS = 20
_LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")
_SCRIPT = re.compile(r"""<script\b[^>]*\bsrc=["']([^"']+)["']""", re.IGNORECASE)
_LINK = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_HREF = re.compile(r"""\bhref=["']([^"']+)["']""", re.IGNORECASE)


class WallError(Exception):
    """The site's password wall didn't open."""


class Pages:
    """One site's pages, read over HTTPS with one visitor's cookies."""

    def __init__(self, url: str, *, wall: str = "", password: str = "") -> None:
        self.url = url.rstrip("/")
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(CookieJar()),
        )
        self._opener.addheaders = [("User-Agent", "mechframe-update")]
        self._listed: list[str] | None = None
        self._wall, self._password = wall, password

    def _get(self, path: str, data: bytes | None = None) -> tuple[int, str, str]:
        """The status, the content type and the text at `path`; a status of 0 when nothing
        answered, with why as the text."""
        try:
            with self._opener.open(self.url + path, data, timeout=SECONDS) as answer:
                body: bytes = answer.read()
                return (
                    answer.status,
                    answer.headers.get_content_type(),
                    body.decode("utf-8", "replace"),
                )
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.headers.get_content_type(), ""
        except (OSError, http.client.HTTPException) as error:
            return 0, "", type(error).__name__

    def enter(self) -> None:
        """Opens the password wall, for a site that has one. Once: a wall counts wrong tries."""
        if not self._wall:
            return
        form = urllib.parse.urlencode({"password": self._password, "next": HOME}).encode()
        status, _, _ = self._get(self._wall, form)
        if status != 200:
            raise WallError(
                f"The site's password wall answered {status}, so its pages can't be read."
            )

    def _health(self) -> str:
        status, _, text = self._get(HEALTH)
        if status != 200:
            return _wrong(status, text)
        try:
            answer: Any = json.loads(text)
        except ValueError:
            return "didn't answer as a health check does"
        fine = isinstance(answer, dict) and answer.get("status") == "ok"
        return "" if fine else "says it isn't well"

    def _page(self, path: str) -> tuple[str, str]:
        status, kind, text = self._get(path)
        if status != 200:
            return _wrong(status, text), ""
        if kind == "text/html" and "</html>" not in text.lower():
            return "came back cut short", ""
        return "", text

    def _asset(self, path: str) -> str:
        status, kind, text = self._get(path)
        if status != 200:
            return _wrong(status, text)
        # A site answers an address it doesn't know with its page, so a script that's gone is HTML.
        return "isn't there" if kind == "text/html" else ""

    def _pages(self) -> list[str]:
        """The sitemap's pages on this site, read the first time and kept, so each look is
        of the same ones."""
        if self._listed is None:
            status, _, text = self._get(SITEMAP)
            found = [_path(self.url, html.unescape(each)) for each in _LOC.findall(text)]
            named = [each for each in found if each not in (None, HOME)] if status == 200 else []
            self._listed = [each for each in dict.fromkeys(named) if each is not None][:MOST]
        return self._listed

    def look(self) -> dict[str, str]:
        """What's wrong with each address read, empty when nothing is."""
        found = {HEALTH: self._health()}
        found[HOME], home = self._page(HOME)
        for each in assets(home):
            path = _path(self.url, each)
            if path is not None:
                found[path] = self._asset(path)
        for path in self._pages():
            found[path] = self._page(path)[0]
        return found


def _wrong(status: int, why: str) -> str:
    return f"answered {status}" if status else f"didn't answer ({why})"


def _path(url: str, address: str) -> str | None:
    """`address` as a path on the site at `url`, or None when it's another site's."""
    site, named = urllib.parse.urlsplit(url), urllib.parse.urlsplit(address)
    if named.netloc and named.netloc != site.netloc:
        return None
    if named.scheme not in ("", "http", "https"):
        return None
    path = named.path or "/"
    if not path.startswith("/"):
        path = "/" + path
    return f"{path}?{named.query}" if named.query else path


def assets(page: str) -> list[str]:
    """The scripts and stylesheets a page loads, in its order."""
    sheets = []
    for tag in _LINK.findall(page):
        address = _HREF.search(tag)
        if address and re.search(r"""\brel=["']?stylesheet\b""", tag, re.IGNORECASE):
            sheets.append(address.group(1))
    return [html.unescape(each) for each in dict.fromkeys([*_SCRIPT.findall(page), *sheets])]


def broke(before: Mapping[str, str], now: Mapping[str, str]) -> dict[str, str]:
    """What's wrong now and wasn't before. An address new since then counts as one that was
    fine: the home page asks for it."""
    return {path: why for path, why in now.items() if why and not before.get(path)}


def said(wrong: Mapping[str, str]) -> Iterable[str]:
    """Each fault, as a line a person reads."""
    names = {HEALTH: "The health check", HOME: "The home page"}
    return (f"{names.get(path, path)} {why}." for path, why in wrong.items())
