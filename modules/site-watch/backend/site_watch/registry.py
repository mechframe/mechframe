"""When a domain runs out, from its registry (RDAP, RFC 9083; contract §5).

IANA's list says which registry answers for an ending (`https://data.iana.org/rdap/
dns.json`, RFC 9224). Some countries' don't: then there's nothing to say, and nothing
is called wrong. Everything goes through the kernel's guard.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final

import httpx

from kernel import clock
from site_watch.asking import Finding, Visit, asked, read

LIST: Final = "https://data.iana.org/rdap/dns.json"
#: How long IANA's list is kept. It changes a few times a month.
KEPT: Final = timedelta(days=2)
_MOVES: Final = {301, 302, 303, 307, 308}
#: A registry that turned the question away, which says nothing of the name.
_NOT_NOW: Final = {401, 403, 408, 429}
#: Names many people's sites are under, which are their host's to renew.
NOT_THEIRS: Final = frozenset(
    {
        "railway.app",
        "netlify.app",
        "vercel.app",
        "pages.dev",
        "workers.dev",
        "herokuapp.com",
        "fly.dev",
        "onrender.com",
        "github.io",
        "web.app",
        "firebaseapp.com",
        "azurewebsites.net",
        "myshopify.com",
        "wordpress.com",
        "wixsite.com",
        "squarespace.com",
    }
)


@dataclass
class _Kept:
    services: dict[str, str]
    at: datetime | None = None


_kept = _Kept({})


def forget() -> None:
    """IANA's list forgotten, for the tests."""
    _kept.services, _kept.at = {}, None


async def _json(http: httpx.AsyncClient, address: str) -> tuple[int, Any]:
    url = httpx.URL(address)
    for _ in range(4):
        async with asked(http, "GET", url, headers={"accept": "application/rdap+json"}) as answer:
            where = answer.headers.get("location")
            if answer.status_code not in _MOVES or not where:
                body = await read(answer)
                try:
                    return answer.status_code, json.loads(body)
                except (ValueError, RecursionError):
                    return answer.status_code, None
            url = url.join(where)
    return 0, None


async def _services(http: httpx.AsyncClient) -> dict[str, str]:
    """Each ending's registry, by IANA's list."""
    now = clock.now()
    if _kept.at is not None and now - _kept.at < KEPT:
        return _kept.services
    status, body = await _json(http, LIST)
    found: dict[str, str] = {}
    services = body.get("services") if status == 200 and isinstance(body, dict) else None
    for entry in services if isinstance(services, list) else []:
        try:
            endings, addresses = entry
            address = next(each for each in addresses if each.startswith("https://"))
            found.update({str(ending).lower(): address for ending in endings})
        except (TypeError, ValueError, AttributeError, StopIteration):
            continue
    if not found:
        raise httpx.ReadError("IANA's list couldn't be read.")
    _kept.services, _kept.at = found, now
    return found


def _runs_out(body: Any) -> datetime | None:
    events = body.get("events") if isinstance(body, dict) else None
    for each in events if isinstance(events, list) else []:
        if isinstance(each, dict) and each.get("eventAction") == "expiration":
            try:
                when = datetime.fromisoformat(str(each.get("eventDate")))
            except ValueError:
                return None
            # UTC's day is the one that's said, here and in the browser.
            return when.replace(tzinfo=UTC) if when.tzinfo is None else when.astimezone(UTC)
    return None


async def domain(visit: Visit, host: str) -> tuple[str, Finding] | None:
    """The domain `host` is under and when it runs out (`until`), or that there's
    nothing to say. None when nobody answered: ask again later.

    The registry knows its own names and no others, so the shortest it has is the one:
    `example.co.uk` for `shop.example.co.uk`, since nobody can hold `co.uk`."""
    labels = host.lower().rstrip(".").split(".")
    nothing = (host, Finding(nothing=True))
    if len(labels) < 2 or labels[-1].isdigit() or ":" in host:
        return nothing
    try:
        async with visit.turn():
            base = (await _services(visit.http)).get(labels[-1])
            if base is None:
                return nothing
            for size in range(2, min(len(labels), 4) + 1):
                name = ".".join(labels[-size:])
                if name in NOT_THEIRS:
                    return nothing
                status, body = await _json(visit.http, f"{base.rstrip('/')}/domain/{name}")
                if status in _NOT_NOW or status >= 500:
                    return None
                if status == 200:
                    until = _runs_out(body)
                    return name, Finding(nothing=until is None, until=until)
    except (TimeoutError, httpx.HTTPError, httpx.InvalidURL):
        return None
    return nothing
