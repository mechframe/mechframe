"""review-requests: its one public page for readers that run no JavaScript
(kernel.server_copy, decision 0041).

/review-requests/stop says what its link does, `noindex`: it's a person's own
link. It never reads the token, so a mail scanner opening it changes nothing
and the copy shows nobody's address.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy
from review_requests import render

TITLE = "Stop review emails"
LINE = "Press Stop and we won't email you to ask for a review again."


class StopPage(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        if path != render.STOP_PAGE:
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


PAGES: server_copy.Pages | None = StopPage()
