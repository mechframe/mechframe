"""The errors visitors' browsers hit (hook 20, decision 0166; contract
`dev plans/contracts/error-desk.md` §2; SPEC.md sections 6 and 7).

A page that breaks in a browser tells nobody: the visitor leaves, and the site's log
never hears of it. So the kernel's web half sends what its pages hit to
`POST /api/kernel/page-errors`, and a module that wants to hear gives its
`page_errors.py`'s `HEAR`:

    async def _hear(db: AsyncSession, error: page_errors.PageError) -> None:
        await service.add(db, error)

    HEAR = _hear

It's called in the request's session, inside a savepoint; the kernel commits. One that
raises is logged, and the next still hears.

- **What isn't the site's fault is left out** (`_noise`, `Desk.take`): a browser
  extension's errors, a tab still open from before an update, a connection that dropped, a
  crawler's.
- **Nothing says who.** A module is never given what the browser sent: an address, a token
  or words somebody typed are taken out of the message (`said`), a page that isn't in
  search goes by the shape of its address (`_page`), and of the browser only
  "Safari 17 on iPhone" is kept.
- **Places are in the source** (`kernel.source_maps`), when the site's build makes maps.

Anyone may send one, as visitors aren't signed in, so all of it is only ever shown as
words: a made-up one can name only the places that are in the build.
"""

from __future__ import annotations

import inspect
import logging
import re
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, redact, server_copy
from kernel.auth.sessions import device_label
from kernel.source_maps import Place, Spot, WebBuild, asset

if TYPE_CHECKING:
    from kernel.modules import InstalledModule

log = logging.getLogger(__name__)

#: What the visitor saw: the whole page failed, a part of it was missing, or neither.
Saw = Literal["page", "part", "nothing"]

MAX_NAME: Final = 80
MAX_MESSAGE: Final = 300
MAX_PART: Final = 120
MAX_PAGE: Final = 300
#: The places kept of what led to one.
MAX_FRAMES: Final = 10
#: The most that's read of a stack's line, from its end: an address of the site's is shorter.
MAX_ADDRESS: Final = 600


@dataclass(frozen=True)
class PageError:
    """One error a visitor's browser hit, with nothing in it that says who."""

    saw: Saw
    #: "TypeError".
    name: str
    #: Its words, on one line.
    message: str
    #: What failed to draw: "blog's part of site.footer". "" but for a `part`.
    part: str
    #: "/blog/hello", or the shape of an address that isn't in search:
    #: "/account/orders/:id". "" when it isn't known, "*" where the site has no page.
    page: str
    #: "Safari 17 on iPhone".
    device: str
    #: The entry script of the build it happened in.
    build: str
    at: datetime
    #: Where it broke: the first place that isn't a library's, else the first. None when
    #: the browser said nothing of where.
    place: Place | None = None
    #: What led there, the place it was raised at first.
    frames: tuple[Place, ...] = ()


Hearer = Callable[[AsyncSession, PageError], Awaitable[None]]


class PageReport(BaseModel):
    """What a browser sends."""

    model_config = ConfigDict(extra="forbid", strict=True)

    saw: Saw
    name: Annotated[str, Field(max_length=200)] = ""
    message: Annotated[str, Field(max_length=2000)] = ""
    stack: Annotated[str, Field(max_length=8000)] = ""
    part: Annotated[str, Field(max_length=200)] = ""
    #: The page's path, with no query, and the router's pattern for it.
    path: Annotated[str, Field(max_length=1000)] = ""
    route: Annotated[str, Field(max_length=MAX_PAGE)] = ""
    #: The page's entry script, by its name.
    build: Annotated[str, Field(max_length=200)]


# --- what isn't the site's fault --------------------------------------------------------------

#: A page left while something loaded, and a wait somebody called off.
_QUIET_NAMES: Final = frozenset({"AbortError", "ChunkLoadError"})
_QUIET = re.compile(
    "|".join(
        (
            # A connection that dropped, in Chrome's, Firefox's and Safari's words.
            r"^Failed to fetch\b",
            r"^NetworkError\b",
            r"^Load failed\b",
            r"^network error$",
            r"network connection was lost",
            r"Internet connection appears to be offline",
            r"^The operation was aborted",
            r"^(?:cancelled|canceled)$",
            # A page's code or its styles that didn't arrive (`isMissingCode`).
            r"dynamically imported module",
            r"Importing a module script failed",
            r"Unable to preload CSS",
            # What says nothing of what broke, and a warning that breaks nothing.
            r"^Script error\.?$",
            r"^ResizeObserver loop\b",
        )
    ),
    re.I,
)
_CRAWLER = re.compile(r"bot\b|crawl|spider|slurp|facebookexternalhit|lighthouse", re.I)


