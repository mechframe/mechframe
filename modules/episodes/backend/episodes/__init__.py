"""episodes: a page for each video a site puts out (`dev plans/contracts/episodes.md`,
decision 0121).

An episode is a title, an address under /episodes, a YouTube video read by
`embeds.public`, the day it came out, a summary, a picture from the media
library (`media.public`) shown before Play, and the thing it's about: another
module's, by content type and id through `kernel.refs`, so neither requires
the other. It's drafted, scheduled and published through the kernel's
lifecycle, found by site search, pointed at in its turn, and answered to
crawlers by its server copy.

`SITE_OPTIONS` is `Options` (hook 12, decision 0082): the types an episode may
be about. It loads nothing from elsewhere itself, so `CSP` is empty: a picture
is media's to serve, and YouTube's player embeds', which waits for a press on
every page.
"""

from typing import Any

from episodes.options import Options

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
SITE_OPTIONS = Options
