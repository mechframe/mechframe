"""Asking another site whether an address is still good (contract §3), through the
kernel's guard (`kernel.outside`).

**The rule:** a checker that calls a good link broken stops being read. So what
could be the other site keeping robots out, being slow or having a bad day is
`unsure`, never broken, and `service.settle` asks again before it believes most
of the rest.

**Manners:** `Turns` has one request at a time to a host, and `GAP_SECONDS`
between two. An answer's body isn't read, and nothing of the site's goes along:
no referrer, no cookie, only a name that says what's asking.
"""

from __future__ import annotations

import asyncio
import logging
import ssl
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Final, Literal

import httpx

from kernel import outside
from link_check import players

log = logging.getLogger("link_check")

USER_AGENT: Final = "MechFrame link check"
TIMEOUT_SECONDS: Final = 10.0
#: The longest one address may take, its moves and its second try included.
LONGEST_SECONDS: Final = 60.0
#: Hosts asked at once, and the wait between two requests to one of them.
AT_ONCE: Final = 8
GAP_SECONDS = 1.0
MAX_MOVES: Final = 10
_MOVES: Final = {301, 302, 303, 307, 308}
#: What a browser would stop at too (OpenSSL's codes): not valid yet, expired, signed
#: by nobody but itself, another site's. One whose chain is missing a part isn't
#: here: a browser fetches the part itself.
_BAD_CERTIFICATE: Final = {9, 10, 18, 62}

#: What can be wrong with an address, this site's own first.
Why = Literal[
    "no_page",
    "breaks",
    "loops",
    "not_picture",
    "gone",
    "no_site",
    "certificate",
    "private",
    "unplayable",
    "kept",
    "down",
    "turned_away",
    "their_trouble",
    "unclear",
]


@dataclass(frozen=True)
class Finding:
    """What an ask found: `why` is None for a good one, and `sure` False when a
    person's browser might well open it."""

    why: Why | None = None
    status: int | None = None
    sure: bool = True


class Turns:
    """One request at a time to each host, and a wait between two."""

    def __init__(self) -> None:
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._ended: dict[str, float] = {}

    @asynccontextmanager
    async def of(self, host: str) -> AsyncIterator[None]:
        now = asyncio.get_running_loop().time
        async with self._locks[host]:
            if host in self._ended:
                await asyncio.sleep(max(0.0, self._ended[host] + GAP_SECONDS - now()))
            try:
                yield
            finally:
                self._ended[host] = now()


def client() -> httpx.AsyncClient:
    return outside.client(timeout=TIMEOUT_SECONDS, user_agent=USER_AGENT, at_once=AT_ONCE)


def host_of(address: str) -> str:
    """The host asked about `address` first: a player's is its oEmbed's."""
    return _host(httpx.URL(players.oembed(address) or address))


def _host(url: httpx.URL) -> str:
    """As it's sent. `url.host` spells a name out, and raises for one with an emoji in it."""
    return url.raw_host.decode("ascii")


@asynccontextmanager
async def _asked(
    http: httpx.AsyncClient, turns: Turns, method: str, url: httpx.URL
) -> AsyncIterator[httpx.Response]:
    """One request, in its host's turn. httpx reads `url.host` to write the Host header,
    so it's given the one it would write."""
    named = {"host": url.netloc.decode("ascii")}
    async with turns.of(_host(url)), http.stream(method, url, headers=named) as answer:
        yield answer


async def ask(
    http: httpx.AsyncClient,
    turns: Turns,
    address: str,
    *,
    picture: bool,
    longest: float = LONGEST_SECONDS,
) -> Finding:
    """How one address of another site stands now. Raises nothing."""
    try:
        async with asyncio.timeout(longest):
            if not picture and (about := players.oembed(address)) is not None:
                return await _player(http, turns, about)
            return await _page(http, turns, address, picture)
    except outside.Refused as refused:
        # Another port, or an address with a password in it: a browser may open it.
        return Finding("private") if refused.why == "private" else Finding("unclear", sure=False)
    except outside.NoSuchHost:
        return Finding("no_site")
    except (httpx.ConnectError, httpx.ConnectTimeout) as error:
        return _no_connection(error)
    except (TimeoutError, httpx.HTTPError, httpx.InvalidURL):
        return Finding("unclear", sure=False)
    except Exception as error:  # a stranger's answer mustn't stop the others being asked
        log.warning("An address couldn't be asked (%s).", type(error).__name__)
        return Finding("unclear", sure=False)


def _no_connection(error: BaseException) -> Finding:
    """Whether the certificate stopped it, the only trouble with TLS that's surely theirs."""
    cause: BaseException | None = error
    while cause is not None:
        if isinstance(cause, ssl.SSLCertVerificationError):
            known = cause.verify_code in _BAD_CERTIFICATE
            return Finding("certificate") if known else Finding("unclear", sure=False)
        if isinstance(cause, ssl.SSLError):
            return Finding("unclear", sure=False)
        cause = cause.__cause__ or cause.__context__
    return Finding("down")


async def _player(http: httpx.AsyncClient, turns: Turns, about: str) -> Finding:
    async with _asked(http, turns, "GET", httpx.URL(about)) as answer:
        status = answer.status_code
    if status == 404:
        return Finding("unplayable", status)
    if status in (401, 403):
        return Finding("kept", status)
    return _by_status(status)


def _by_status(status: int) -> Finding:
    if 200 <= status < 300:
        return Finding(status=status)
    if status in (404, 410):
        return Finding("gone", status)
    if status >= 500:
        return Finding("their_trouble", status, sure=False)
    return Finding("turned_away" if status >= 400 else "unclear", status, sure=False)


async def _page(http: httpx.AsyncClient, turns: Turns, address: str, picture: bool) -> Finding:
    """HEAD, then GET for anything but a good answer: some sites answer HEAD badly."""
    try:
        found = await _follow(http, turns, "HEAD", address, picture)
        if found.why is None:
            return found
    except (outside.Refused, httpx.ConnectError, httpx.ConnectTimeout):
        raise  # GET would go no further
    except httpx.HTTPError:
        pass
    return await _follow(http, turns, "GET", address, picture)


async def _follow(
    http: httpx.AsyncClient, turns: Turns, method: str, address: str, picture: bool
) -> Finding:
    url, cookies, status = httpx.URL(address), False, None
    for _ in range(MAX_MOVES + 1):
        async with _asked(http, turns, method, url) as answer:
            status, headers = answer.status_code, answer.headers
        where = headers.get("location")
        if status not in _MOVES or not where:
            found = _by_status(status)
            kind = headers.get("content-type", "").partition(";")[0].strip().lower()
            page = kind in ("text/html", "application/xhtml+xml")
            return Finding("not_picture", status) if picture and page and not found.why else found
        cookies = cookies or "set-cookie" in headers
        url = url.join(where).copy_with(fragment=None)
    # One that hands out a cookie and asks for it back goes round only here.
    return Finding("loops", status, sure=not cookies)
