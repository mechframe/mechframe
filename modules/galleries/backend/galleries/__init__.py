"""galleries: photo albums by event (`dev plans/contracts/galleries.md`,
decision 0151).

An album is a title, an address under /photos, the day it happened, where, who
took the photos, a few words, and up to 500 photos in order, each an image of
the media library's (`media.public`) with a caption or none. The library keeps
every file: nothing here stores one. An album is drafted, scheduled and
published through the kernel's lifecycle, found by site search, pointed at
through `kernel.refs`, kept in versions and in the trash (hook 15), and
answered to crawlers by its server copy.

It loads nothing from elsewhere itself, so `CSP` is empty: a photo is media's
to serve.
"""

from typing import Any

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
