"""What other modules and the site's code may use (SPEC 7), when they list
`licensing` in `requires` (`dev plans/contracts/licensing.md` §2, decision 0118).

Another module hears licensing's events (`licensing.events`) and points at a
beat through `kernel.refs` (`licensing.work`); it needs nothing from here. The
site's code gives `Options` (hook 12) in its `app/site/options.py`:

    from licensing.public import Options
    OPTIONS = {"licensing": Options(path="/music/beats")}

and a site whose store isn't at `/beats` answers its own pages' server copy
there, with `page(db, slug)` for a beat's, `listing(db)` for the store's and
`beats(db)` for its sitemap.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from licensing import service
from licensing.options import Options, base
from licensing.server_copy import listing, page

__all__ = ["Options", "base", "beats", "listing", "page"]


async def beats(db: AsyncSession) -> list[dict[str, Any]]:
    """Every beat for sale, newest first: `{slug, title, path, updated_at}`,
    `updated_at` a `datetime`."""
    return await service.live_beats(db)