def _noise(report: PageReport, agent: str) -> bool:
    return bool(
        report.name in _QUIET_NAMES
        or _QUIET.search(report.message.strip())
        or _CRAWLER.search(agent)
    )


# --- where it was -----------------------------------------------------------------------------

#: A line of a stack, in Chrome's words (`at Cart (https://…/a.js:1:20)`) and in Firefox's and
#: Safari's (`Cart@https://…/a.js:1:20`): the address, its line and its column end it.
_FRAME = re.compile(r"(?:^|[\s(@])([a-z][a-z0-9+.-]*:[^\s()]*):(\d{1,9}):(\d{1,9})\)?\s*$", re.I)


def _spots(stack: str) -> tuple[list[Spot], bool]:
    """The places of the site's own scripts a stack names, in its order, and whether the first
    place it names at all is one of them: an extension's error, or one of what an app's own
    browser added to the page, starts somewhere else."""
    found: list[Spot] = []
    ours_first = False
    first = True
    for line in stack.splitlines():
        frame = _FRAME.search(line[-MAX_ADDRESS:])
        if frame is None:
            continue
        name = asset(frame.group(1))
        if first:
            ours_first, first = name is not None, False
        if name is not None:
            found.append(Spot(name, int(frame.group(2)), int(frame.group(3))))
    return found, ours_first or first


# --- what it says -----------------------------------------------------------------------------

_UNSEEN = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")
_NAME = re.compile(r"[\w$][\w$. -]*")
#: Something in quotes, whose opening one doesn't end a word, as an apostrophe does.
_QUOTED = re.compile(
    r"(?<![\w])(?:'([^']*)'|\"([^\"]*)\"|`([^`]*)`|“([^”]*)”|\u2018([^\u2019]*)\u2019)(?!\w)"
)
#: What code calls a thing, or one character of what it couldn't read.
_IN_CODE = re.compile(r"[A-Za-z_$#.][\w$.#-]{0,59}|.")
#: What JSON couldn't be read of: words that look like a name in code may be a person's there,
#: so only a character of them stays, or the "undefined" that says nothing was there to read.
_IN_JSON = re.compile(r"undefined|.")
_JSON = re.compile(r"\bJSON\b")
#: The piece of it a browser shows, which has quotes of its own.
_PIECE = re.compile(r'"(.*)"')
_ID = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)
#: Five digits or more, as a phone or a card number has them: together, or in groups.
_LONG_NUMBER = re.compile(r"(?<![\w#])\+?\d(?:[ ().-]{0,2}\d){4,}(?!\w)")


def _line(text: str, limit: int) -> str:
    line = " ".join(_UNSEEN.sub(" ", text).split())
    return line if len(line) <= limit else f"{line[: limit - 1].rstrip()}…"


def _unquoted(text: str, quoted: re.Pattern[str], kept: re.Pattern[str]) -> str:
    """`text` with what's in quotes taken out of them, but for what's `kept`."""

    def left(match: re.Match[str]) -> str:
        inside = next((each for each in match.groups() if each is not None), "")
        whole = match.group(0)
        return whole if not inside or kept.fullmatch(inside) else f"{whole[0]}…{whole[-1]}"

    return quoted.sub(left, text)


def said(message: str) -> str:
    """An error's words with nothing in them a person may have typed: what the kernel takes
    out of its own logs (`redact`), ids, long numbers, and what's in quotes unless it's the
    name of something in code. Of JSON that couldn't be read, no name stays either."""
    text = redact.clean_text(_UNSEEN.sub(" ", message))
    if _JSON.search(text):
        text = _unquoted(_unquoted(text, _PIECE, _IN_JSON), _QUOTED, _IN_JSON)
    else:
        text = _unquoted(text, _QUOTED, _IN_CODE)
    return _line(_LONG_NUMBER.sub("[number]", _ID.sub("[id]", text)), MAX_MESSAGE)


