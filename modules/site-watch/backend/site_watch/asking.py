"""Opens a site's pages as a visitor's browser would, short of running their scripts
(contract §2 and §5). Raises nothing for what a site does: each look is a `Finding`.

**Manners:** it says what it is, keeps no cookie, and has `AT_ONCE` requests to a site
at a time (`Visit`). It reads `MOST` of a page, and of a script or a style only whether it's there.

**What can't be told from here** is `sure=False`: a site that turns checkers away, one
that goes to another site, a certificate only some programs stop at. `verdict` calls
that a break only on something that worked before.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from collections import Counter
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
from typing import Any, Final, Literal

import httpx

from kernel import outside

log = logging.getLogger("site_watch")

USER_AGENT: Final = "MechFrame site watch"
#: The longest a page may take, its moves included, before a visitor has given up.
LONGEST: Final = 20.0
#: The longest the site may take to try one of its forms: its own limit, and the way there.
LONGEST_FORM: Final = 30.0
AT_ONCE: Final = 4
MAX_MOVES: Final = 10
#: How much of a page is read.
MOST: Final = 2 * 1024 * 1024
#: The scripts and styles looked at on one page, and the forms on one site.
MAX_FILES: Final = 20
MAX_FORMS: Final = 20
#: A stranger's words are cut to this before they're kept or said.
MAX_WORDS: Final = 80
_MOVES: Final = {301, 302, 303, 307, 308}
#: Two that answer when anything does, asked when a site doesn't.
WITNESSES: Final = ("https://example.com/", "https://www.iana.org/")

Why = Literal[
    "down",
    "no_site",
    "certificate",
    "slow",
    "breaks",
    "gone",
    "loops",
    "blank",
    "turned_away",
    "elsewhere",
    "unclear",
    "private",
    "files",
    "failed",
    "runs_out",
    "runs_out_soon",
]
#: What could as well be this host's own network.
NOBODY: Final = frozenset({"down", "no_site", "slow"})


@dataclass(frozen=True)
class Finding:
    """What a look at one thing found. `why` is None for a good one."""

    why: Why | None = None
    #: False when a visitor's browser might well open it.
    sure: bool = True
    status: int | None = None
    #: The file's address, or the other site.
    detail: str | None = None
    took_ms: int | None = None
    #: There's nothing to look at: the shop is closed, the registry doesn't say.
    nothing: bool = False
    #: When a certificate or a domain runs out.
    until: datetime | None = None
    #: The files nothing could be told of, as `detail` keeps one: whether they load isn't known.
    untold: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Opened:
    """A page looked at: how it went, and what it says of the rest of the site."""

    finding: Finding
    title: str = ""
    #: Where it ended up, which its files and the site's forms are asked at.
    url: httpx.URL | None = None
    page: _Page | None = None
    certificate: outside.Certificate | None = None


@dataclass(frozen=True)
class Visit:
    """One look's way to a site. Whoever asks takes a slot first and only then starts to
    count the time, so waiting here is never the site being slow."""

    http: httpx.AsyncClient
    slots: asyncio.Semaphore
    #: The scripts and styles asked for so far: one that's on every page is asked for once.
    files: dict[str, asyncio.Task[bool | None]] = field(default_factory=dict)

    @asynccontextmanager
    async def turn(self, longest: float = LONGEST) -> AsyncIterator[None]:
        async with self.slots, asyncio.timeout(longest):
            yield


@asynccontextmanager
async def visit() -> AsyncIterator[Visit]:
    """Room for more connections than slots, so none is ever waited for."""
    async with outside.client(timeout=LONGEST, user_agent=USER_AGENT, at_once=2 * AT_ONCE) as http:
        yield Visit(http, asyncio.Semaphore(AT_ONCE))


def plain(words: str, most: int = MAX_WORDS) -> str:
    """A stranger's words on one line, with nothing in them that isn't printed."""
    line = " ".join("".join(c if c.isprintable() else " " for c in words).split())
    return line if len(line) <= most else line[: most - 1].rstrip() + "…"


def same_site(one: httpx.URL, other: httpx.URL) -> bool:
    """Whether two addresses are one site: `www.` and https make no difference."""
    a, b = (each.raw_host.lower().removeprefix(b"www.").rstrip(b".") for each in (one, other))
    return a == b


def host_of(url: httpx.URL) -> str:
    """A host as a person reads it. `url.host` raises for a name with an emoji in it."""
    try:
        return url.host
    except (UnicodeError, ValueError):
        return url.raw_host.decode("ascii", "replace")


@asynccontextmanager
async def asked(
    http: httpx.AsyncClient, method: str, url: httpx.URL, **extra: Any
) -> AsyncIterator[httpx.Response]:
    """httpx reads `url.host` to write the Host header, which raises for a name with an
    emoji in it, so it's given the one it would write."""
    headers = {"host": url.netloc.decode("ascii"), **extra.pop("headers", {})}
    async with http.stream(method, url, headers=headers, **extra) as answer:
        yield answer


