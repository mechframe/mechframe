"""What other modules and the site's code may use (SPEC 7), when they list
`shop` in `requires` (`dev plans/contracts/marketplace.md` §2 B, decision 0087).

A module that delivers what shop sells doesn't import shop: it hears
`shop.order.paid` and `shop.order.refunded` (`shop.events`), and staff pick
its things in a variant's Delivers because it hears them. The site's code
gives `Options` (hook 12) in its `app/site/options.py`:

    from shop.public import Options
    OPTIONS = {"shop": Options(path="/marketplace")}

and a site whose shop isn't at `/shop` answers its own pages' server copy
there, with `page(db, slug)` for a product's.
"""

from __future__ import annotations

from shop.options import Options, base
from shop.server_copy import page

__all__ = ["Options", "base", "page"]
