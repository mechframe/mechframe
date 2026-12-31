"""What other modules and the site's code may use (SPEC 7), when they list
`downloads` in `requires` (`dev plans/contracts/marketplace.md` §2 C, decision 0088).

A module that sells files doesn't import downloads to deliver them: shop's
variants deliver `downloads.file` and downloads hears `shop.order.paid`.

A module that hands files out without selling them does (decision 0163). It
names each giving by a source of its own, and downloads keeps the rest, as it
does for a purchase: uses, the account's list, staff's, the erasure.

    from downloads import public as downloads

    source = f"download-codes.claim:{claim.id}"
    await downloads.give(db, source, files, uses=5, name="Tour CD")
    await downloads.given(db, source)            # each file, and what's left
    await downloads.link(db, source, file_id)    # one use spent: {url, expires_at, uses_left}
    await downloads.allow_more(db, source, 5)    # five more of each
    await downloads.own(db, source, user.id)     # a guest's, now an account's

None commits. `link` raises `downloads.used_up`, `downloads.revoked` and
`downloads.storage_off`, in words for whoever asked.

The site's code gives `Options` (hook 12) in its `app/site/options.py`, when
its emailed keys' page isn't at `/downloads`:

    from downloads.public import Options
    OPTIONS = {"downloads": Options(path="/marketplace/downloads")}
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from downloads.options import Options, key_page
from downloads.service import TYPE as FILE
from downloads.service import allow_more, give, given, own, settings
from downloads.service import given_link as link

__all__ = [
    "FILE",
    "Options",
    "allow_more",
    "give",
    "given",
    "in_account",
    "key_page",
    "link",
    "own",
]


async def in_account(db: AsyncSession) -> bool:
    """Whether members find their downloads in their account."""
    return (await settings(db)).in_account
