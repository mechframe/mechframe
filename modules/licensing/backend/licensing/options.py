"""What the site's code gives licensing (hook 12, decision 0082): where the beat
store is, `Options(path="/beats")` by default. Stripe's return addresses
(`<path>/thanks`, `<path>/<slug>?back=<key>`) and the mailed key's page
(`<path>/files/<key>`) start there. A license's check page is always
`/license/<id>`: it's printed on agreements, so it never moves.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from kernel import site_options

#: A path of the site's own: lowercase segments, no trailing slash.
PATH = re.compile(r"(/[a-z0-9]+(-[a-z0-9]+)*)+")
DEFAULT_PATH = "/beats"


@dataclass(frozen=True)
class Options:
    """Where the site's beats are."""

    path: str = DEFAULT_PATH

    def __post_init__(self) -> None:
        if not isinstance(self.path, str) or PATH.fullmatch(self.path) is None:
            raise ValueError(
                f"licensing's path is a path of the site's own, such as /beats: not {self.path!r}."
            )


def base() -> str:
    """The beat store's path: `/beats`, or the one the site's code gives."""
    found = site_options("licensing")
    return (found if isinstance(found, Options) else Options()).path
