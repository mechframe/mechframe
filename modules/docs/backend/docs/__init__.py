"""docs: a site's guides, Markdown files kept with its code and drawn at /docs
(`dev plans/contracts/docs.md`, decision 0146).

The site's code names the folder, the menu and where a change to a guide is
suggested (`SITE_OPTIONS`, hook 12, decision 0082). The files are read and
checked once, as that value is made, so a site with a broken guide fails its
tests, never its visitors. Site search finds each guide, and its server copy
answers crawlers with the same words.

It loads nothing from elsewhere, so `CSP` is empty.
"""

from typing import Any

from docs.options import Docs

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
SITE_OPTIONS = Docs
