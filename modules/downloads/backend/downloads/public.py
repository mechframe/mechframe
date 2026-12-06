"""What other modules and the site's code may use (SPEC 7), when they list
`downloads` in `requires` (`dev plans/contracts/marketplace.md` §2 C, decision 0088).

A module that sells or grants files doesn't import downloads to deliver them:
shop's variants deliver `downloads.file` and downloads hears `shop.order.paid`.
The site's code gives `Options` (hook 12) in its `app/site/options.py`, when
its emailed keys' page isn't at `/downloads`:

    from downloads.public import Options
    OPTIONS = {"downloads": Options(path="/marketplace/downloads")}
"""

from __future__ import annotations

from downloads.options import Options, key_page

__all__ = ["Options", "key_page"]
