"""community: live channels (`dev plans/contracts/community.md`, decision 0085).

Anyone reads the channels open to them on the site's Community page; a
signed-in member with a verified address writes, replies, starts a thread,
mentions someone, and edits their own for 15 minutes or deletes it. A channel
announces what other modules publish (`kernel.content.published`), drawn per
read through `kernel.refs`, so community imports no module. Writes go over
HTTP; the live socket (`live.py`) only tells, fanned out between processes by
Postgres `LISTEN`/`NOTIFY`. Reports and held messages go to the kernel's
moderation queue.

`SITE_OPTIONS` is `Options` (hook 12, decision 0082): the site's own words for
who talks there, given in its `app/site/options.py`.
The browser loads nothing from another host, so `CSP` is empty.
"""

from typing import Any

from community.options import Options

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
SITE_OPTIONS = Options
