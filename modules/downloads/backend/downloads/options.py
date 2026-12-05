"""What the site's code gives downloads (hook 12, decision 0082): where a
guest's emailed key opens, `Options(path="/downloads")` by default.

The email sent with a purchase links each file to `<path>/<key>`, a small page
with Download that counts uses as the account does. downloads draws one at
`/downloads/<key>`; a site whose page is elsewhere (Vibrant Mindz's
`/marketplace/downloads`) draws its own there from `useKey`, and says so in its
`app/site/options.py`:

    from downloads.public import Options
    OPTIONS = {"downloads": Options(path="/marketplace/downloads")}
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from kernel import site_options

#: A path of the site's own: lowercase segments, no trailing slash.
PATH = re.compile(r"(/[a-z0-9]+(-[a-z0-9]+)*)+")
DEFAULT_PATH = "/downloads"


@dataclass(frozen=True)
class Options:
    """Where the page an emailed key opens is."""

    path: str = DEFAULT_PATH

    def __post_init__(self) -> None:
        if not isinstance(self.path, str) or PATH.fullmatch(self.path) is None:
            raise ValueError(
                f"downloads' path is a path of the site's own, such as /downloads: not {self.path!r}."
            )


def given() -> Options:
    """The site's options, or the defaults when it gives none."""
    found = site_options("downloads")
    return found if isinstance(found, Options) else Options()


def key_page() -> str:
    """Where an emailed key's page is: `/downloads`, or the one the site's code gives."""
    return given().path
