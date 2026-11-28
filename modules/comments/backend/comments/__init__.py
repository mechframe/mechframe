"""comments: discussions under any module's live things
(`dev plans/contracts/comments.md`, decision 0069).

Anyone reads a thing's approved comments, Top or Newest; a member or a guest
writes one or replies, one level. A guest's comment, and anyone's first,
waits for staff on Comments to approve. Comments imports no module but
reactions, whose `love` is each comment's heart: it names a thing by its
content type and id, as item references do (hook 11), and asks `kernel.refs`
whether it's there, live and open. The web fills the kernel's
`content.comments` slot, which a module's public page draws with
`CommentParts`, so neither requires the other.

The browser loads nothing from another host, so `CSP` is empty.
"""

from typing import Any

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
