"""docs: its public pages, readable by crawlers that run no JavaScript
(kernel.server_copy, SPEC.md section 9, decision 0041).

`/docs/<guide>` answers the guide's words in the page's order, with every tab
of a choice under its name, and a `TechArticle` JSON-LD. An address that moved
is a 301 to the one it has now; `/docs` with no `index.md` is a 302, since the
first guide in the menu may be another tomorrow. The words are the API's own
(`docs.guides`), so the two never say different things.
"""

from __future__ import annotations

import html
from collections.abc import Iterable, Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from docs import options, service
from docs.guides import ROOT
from docs.schemas import (
    Guide,
    GuideCode,
    GuideHeading,
    GuideNote,
    GuidePicture,
    GuideRows,
    GuideSay,
    GuideTabs,
    GuideWords,
)
from kernel import server_copy


def _code(code: str) -> server_copy.Html:
    return server_copy.cleaned(f"<pre><code>{html.escape(code)}</code></pre>")


def _picture(part: GuidePicture) -> server_copy.Html:
    return server_copy.cleaned(
        f'<figure><img src="{html.escape(part.src)}" alt="{html.escape(part.alt)}" '
        f'width="{part.width}" height="{part.height}">'
        + (f"<figcaption>{html.escape(part.caption)}</figcaption>" if part.caption else "")
        + "</figure>"
    )


def _parts(parts: Iterable[Any]) -> list[server_copy.Html]:
    return [each for part in parts for each in _part(part)]


def _part(part: Any) -> list[server_copy.Html]:
    match part:
        case GuideWords():
            return [server_copy.cleaned(part.html)]
        case GuideHeading():
            return [(server_copy.h2 if part.level == 2 else server_copy.h3)(part.title, id=part.id)]
        case GuideCode():
            return [_code(part.code)]
        case GuidePicture():
            return [_picture(part)]
        case GuideSay():
            return [server_copy.p(each) for each in part.text.split("\n\n")]
        case GuideNote():
            return [server_copy.p("Careful" if part.careful else "Note"), *_parts(part.parts)]
        case GuideTabs():
            return [
                server_copy.section(server_copy.h3(tab.title), _parts(tab.parts))
                for tab in part.tabs
            ]
        case GuideRows():
            return [
                server_copy.section(server_copy.h3(row.title), server_copy.cleaned(row.html))
                for row in part.rows
            ]
        case _:  # a choice's two lists
            return [
                server_copy.section(
                    server_copy.h2(each.title, id=each.id), server_copy.cleaned(each.html)
                )
                for each in (part.yes, part.no)
            ]


def words(guide: Guide) -> server_copy.Html:
    """The guide as plain HTML."""
    standing = " · ".join(each for each in (guide.badge, guide.detail) if each)
    return server_copy.article(
        server_copy.h1(guide.title),
        server_copy.p(standing) if standing else None,
        server_copy.p(guide.summary),
        _parts(guide.parts),
        (
            server_copy.p(server_copy.link(f"Next: {guide.next.title}", guide.next.path))
            if guide.next
            else None
        ),
        (
            server_copy.p(server_copy.link("Suggest a change to this page", guide.edit))
            if guide.edit
            else None
        ),
    )


class DocsPages(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        asked = "/".join([ROOT, *(params[key] for key in ("folder", "page") if key in params)])
        found = service.find(asked)
        if found is None:
            return None
        guide = found.guide
        if guide.path != asked:
            return server_copy.Moved(guide.path, permanent=asked != ROOT)
        site = await server_copy.identity(db)
        url = server_copy.absolute(guide.path, site.url)
        changed = (await service.changes(db)).get(guide.path)
        article: dict[str, Any] = {
            "@context": "https://schema.org",
            "@type": "TechArticle",
            "headline": guide.title,
            "description": guide.summary,
            "url": url,
            "mainEntityOfPage": url,
        }
        if changed is not None:
            article["dateModified"] = changed.isoformat()
        picture = next((part for part in guide.parts if isinstance(part, GuidePicture)), None)
        return server_copy.Page(
            f"{guide.title} · {site.name}" if site.name else guide.title,
            guide.summary,
            words(guide),
            data=(article,),
            image=picture.src if picture else None,
            kind="article",
            modified=changed,
        )

    async def sitemap(self, db: AsyncSession) -> Iterable[server_copy.Entry]:
        guides = options.given().guides
        if not guides:
            return ()
        changed = await service.changes(db)
        return [
            server_copy.Entry(
                path,
                modified=changed.get(path),
                title=kept.guide.title,
                description=kept.guide.summary,
            )
            for path, kept in guides.items()
        ]


PAGES: server_copy.Pages | None = DocsPages()