def _trouble(error: BaseException) -> Finding:
    """What kept a site from answering."""
    if isinstance(error, outside.Refused):
        # An odd port is one the guard doesn't ask, and a browser would.
        return Finding("private" if error.why == "private" else "unclear", sure=False)
    if isinstance(error, outside.NoSuchHost):
        return Finding("no_site")
    fault = outside.certificate_fault(error)
    if fault is not None:
        return Finding("certificate") if fault == "bad" else Finding("unclear", sure=False)
    if isinstance(error, TimeoutError | httpx.TimeoutException):
        return Finding("slow")
    return Finding("down")


async def read(answer: httpx.Response, most: int = MOST) -> bytes:
    found = bytearray()
    async for part in answer.aiter_bytes():
        found += part
        if len(found) >= most:
            break
    return bytes(found[:most])


def _html(answer: httpx.Response) -> bool:
    kind = answer.headers.get("content-type", "").partition(";")[0].strip().lower()
    return kind in ("text/html", "application/xhtml+xml")


def _decoded(answer: httpx.Response, body: bytes) -> str:
    try:
        return body.decode(answer.charset_encoding or "utf-8", "replace")
    except LookupError:  # a charset nobody has heard of
        return body.decode("utf-8", "replace")


def _by_status(status: int) -> Finding | None:
    if status in (404, 410):
        return Finding("gone", status=status)
    if status >= 500:
        return Finding("breaks", status=status)
    if status >= 400:
        return Finding("turned_away", sure=False, status=status)
    return None


async def page(visit: Visit, address: str) -> Opened:
    """One page opened, its moves followed."""
    began = time.monotonic()
    seen: list[outside.Certificate] = []
    try:
        async with visit.turn():
            began = time.monotonic()
            opened = await _follow(visit.http, httpx.URL(address), seen)
    except (TimeoutError, httpx.HTTPError) as error:
        opened = Opened(_trouble(error))
    except Exception as error:  # a stranger's answer mustn't stop the rest being looked at
        log.warning("A page couldn't be looked at (%s).", type(error).__name__)
        opened = Opened(Finding("unclear", sure=False))
    took = round((time.monotonic() - began) * 1000)
    found = opened.finding
    return Opened(
        Finding(found.why, found.sure, found.status, found.detail, took),
        opened.title,
        opened.url,
        opened.page,
        min(seen, key=lambda each: each.until, default=None),
    )


async def _follow(
    http: httpx.AsyncClient, url: httpx.URL, seen: list[outside.Certificate]
) -> Opened:
    first = url
    for _ in range(MAX_MOVES + 1):
        async with asked(http, "GET", url) as answer:
            shown = outside.certificate(answer)
            if shown is not None:
                seen.append(shown)
            status, where = answer.status_code, answer.headers.get("location")
            if status not in _MOVES or not where:
                bad = _by_status(status)
                if bad is not None:
                    return Opened(bad, url=url)
                body = await read(answer)
                if not _html(answer):
                    blank = Finding("blank", status=status) if not body else Finding(status=status)
                    return Opened(blank, url=url)
                # Two megabytes take a while to read: not where everything else waits.
                read_ = await asyncio.to_thread(_Page.of, _decoded(answer, body))
                good = Finding(status=status) if read_.shows else Finding("blank", status=status)
                return Opened(good, plain(read_.title), url, read_)
        url = url.join(where).copy_with(fragment=None)
        if not same_site(first, url):
            return Opened(Finding("elsewhere", sure=False, detail=plain(host_of(url))))
    return Opened(Finding("loops"))


#: A script a browser runs, by its `type`.
_RUN: Final = frozenset({"", "module", "text/javascript", "application/javascript"})


