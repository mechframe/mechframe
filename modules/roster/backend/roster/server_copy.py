"""roster: its public pages, readable by crawlers that run no JavaScript
(kernel.server_copy, SPEC.md section 9, decision 0041).

`/collective` answers the shown members, each a link with what they do, and
a `CollectionPage` JSON-LD. `/collective/<slug>` answers a shown member: their
name, what they do, their disciplines, their bio, their links, each tab's
things as links, their photo as `og:image`, and a `ProfilePage` JSON-LD
whose `mainEntity` is a `Person`; a slug a member left is a move. The words
are the API's own (`service`), so the two never say different things.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy, settings
from roster import service
from roster.models import Profile
from roster.schemas import Settings

#: A description's most characters, as search results show them.
MAX_DESCRIPTION = 160


def _excerpt(words: str) -> str:
    flat = " ".join(words.split())
    if len(flat) <= MAX_DESCRIPTION:
        return flat
    cut = flat[: MAX_DESCRIPTION - 1]
    # At a word's end when there is one; an unbroken run is cut where it is (portfolio's).
    kept = cut.rsplit(" ", 1)[0] if " " in cut else cut
    return f"{kept}…"


def _paragraphs(words: str) -> list[server_copy.Html]:
    return [server_copy.p(each.strip()) for each in words.split("\n\n") if each.strip()]


async def _settings(db: AsyncSession) -> Settings:
    found = await settings.for_module(db, "roster")
    return found if isinstance(found, Settings) else Settings()


class Collective(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        site = await server_copy.identity(db)
        options = await _settings(db)
        slug = params.get("slug")
        if slug is None:
            return await self._list(db, site, options)
        found = await service.shown_at(db, slug)
        if found is None:
            return None
        if not isinstance(found, Profile):
            return server_copy.Moved(await service.moved_to(db, found))
        return await self._member(db, site, options, found)

    async def _member(
        self,
        db: AsyncSession,
        site: server_copy.Identity,
        options: Settings,
        profile: Profile,
    ) -> server_copy.Page:
        shown = await service.member(db, profile, options.tab_names)
        url = server_copy.absolute(service.path(profile), site.url)
        photo = shown["photo"]
        person: dict[str, Any] = {"@type": "Person", "name": profile.name, "url": url}
        if profile.line:
            person["description"] = profile.line
        if photo is not None:
            person["image"] = server_copy.absolute(photo["url"], site.url)
        if shown["links"]:
            person["sameAs"] = [each["url"] for each in shown["links"]]
        if site.name:
            # The site as it says it is (a MusicGroup, say); a person's site is no one's group.
            group = site.kind if site.kind != "Person" else "Organization"
            person["memberOf"] = {"@type": group, "name": site.name}
        data = {
            "@context": "https://schema.org",
            "@type": "ProfilePage",
            "url": url,
            "mainEntity": person,
            "dateModified": profile.updated_at.isoformat(),
        }
        disciplines = ", ".join(each["label"] for each in shown["disciplines"])
        description = (
            _excerpt(profile.bio) if profile.bio else profile.line or f"{profile.name}'s page."
        )
        heading = options.title
        tabs = [
            server_copy.section(
                server_copy.h2(tab["label"]),
                server_copy.ul(
                    *(
                        (
                            server_copy.link(each["title"], each["path"])
                            if each["path"]
                            else each["title"]
                        )
                        for each in tab["items"]
                    )
                ),
            )
            for tab in shown["tabs"]
        ]
        return server_copy.Page(
            f"{profile.name} · {site.name}" if site.name else profile.name,
            description,
            server_copy.article(
                server_copy.p(server_copy.link(heading, service.COLLECTIVE)),
                server_copy.h1(profile.name),
                server_copy.p(profile.line) if profile.line else "",
                server_copy.p(disciplines) if disciplines else "",
                *_paragraphs(profile.bio),
                # Book, as the page draws it, for a visitor who runs no JavaScript (cubic on #177).
                (
                    server_copy.p(server_copy.link(f"Book {profile.name}", options.booking_link))
                    if options.booking_link
                    else ""
                ),
                (
                    server_copy.ul(
                        *(server_copy.link(each["service"], each["url"]) for each in shown["links"])
                    )
                    if shown["links"]
                    else ""
                ),
                *tabs,
            ),
            data=(data,),
            image=photo["url"] if photo is not None else None,
            kind="profile",
            modified=profile.updated_at,
        )

    async def _list(
        self, db: AsyncSession, site: server_copy.Identity, options: Settings
    ) -> server_copy.Page:
        profiles = await service.shown_profiles(db)
        cards = await service.cards(db, profiles)
        title = options.title
        description = options.lead or (
            f"The members of {site.name}." if site.name else "The members."
        )
        items = [
            server_copy.section(
                server_copy.h2(server_copy.link(card["name"], card["path"])),
                server_copy.p(card["line"]) if card["line"] else "",
            )
            for card in cards
        ]
        return server_copy.Page(
            f"{title} · {site.name}" if site.name else title,
            description,
            [
                server_copy.h1(title),
                server_copy.p(options.lead) if options.lead else "",
                *(items or [server_copy.p("Nothing here yet.")]),
            ],
            data=(_collection(site, title, cards),),
            modified=max((each.updated_at for each in profiles), default=None),
        )

    async def sitemap(self, db: AsyncSession) -> Iterable[server_copy.Entry]:
        found = list(
            await db.scalars(
                select(Profile)
                .where(Profile.shown.is_(True))
                .order_by(Profile.position, Profile.name, Profile.id)
            )
        )
        options = await _settings(db)
        return [
            server_copy.Entry(
                service.COLLECTIVE,
                modified=max((each.updated_at for each in found), default=None),
                title=options.title,
                description=options.lead or None,
            ),
            *(
                server_copy.Entry(
                    service.path(profile), modified=profile.updated_at, title=profile.name
                )
                for profile in found
            ),
        ]


def _collection(
    site: server_copy.Identity, title: str, cards: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    return {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": title,
        "url": server_copy.absolute(service.COLLECTIVE, site.url),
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
    }


PAGES: server_copy.Pages | None = Collective()
