"""licensing: its public pages, readable by crawlers that run no JavaScript
(kernel.server_copy, SPEC.md section 9, decision 0041).

`/beats` answers the newest beats for sale, each a link with its tempo and what
its licenses start at, and a `CollectionPage` JSON-LD. `/beats/<slug>` answers
one: its makers, its licenses with their files and prices, and a `Product`
JSON-LD with an `Offer` for each license that has a price. The words are the
API's own (`service`).

A buyer's own pages (`/beats/thanks`, and `/beats/files/<key>`, which a mailed
key opens) and a license's check (`/license/<number>`) say what they're for,
answered `noindex` and never in the sitemap. None reads its key or its number:
a link scanner opening one learns nothing.

A site whose store is elsewhere (`Options(path="/music/beats")`) draws its own
pages there; the module's at `/beats` move to it, and the site's own server
copy answers a beat's page with `page(db, slug)` (`licensing.public`). The
check never moves: it's printed on agreements.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, server_copy
from licensing import service
from licensing.options import DEFAULT_PATH, base

STORE = "Beat store"
LEAD = "Preview a beat, then pick a license."
_SCHEMA = "https://schema.org/"
#: A buyer's own pages: what each is called, and its line.
THANKS = (
    "Thank you",
    "Your files and your agreement are on their way to the email address you gave.",
)
FILES = ("Your license", "The files and the agreement your license comes with.")
CHECK = ("License check", "Whether a license this site sold is real, and whether it still stands.")
_FILE_WORDS = {"wav": "WAV", "stems": "stems", "mp3": "MP3"}


def _and(words: Sequence[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _titled(title: str, site: server_copy.Identity) -> str:
    return f"{title} · {site.name}" if site.name else title


def _tempo(beat: Mapping[str, Any]) -> str:
    parts = [f"{beat['bpm']} BPM" if beat["bpm"] else "", beat["key"] or ""]
    return ", ".join(each for each in parts if each)


def _line(beat: Mapping[str, Any]) -> str:
    """ "Trap, 92 BPM, A minor", leaving out what it hasn't got."""
    genre = beat["genre"]["label"] if beat["genre"] else ""
    return ", ".join(each for each in (genre, _tempo(beat)) if each)


def _from(beat: Mapping[str, Any]) -> str:
    prices = [each["price"] for each in beat["tiers"] if each["price"] is not None]
    return f"Licenses from {service.money(min(prices), beat['currency'])}" if prices else ""


def _decimal(amount: int, currency: str) -> str:
    if currency.lower() in service.WHOLE_CURRENCIES:
        return str(amount)
    return f"{amount / 100:.2f}"


def _license(offer: Mapping[str, Any], currency: str) -> str:
    """ "Basic: $49.99, WAV"."""
    price = service.money(offer["price"], currency) if offer["price"] is not None else ""
    files = _and([_FILE_WORDS[each] for each in offer["files"]]) if offer["files"] else ""
    return f"{offer['name']}: " + ", ".join(each for each in (price, files) if each)


async def page(db: AsyncSession, slug: str) -> server_copy.Page | None:
    """A beat for sale's page, or None: for the site's own server copy too."""
    try:
        work = await service.live(db, slug)
    except Problem:
        return None
    beat = (await service.shown(db, [work]))[0]
    site = await server_copy.identity(db)
    url = server_copy.absolute(service.path_of(slug), site.url)
    makers = f"Produced by {_and(beat['producers'])}" if beat["producers"] else ""
    line, moods = _line(beat), ", ".join(each["label"] for each in beat["moods"])
    description = (
        ". ".join(each for each in (line, makers, _from(beat)) if each) or work.title
    ) + "."
    data: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": work.title,
        "url": url,
        "description": description,
        "category": "Beat",
        "offers": [
            {
                "@type": "Offer",
                "name": offer["name"],
                "price": _decimal(offer["price"], beat["currency"]),
                "priceCurrency": beat["currency"].upper(),
                "availability": f"{_SCHEMA}{'InStock' if offer['available'] else 'OutOfStock'}",
                "url": url,
            }
            for offer in beat["tiers"]
            if offer["price"] is not None
        ],
    }
    cover = beat["cover"]
    if cover is not None:
        data["image"] = server_copy.absolute(cover["url"], site.url)
    return server_copy.Page(
        _titled(work.title, site),
        description,
        server_copy.article(
            server_copy.h1(work.title),
            server_copy.p(line) if line else "",
            server_copy.p(moods) if moods else "",
            server_copy.p(makers) if makers else "",
            server_copy.h2("Licenses"),
            server_copy.ul(*(_license(offer, beat["currency"]) for offer in beat["tiers"])),
            server_copy.p(server_copy.link("All beats", base())),
        ),
        data=(data,),
        image=cover["url"] if cover is not None else None,
        published=work.published_at,
        modified=work.updated_at,
        thing=(service.CONTENT_TYPE, work.id),
    )


async def listing(db: AsyncSession) -> server_copy.Page:
    """The store's page: its newest beats for sale."""
    site = await server_copy.identity(db)
    found = await service.beats(
        db, genre=None, mood=None, key=None, bpm_min=None, bpm_max=None, cursor=None
    )
    beats = found["items"]
    return server_copy.Page(
        _titled(STORE, site),
        LEAD,
        [
            server_copy.h1(STORE),
            server_copy.p(LEAD),
            *(
                [
                    server_copy.section(
                        server_copy.h2(
                            server_copy.link(beat["title"], service.path_of(beat["slug"]))
                        ),
                        server_copy.p(
                            ". ".join(each for each in (_line(beat), _from(beat)) if each)
                        ),
                    )
                    for beat in beats
                ]
                or [server_copy.p("No beats are for sale yet.")]
            ),
        ],
        data=(
            {
                "@context": "https://schema.org",
                "@type": "CollectionPage",
                "name": STORE,
                "url": server_copy.absolute(base(), site.url),
                "mainEntity": {
                    "@type": "ItemList",
                    "itemListElement": [
                        {
                            "@type": "ListItem",
                            "position": number,
                            "url": server_copy.absolute(service.path_of(beat["slug"]), site.url),
                            "name": beat["title"],
                        }
                        for number, beat in enumerate(beats, start=1)
                    ],
                },
            },
        ),
    )


async def _own(db: AsyncSession, words: tuple[str, str]) -> server_copy.Page:
    """A buyer's own page, or a license's check: what it's for, and nothing read."""
    title, line = words
    return server_copy.Page(
        _titled(title, await server_copy.identity(db)),
        line,
        server_copy.article(server_copy.h1(title), server_copy.p(line)),
        noindex=True,
    )


class Store(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        if "number" in params:
            return await _own(db, CHECK)
        if base() != DEFAULT_PATH:
            # The site draws its store elsewhere: this address moves there.
            return server_copy.Moved(f"{base()}{path.removeprefix(DEFAULT_PATH)}")
        if "key" in params:
            return await _own(db, FILES)
        if "slug" in params:
            return await page(db, params["slug"])
        return await (_own(db, THANKS) if path.rstrip("/").endswith("/thanks") else listing(db))

    async def sitemap(self, db: AsyncSession) -> Iterable[server_copy.Entry]:
        if base() != DEFAULT_PATH:
            return []
        found = await service.live_beats(db)
        return [
            server_copy.Entry(
                DEFAULT_PATH,
                modified=max((beat["updated_at"] for beat in found), default=None),
                title=STORE,
                description=LEAD,
            ),
            *(
                server_copy.Entry(beat["path"], modified=beat["updated_at"], title=beat["title"])
                for beat in found
            ),
        ]


PAGES: server_copy.Pages | None = Store()