class _Page(HTMLParser):
    """What a page shows and asks for. Nothing in it is ever run or drawn."""

    #: What's in one of these a browser neither draws nor fetches as the page opens.
    _SILENT: Final = frozenset({"script", "style", "template", "noscript", "title"})
    _SEEN: Final = frozenset({"img", "svg", "video", "audio", "canvas", "iframe", "object"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.words = False
        self.scripts: list[str] = []
        self.styles: list[str] = []
        self.links: list[str] = []
        self.base: str | None = None
        self.draws = False
        #: The silent ones it's in, and how many of each: a stranger may open thousands,
        #: and none of them is looked for among the rest.
        self._in: list[str] = []
        self._open: Counter[str] = Counter()
        self._titled = False

    @classmethod
    def of(cls, html: str) -> _Page:
        found = cls()
        found.feed(html)
        found.close()
        return found

    @property
    def shows(self) -> bool:
        """Something to see: words, a picture, or a script that may draw them."""
        return self.words or self.draws

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        unseen = bool(self._in)
        if tag in self._SILENT:
            self._in.append(tag)
            self._open[tag] += 1
        if unseen:
            return
        given = {name: value or "" for name, value in attrs}
        if tag in self._SEEN or (tag == "script" and given.get("type", "").lower() in _RUN):
            self.draws = True
        if tag == "script" and given.get("src"):
            self.scripts.append(given["src"])
        elif tag == "link" and given.get("href"):
            rel = given.get("rel", "").lower().split()
            if "modulepreload" in rel:
                self.scripts.append(given["href"])
            elif "stylesheet" in rel and "alternate" not in rel:
                self.styles.append(given["href"])
        elif tag == "a" and given.get("href"):
            self.links.append(given["href"])
        elif tag == "base" and self.base is None:
            self.base = given.get("href")  # the first that has one counts, an empty one too

    def handle_endtag(self, tag: str) -> None:
        if not self._open[tag]:
            return
        ended = ""
        while ended != tag:
            ended = self._in.pop()
            self._open[ended] -= 1
        self._titled = self._titled or tag == "title"

    def handle_data(self, data: str) -> None:
        if self._in == ["title"]:
            if not self._titled and len(self.title) < 500:  # a picture may have one too
                self.title += data
        elif not self._in and data.strip():
            self.words = True


def files(opened: Opened) -> list[str]:
    """The page's own scripts and styles, whole addresses, each once. Another site's
    aren't this one's to answer for."""
    if opened.url is None or opened.page is None:
        return []
    given = [*opened.page.styles, *opened.page.scripts]
    return _own(opened.url, given, opened.page.base or "")[:MAX_FILES]


def links(opened: Opened) -> list[str]:
    """The other pages of the site that a page links to, as paths."""
    if opened.url is None or opened.page is None:
        return []
    found = _own(opened.url, opened.page.links, opened.page.base or "")
    return [_path(each) for each in found]


def _path(address: str) -> str:
    return httpx.URL(address).raw_path.decode("ascii").partition("?")[0]


def _own(at: httpx.URL, given: Sequence[str], base: str = "") -> list[str]:
    """Those of the addresses given at a page that are its own site's, each once, whole:
    from where the page is, or from where its `<base>` says."""
    start = _joined(at, base) or at
    found: dict[str, None] = {}
    for each in given:
        url = _joined(start, each)
        if url is not None and same_site(at, url):
            found[str(url)] = None
    return list(found)


def _joined(base: httpx.URL, given: str) -> httpx.URL | None:
    try:
        url = base.join(given.strip()).copy_with(fragment=None)
    except (httpx.InvalidURL, ValueError, UnicodeError):
        return None
    return url if url.scheme in ("http", "https") else None


def mark(addresses: Sequence[str]) -> str:
    """One short word for a page's files, another once any of them changes."""
    return hashlib.sha256("\n".join(sorted(addresses)).encode()).hexdigest()[:32]


def _file(address: str) -> str:
    """What's kept of a file that doesn't load: its whole address, as two of a page's can
    differ only after the `?`. One too long to keep ends in a mark of its own."""
    return address if len(address) <= 200 else f"{address[:160]}…{mark([address])}"


async def _there(visit: Visit, url: httpx.URL) -> bool | None:
    """Whether a file is there, its moves followed. None for what can't be told from
    here: the site turns checkers away, another site keeps it, or it's at an address the
    kernel's guard doesn't ask."""
    first = url
    try:
        async with visit.turn():
            for _ in range(MAX_MOVES + 1):
                async with asked(visit.http, "GET", url) as answer:
                    status, where = answer.status_code, answer.headers.get("location")
                    if status in (401, 403, 429):
                        return None
                    if status not in _MOVES or not where:
                        return status < 400 and not _html(answer)
                url = url.join(where).copy_with(fragment=None)
                if not same_site(first, url):
                    return None
    except outside.Refused:
        return None
    except (TimeoutError, httpx.HTTPError, httpx.InvalidURL):
        pass
    return False


async def loads(visit: Visit, addresses: Sequence[str]) -> Finding:
    """Whether a page's files are there. One answered with a page of words instead is
    how a site says a file is gone when it answers everything."""
    for each in addresses:
        if each not in visit.files:
            visit.files[each] = asyncio.create_task(_there(visit, httpx.URL(each)))
    went = await asyncio.gather(*(visit.files[each] for each in addresses))
    answered = [(_file(each), fine) for each, fine in zip(addresses, went, strict=True)]
    missing = [each for each, fine in answered if fine is False]
    if missing:
        return Finding("files", detail=missing[0])
    return Finding(untold=frozenset(each for each, fine in answered if fine is None))


@dataclass(frozen=True)
class Form:
    key: str
    label: str


async def forms(visit: Visit, base: httpx.URL) -> list[Form] | None:
    """What the site says can be tried on it (`kernel.rehearsal`), or None when it
    doesn't say: it isn't a MechFrame site, or it's one from before this."""
    body = await _json(visit, base.join("/api/kernel/rehearsals"))
    items = body.get("items") if isinstance(body, dict) else None
    if not isinstance(items, list):
        return None
    found: dict[str, Form] = {}
    for each in items[:MAX_FORMS]:
        key, label = (each.get("key"), each.get("label")) if isinstance(each, dict) else ("", "")
        if isinstance(key, str) and _FORM.fullmatch(key) and isinstance(label, str):
            found[key] = Form(key, plain(label) or key)
    return list(found.values())


_FORM: Final = re.compile(r"[a-z0-9_.-]{3,80}")


async def rehearse(visit: Visit, base: httpx.URL, key: str) -> Finding | None:
    """One form tried on the site, with nothing kept there. None when it says nothing
    about it: it's gone, or it's been asked too often."""
    where = base.join(f"/api/kernel/rehearsals/{key}")
    try:
        async with (
            visit.turn(LONGEST_FORM),
            asked(visit.http, "POST", where, timeout=LONGEST_FORM) as answer,
        ):
            status, body = answer.status_code, _parsed(await read(answer))
    except (TimeoutError, httpx.HTTPError):
        return Finding("failed")
    if status >= 500:
        return Finding("failed", status=status)
    if status != 200 or not isinstance(body, dict) or "worked" not in body:
        return None
    worked = body["worked"]
    return Finding(nothing=True) if worked is None else Finding(None if worked else "failed")


async def _json(visit: Visit, url: httpx.URL) -> Any:
    try:
        async with visit.turn(), asked(visit.http, "GET", url) as answer:
            return _parsed(await read(answer)) if answer.status_code == 200 else None
    except (TimeoutError, httpx.HTTPError):
        return None


def _parsed(body: bytes) -> Any:
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        return None


_LOC: Final = re.compile(r"<loc>\s*([^<\s]{1,2000})\s*</loc>", re.IGNORECASE)


async def listed(visit: Visit, base: httpx.URL) -> list[str]:
    """The pages the site's sitemap lists, as paths; of a sitemap of sitemaps, the
    first one's. Read with no XML parser, since a stranger wrote it."""
    where = base.join("/sitemap.xml")
    for _ in range(2):
        try:
            async with visit.turn(), asked(visit.http, "GET", where) as answer:
                text = _decoded(answer, await read(answer)) if answer.status_code == 200 else ""
        except (TimeoutError, httpx.HTTPError):
            return []
        found = _own(base, [unescape(each) for each in _LOC.findall(text)])
        if not found or "<sitemapindex" not in text[:2000].lower():
            return [_path(each) for each in found]
        where = httpx.URL(found[0])
    return []


async def anyone(visit: Visit) -> bool:
    """Whether anything at all answers from here."""

    async def one(address: str) -> bool:
        try:
            async with visit.turn(10), asked(visit.http, "HEAD", httpx.URL(address)):
                return True
        except (TimeoutError, httpx.HTTPError):
            return False

    return any(await asyncio.gather(*(one(each) for each in WITNESSES)))
