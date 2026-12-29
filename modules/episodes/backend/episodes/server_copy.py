"""episodes: its public pages, readable by crawlers that run no JavaScript
(kernel.server_copy, SPEC.md section 9, decision 0041).

`/episodes` answers the newest published episodes, each a link with its date,
and a `CollectionPage` JSON-LD. `/episodes/<slug>` answers a published
episode: its title, date and summary, a link to the video and one to what it's
about, and a `VideoObject` JSON-LD with what Google asks of a video. With no
picture of the site's own, the JSON-LD names YouTube's thumbnail: only a
machine reads it, so no visitor's browser asks YouTube for anything. The words
are the API's own (`service`), so the two never say different things.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from episodes import service
from episodes.models import Episode
from kernel import lifecycle, server_copy

#: A description's most characters, as search results show them.
MAX_DESCRIPTION = 160
HEADING = "Episodes"


def _excerpt(words: str) -> str:
    flat = " ".join(words.split())
    if len(flat) <= MAX_DESCRIPTION:
        return flat
    cut = flat[: MAX_DESCRIPTION - 1]
    # At a word's end when there is one; an unbroken run is cut where it is.
    return f"{cut.rsplit(' ', 1)[0] if ' ' in cut else cut}…"


def _paragraphs(words: str) -> list[server_copy.Html]:
    return [server_copy.p(each.strip()) for each in words.split("\n\n") if each.strip()]


def _lead(site: server_copy.Identity) -> str:
    return f"Episodes from {site.name}." if site.name else "Episodes."


def _titled(title: str, site: server_copy.Identity) -> str:
    return f"{title} · {site.name}" if site.name else title


def _when(episode: Episode) -> server_copy.Html:
    return server_copy.p(server_copy.time(episode.date, service.day_words(episode.date)))


class EpisodePages(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        site = await server_copy.identity(db)
        slug = params.get("slug")
        if slug is None:
            return await self._list(db, site)
        found = await service.live(db, slug)
        return None if found is None else await self._episode(db, site, found)

    async def _episode(
        self, db: AsyncSession, site: server_copy.Identity, episode: Episode
    ) -> server_copy.Page:
        (shown,) = await service.shown(db, [episode])
        url = server_copy.absolute(shown["path"], site.url)
        description = _excerpt(episode.summary) or episode.title
        picture, about = shown["picture"], shown["about"]
        thumbnail = (
            server_copy.absolute(picture["url"], site.url)
            if picture is not None
            else f"https://i.ytimg.com/vi/{episode.video_id}/hqdefault.jpg"
        )
        video = {
            "@context": "https://schema.org",
            "@type": "VideoObject",
            "name": episode.title,
            "description": episode.summary or description,
            "thumbnailUrl": [thumbnail],
            "uploadDate": shown["date"],
            "embedUrl": f"https://www.youtube.com/embed/{episode.video_id}",
            "url": url,
            "mainEntityOfPage": url,
        }
        if about is not None:
            video["about"] = {"@type": "Thing", "name": about["title"]}
            if about["path"]:
                video["about"]["url"] = server_copy.absolute(about["path"], site.url)
        return server_copy.Page(
            _titled(episode.title, site),
            description,
            server_copy.article(
                server_copy.h1(episode.title),
                _when(episode),
                server_copy.p(server_copy.link("Watch it on YouTube", shown["video"]["url"])),
                *_paragraphs(episode.summary),
                (
                    server_copy.p(
                        "About: ",
                        (
                            server_copy.link(about["title"], about["path"])
                            if about["path"]
                            else about["title"]
                        ),
                    )
                    if about is not None
                    else ""
                ),
                server_copy.p(server_copy.link("All the episodes", service.EPISODES)),
            ),
            data=(video,),
            image=picture["url"] if picture is not None else None,
            kind="video.other",
            published=episode.published_at,
            modified=episode.updated_at,
        )

    async def _list(self, db: AsyncSession, site: server_copy.Identity) -> server_copy.Page:
        episodes = await service.newest(db)
        items = [
            server_copy.section(
                server_copy.h2(server_copy.link(episode.title, service.path(episode))),
                _when(episode),
            )
            for episode in episodes
        ]
        return server_copy.Page(
            _titled(HEADING, site),
            _lead(site),
            [
                server_copy.h1(HEADING),
                *(items or [server_copy.p("Nothing here yet.")]),
            ],
            data=(_collection(site, episodes),),
            modified=max((episode.updated_at for episode in episodes), default=None),
        )

    async def sitemap(self, db: AsyncSession) -> Iterable[server_copy.Entry]:
        found = list(
            await db.scalars(
                select(Episode)
                .where(lifecycle.visible(Episode))
                .order_by(Episode.date.desc(), Episode.id.desc())
            )
        )
        site = await server_copy.identity(db)
        return [
            server_copy.Entry(
                service.EPISODES,
                modified=max((episode.updated_at for episode in found), default=None),
                title=HEADING,
                description=_lead(site),
            ),
            *(
                server_copy.Entry(
                    service.path(episode), modified=episode.updated_at, title=episode.title
                )
                for episode in found
            ),
        ]


def _collection(site: server_copy.Identity, episodes: Sequence[Episode]) -> dict[str, Any]:
    return {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": HEADING,
        "url": server_copy.absolute(service.EPISODES, site.url),
        "mainEntity": {
            "@type": "ItemList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": number,
                    "url": server_copy.absolute(service.path(episode), site.url),
                    "name": episode.title,
                }
                for number, episode in enumerate(episodes, start=1)
            ],
        },
    }


PAGES: server_copy.Pages | None = EpisodePages()
