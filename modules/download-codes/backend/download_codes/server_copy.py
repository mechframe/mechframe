"""download-codes for crawlers that run no JavaScript (kernel.server_copy, SPEC.md section
9, decision 0041): `/code` says what it's for, `noindex`, and never in the sitemap: it's
for whoever holds a card. No code reaches the server in its address, so it can't say one."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy

TITLE = "Use your download code"
LINE = "Type the code on your card, and download what comes with it. You don't need an account."


class CodePage(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        site = await server_copy.identity(db)
        return server_copy.Page(
            f"{TITLE} · {site.name}" if site.name else TITLE,
            LINE,
            server_copy.article(server_copy.h1(TITLE), server_copy.p(LINE)),
            noindex=True,
        )

    async def sitemap(self, db: AsyncSession) -> Iterable[server_copy.Entry]:
        return []


PAGES: server_copy.Pages | None = CodePage()