# --- the page ---------------------------------------------------------------------------------

_SHAPE = re.compile(r"/|(?:/(?:[A-Za-z0-9._~-]+|:[A-Za-z_]\w*\??|\*))+")


def _is_shape(route: str, path: str) -> bool:
    """Whether `route` is a router's pattern, and `path` one of its addresses."""
    if not _SHAPE.fullmatch(route):
        return False
    given = [part for part in path.split("/") if part]
    wanted = [part for part in route.split("/") if part]
    for index, part in enumerate(wanted):
        if part == "*":
            return True
        if index >= len(given):
            return part.endswith("?") and index == len(wanted) - 1
        if not part.startswith(":") and part != given[index]:
            return False
    return len(given) == len(wanted)


async def _page(
    db: AsyncSession,
    report: PageReport,
    routes: server_copy.Routes,
    on: frozenset[str],
) -> str:
    """The page, as `PageError.page` has it. Only a page that search engines may list is named
    by its own address: anyone can find it. Any other's could hold a key or lead to a person."""
    path, route = report.path, report.route
    if route == "*":
        return "*"
    if not path.startswith("/") or len(path) > MAX_PAGE or not _is_shape(route, path):
        return ""
    if route == path:
        return path  # every address of it is this one
    match = routes.resolve(path, on)
    if match is None or match.member or match.file:
        return route
    try:
        async with db.begin_nested():
            found = await routes.pages_of(match.module).page(db, path, match.params)
    except Exception as error:  # the page may be what broke
        log.warning("The page at %s couldn't be read (%s).", route, type(error).__name__)
        return route
    listed = isinstance(found, server_copy.Page) and not found.noindex
    return path if listed else route


# --- handing it on ----------------------------------------------------------------------------


def build(installed: Iterable[InstalledModule]) -> tuple[tuple[str, Hearer], ...]:
    """Every module's `HEAR`, with its id. ValueError, naming the module, for one that isn't
    `async def`."""
    found = []
    for module in sorted(installed, key=lambda each: each.id):
        if module.hear_page_error is None:
            continue
        if not inspect.iscoroutinefunction(module.hear_page_error):
            raise ValueError(f"{module.id}'s page_errors.py: HEAR must be async def (db, error).")
        found.append((module.id, module.hear_page_error))
    return tuple(found)


@dataclass
class Desk:
    """Who listens, and the build they're told of (`app.state.page_errors`)."""

    hearers: tuple[tuple[str, Hearer], ...]
    build: WebBuild

    async def take(
        self,
        db: AsyncSession,
        report: PageReport,
        *,
        agent: str,
        routes: server_copy.Routes,
        on: frozenset[str],
    ) -> bool:
        """What a browser sent, handed to each module on that listens; False when it was left
        out, or nobody does. The caller commits."""
        listening = [(module, hear) for module, hear in self.hearers if module in on]
        if not listening or not self.build.name or report.build != self.build.name:
            return False
        if _noise(report, agent):
            return False
        spots, ours = _spots(report.stack)
        spots = [spot for spot in spots if self.build.has(spot.asset)][:MAX_FRAMES]
        # What a visitor saw break is the site's to know of, even when nothing says where.
        if not ours or (report.saw == "nothing" and not spots):
            return False
        frames = await self.build.places(spots)
        name = _line(report.name, MAX_NAME)
        error = PageError(
            saw=report.saw,
            name=name if _NAME.fullmatch(name) else "Error",
            message=said(report.message),
            part=_line(redact.clean_text(report.part), MAX_PART) if report.saw == "part" else "",
            page=await _page(db, report, routes, on),
            device=device_label(agent, version=True),
            build=self.build.name,
            at=clock.now(),
            place=next((each for each in frames if each.own), frames[0] if frames else None),
            frames=tuple(frames),
        )
        for module, hear in listening:
            await _told(db, module, hear, error)
        return True


async def _told(db: AsyncSession, module: str, hear: Hearer, error: PageError) -> None:
    try:
        async with db.begin_nested():
            await hear(db, error)
    except Exception:
        log.exception("%s couldn't take an error a visitor's browser hit.", module)


__all__ = ["Hearer", "PageError", "Place", "Saw"]
