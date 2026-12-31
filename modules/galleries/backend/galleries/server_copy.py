"""galleries: its public pages, readable by crawlers that run no JavaScript
(kernel.server_copy, SPEC.md section 9, decision 0041).

`/photos` answers the newest published albums, each a link with its day, its
place and how many photos it has, and a `CollectionPage` JSON-LD.
`/photos/<slug>` answers a published album: its title, day, place, words and
who took the photos, then its first photos in order, each with its alt text
and its caption, and an `ImageGallery` JSON-LD whose photos are `ImageObject`s.
A photo opened full screen (`?photo=`) is the album's own page, so the
canonical address is the album's. The words are the API's own (`service`), so
the two never say different things.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from html import escape
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from galleries import service
from galleries.models import Album
from kernel import lifecycle, server_copy

#: A description's most characters, as search results show them.
MAX_DESCRIPTION = 160
HEADING = "Photos"


def _excerpt(words: str) -> str:
    flat = " ".join(words.split())
    if len(flat) <= MAX_DESCRIPTION:
        return flat
    cut = flat[: MAX_DESCRIPTION - 1]
    # At a word's end when there is one; an unbroken run is cut where it is.
    return f"{cut.rsplit(' ', 1)[0] if ' ' in cut else cut}…"


def _paragraphs(words: str) -> list[server_copy.Html]:
    """A paragraph for each blank line, its own line breaks kept, as the page draws them."""
    return [
        server_copy.cleaned(f"<p>{'<br>'.join(escape(each.strip()).splitlines())}</p>")
        for each in words.split("\n\n")
        if each.strip()
    ]


def _lead(site: server_copy.Identity) -> str:
    return f"Photos from {site.name}." if site.name else "Photos."


def _titled(title: str, site: server_copy.Identity) -> str:
    return f"{title} · {site.name}" if site.name else title


def _line(card: Mapping[str, Any], album: Album) -> server_copy.Html:
    """The day, the place and how many photos, as the page has them."""
    rest = [each for each in (card["place"], service.count_words(card["count"])) if each]
    return server_copy.p(
        server_copy.time(album.date, service.day_words(album.date)),
        "".join(f" · {each}" for each in rest),
    )


def _said(photo: Mapping[str, Any]) -> str:
    """What a photo is in words: its alt text, or its caption; empty for one with neither."""
    picture = photo["picture"]
    alt = "" if picture["decorative"] else picture["alt"]
    return alt or photo["caption"]


def _figure(photo: Mapping[str, Any], count: int) -> server_copy.Html:
    """The photo and its caption; one with no words of its own is said by its place, as on the page."""
    picture = photo["picture"]
    said = _said(photo) or f"Photo {photo['number']} of {count}"
    caption = f"<figcaption>{escape(photo['caption'])}</figcaption>" if photo["caption"] else ""
    return server_copy.cleaned(
        f'<figure><img src="{escape(picture["url"])}" alt="{escape(said)}" '
        f'width="{picture["width"]}" height="{picture["height"]}">{caption}</figure>'
    )


class AlbumPages(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        site = await server_copy.identity(db)
        slug = params.get("slug")
        if slug is None:
            return await self._list(db, site)
        found = await service.live(db, slug)
        return None if found is None else await self._album(db, site, found)

    async def _album(
        self, db: AsyncSession, site: server_copy.Identity, album: Album
    ) -> server_copy.Page:
        shown = await service.shown_page(db, album)
        photos, cover = shown["photos"]["items"], shown["cover"]
        url = server_copy.absolute(shown["path"], site.url)
        photographed = f"{service.count_words(shown['count'])}, {service.day_words(album.date)}."
        description = _excerpt(album.about) or f"{album.title}: {photographed}"
        gallery: dict[str, Any] = {
            "@context": "https://schema.org",
            "@type": "ImageGallery",
            "name": album.title,
            "description": album.about or description,
            "datePublished": (album.published_at or album.created_at).date().isoformat(),
            "url": url,
            "mainEntityOfPage": url,
            "image": [self._image(photo, album, site) for photo in photos],
        }
        if album.place:
            gallery["contentLocation"] = {"@type": "Place", "name": album.place}
        return server_copy.Page(
            _titled(album.title, site),
            description,
            server_copy.article(
                server_copy.h1(album.title),
                _line(shown, album),
                *_paragraphs(album.about),
                server_copy.p(f"Photos by {album.credit}") if album.credit else "",
                *(_figure(photo, shown["count"]) for photo in photos),
                server_copy.p(server_copy.link("All the albums", service.PHOTOS)),
            ),
            data=(gallery,),
            image=cover["url"] if cover is not None else None,
            kind="article",
            published=album.published_at,
            modified=album.updated_at,
        )

    @staticmethod
    def _image(
        photo: Mapping[str, Any], album: Album, site: server_copy.Identity
    ) -> dict[str, Any]:
        picture = photo["picture"]
        image = {
            "@type": "ImageObject",
            "contentUrl": server_copy.absolute(picture["url"], site.url),
            "width": picture["width"],
            "height": picture["height"],
        }
        if _said(photo):
            image["name"] = _said(photo)
        if photo["caption"]:
            image["caption"] = photo["caption"]
        if album.credit:
            image["creditText"] = album.credit
        return image

    async def _list(self, db: AsyncSession, site: server_copy.Identity) -> server_copy.Page:
        albums = await service.newest(db)
        cards = await service.shown(db, albums)
        items = [
            server_copy.section(
                server_copy.h2(server_copy.link(album.title, service.path(album))),
                _line(card, album),
            )
            for album, card in zip(albums, cards, strict=True)
        ]
        return server_copy.Page(
            _titled(HEADING, site),
            _lead(site),
            [
                server_copy.h1(HEADING),
                *(items or [server_copy.p("Nothing here yet.")]),
            ],
            data=(_collection(site, albums),),
            image=next((card["cover"]["url"] for card in cards if card["cover"]), None),
            modified=max((album.updated_at for album in albums), default=None),
        )

    async def sitemap(self, db: AsyncSession) -> Iterable[server_copy.Entry]:
        found = list(
            await db.scalars(
                select(Album)
                .where(lifecycle.visible(Album))
                .order_by(Album.date.desc(), Album.id.desc())
            )
        )
        site = await server_copy.identity(db)
        return [
            server_copy.Entry(
                service.PHOTOS,
                modified=max((album.updated_at for album in found), default=None),
                title=HEADING,
                description=_lead(site),
            ),
            *(
                server_copy.Entry(service.path(album), modified=album.updated_at, title=album.title)
                for album in found
            ),
        ]


def _collection(site: server_copy.Identity, albums: Sequence[Album]) -> dict[str, Any]:
    return {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": HEADING,
        "url": server_copy.absolute(service.PHOTOS, site.url),
        "mainEntity": {
            "@type": "ItemList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": number,
                    "url": server_copy.absolute(service.path(album), site.url),
                    "name": album.title,
                }
                for number, album in enumerate(albums, start=1)
            ],
        },
    }


PAGES: server_copy.Pages | None = AlbumPages()
