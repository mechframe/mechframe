"""What the site's code gives shop (hook 12, decision 0082): where its pages
are, `Options(path="/shop")` by default (Vibrant Mindz's `"/marketplace"`).

Every address shop makes starts there: a product's page (`<path>/product/<slug>`),
search's links, the receipt's, and Stripe's return addresses
(`<path>/thanks?order=<key>` and `<path>/cart`). A site whose shop isn't at
`/shop` draws its pages there itself; shop's server copy at `/shop` moves there,
and shop gives the sitemap nothing: the site's own server copy lists those
pages (with `shop.public.page(db, slug)` for each product's).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from kernel import site_options

#: A path of the site's own: lowercase segments, no trailing slash.
PATH = re.compile(r"(/[a-z0-9]+(-[a-z0-9]+)*)+")
DEFAULT_PATH = "/shop"


@dataclass(frozen=True)
class Options:
    """Where the site's shop pages are."""

    path: str = DEFAULT_PATH

    def __post_init__(self) -> None:
        if not isinstance(self.path, str) or PATH.fullmatch(self.path) is None:
            raise ValueError(
                f"shop's path is a path of the site's own, such as /shop: not {self.path!r}."
            )


def given() -> Options:
    """The site's options, or the defaults when it gives none."""
    found = site_options("shop")
    return found if isinstance(found, Options) else Options()


def base() -> str:
    """The shop's path on the site: `/shop`, or the one the site's code gives."""
    return given().path
