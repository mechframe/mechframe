"""downloads for crawlers that run no JavaScript (kernel.server_copy, SPEC.md
section 9, decision 0041): `/downloads/<key>`, the page an emailed key opens,
says what it's for, answered `noindex`, never in the sitemap. It doesn't read
its key, as comments' landings don't: a link scanner opening one spends
nothing and learns nothing.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy

TITLE = "Your download"
LINE = "Press Download for a fresh link to the file you bought. Each one works for a few minutes."


class KeyPage(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        if "key" not in params:  # its one pattern, /downloads/:key
            return None
        site = await server_copy.identity(db)
        return server_copy.Page(
            f"{TITLE} · {site.name}",
            LINE,
            server_copy.article(server_copy.h1(TITLE), server_copy.p(LINE)),
            noindex=True,
        )

    async def sitemap(self, db: AsyncSession) -> Iterable[server_copy.Entry]:
        return []


PAGES: server_copy.Pages | None = KeyPage()
