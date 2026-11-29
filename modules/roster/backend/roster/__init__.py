"""roster: a page per member of a collective, band or team
(`dev plans/contracts/roster.md`).

A profile is a name, an address under /collective, what the member does,
their disciplines (the kernel's `roster_discipline` terms, hook 2), a bio, a
badge, a photo from the media library (`media.public`), their links and their
work: other modules' things as item references (hook 11), shown while live.
Staff holding `roster.profile.manage` add, order, show, link and delete every
profile; a member holding `roster.profile.edit` edits their own (decision
0076). Shown profiles are found by site search, pointed at through
`kernel.refs`, and answered to crawlers by their server copy. It loads nothing
from elsewhere itself, so `CSP` is empty: a photo is media's to serve.
"""

from typing import Any

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
