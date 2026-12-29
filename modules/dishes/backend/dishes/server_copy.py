"""dishes: its public pages, readable by crawlers that run no JavaScript
(kernel.server_copy, SPEC.md section 9, decision 0041), though the site's own
code draws them.

`/dishes` answers the published dishes in order, each a link with its
tagline, and a `CollectionPage` JSON-LD. `/dishes/<slug>` answers a
published dish: its name, its words, its parts with their jobs, its versions,
its allergen line, its picture as `og:image`, and a `MenuItem` JSON-LD: never
a `Recipe`, which asks for ingredients and steps (decision 0124). The words
are the API's own (`service`), so the two never say different things.

A site that writes its own copy for these addresses (its `SITE_PAGES`, whose
patterns win over a module's) starts from the same pages: `page`, `list_page`
and `entries`, through `dishes.public`. It keeps the head, the picture and the
JSON-LD, puts its own title and words in with `dataclasses.replace`, and
answers `entries` from its own `sitemap`: the kernel leaves out a module's
entry for an address the site answers.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from dishes import service
from dishes.models import Dish
from kernel import server_copy

#: A description's most characters, as search results show them.
MAX_DESCRIPTION = 160


def _excerpt(words: str) -> str:
    flat = " ".join(words.split())
    if len(flat) <= MAX_DESCRIPTION:
        return flat
    cut = flat[: MAX_DESCRIPTION - 1]
    return f"{cut.rsplit(' ', 1)[0] if ' ' in cut else cut}…"


def _paragraphs(words: str) -> list[server_copy.Html]:
    return [server_copy.p(each.strip()) for each in words.split("\n\n") if each.strip()]


def _named(name: str, words: str) -> str:
    """ "Oat cream: brings the filling together", or the name alone."""
    return f"{name}: {words}" if words else name


async def page(db: AsyncSession, slug: str) -> server_copy.Page | None:
    """A published dish's page, or None: for the site's own server copy too."""
    found = await service.live(db, slug)
    if found is None:
        return None
    site = await server_copy.identity(db)
    dish = await service.shown(db, found)
    url = server_copy.absolute(dish["path"], site.url)
    picture = dish["picture"]
    data: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "MenuItem",
        "name": dish["name"],
        "description": dish["summary"],
        "url": url,
        "mainEntityOfPage": url,
    }
    if picture is not None:
        data["image"] = server_copy.absolute(picture["url"], site.url)
    parts = [_named(each["name"], each["job"]) for each in dish["parts"]]
    versions = [_named(each["name"], each["change"]) for each in dish["versions"]]
    return server_copy.Page(
        f"{dish['name']} · {site.name}" if site.name else dish["name"],
        _excerpt(dish["summary"]),
        server_copy.article(
            server_copy.h1(dish["name"]),
            server_copy.p(dish["tagline"]) if dish["tagline"] else "",
            *_paragraphs(dish["summary"]),
            (
                server_copy.section(server_copy.h2("What's in it"), server_copy.ul(*parts))
                if parts
                else ""
            ),
            (
                server_copy.section(server_copy.h2("Versions"), server_copy.ul(*versions))
                if versions
                else ""
            ),
            server_copy.section(server_copy.h2("Allergens"), *_paragraphs(dish["allergens"])),
            server_copy.p(server_copy.link("All the dishes", service.DISHES)),
        ),
        data=(data,),
        image=picture["url"] if picture is not None else None,
        kind="article",
        published=found.published_at,
        modified=found.signed_off_at,
        thing=(service.CONTENT_TYPE, found.id),
    )


def _newest(dishes: Sequence[Dish]) -> datetime | None:
    """When the words on the list last changed: its newest sign-off. An order
    or a home page place moves none."""
    return max((each.signed_off_at for each in dishes if each.signed_off_at), default=None)


async def list_page(db: AsyncSession) -> server_copy.Page:
    """The list's page: every published dish in order."""
    site = await server_copy.identity(db)
    dishes = await service.published(db)
    cards = await service.cards(db, dishes)
    return server_copy.Page(
        f"Dishes · {site.name}" if site.name else "Dishes",
        f"Dishes from {site.name}." if site.name else "Dishes.",
        [
            server_copy.h1("Dishes"),
            *(
                server_copy.section(
                    server_copy.h2(server_copy.link(card["name"], card["path"])),
                    server_copy.p(card["tagline"]) if card["tagline"] else "",
                )
                for card in cards
            ),
            "" if cards else server_copy.p("Nothing here yet."),
        ],
        data=(
            {
                "@context": "https://schema.org",
                "@type": "CollectionPage",
                "name": "Dishes",
                "url": server_copy.absolute(service.DISHES, site.url),
                "mainEntity": {
                    "@type": "ItemList",
                    "itemListElement": [
                        {
                            "@type": "ListItem",
                            "position": number,
                            "url": server_copy.absolute(card["path"], site.url),
                            "name": card["name"],
                        }
                        for number, card in enumerate(cards, start=1)
                    ],
                },
            },
        ),
        modified=_newest(dishes),
    )


async def entries(db: AsyncSession) -> list[server_copy.Entry]:
    """The list and each dish, once there's one to show."""
    dishes = await service.published(db)
    if not dishes:
        return []
    site = await server_copy.identity(db)
    return [
        server_copy.Entry(
            service.DISHES,
            modified=_newest(dishes),
            title="Dishes",
            description=f"Dishes from {site.name}." if site.name else None,
        ),
        *(
            server_copy.Entry(service.path(dish), modified=dish.signed_off_at, title=dish.name)
            for dish in dishes
        ),
    ]


class Dishes(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        slug = params.get("slug")
        return await list_page(db) if slug is None else await page(db, slug)

    async def sitemap(self, db: AsyncSession) -> Iterable[server_copy.Entry]:
        return await entries(db)


PAGES: server_copy.Pages | None = Dishes()
