"""review-requests: one email asking a customer for a review, a few days after
the work is done (`dev plans/contracts/review-requests.md`, decision 0152).

Staff add a customer, or another module does through `public.ask`. It sends
nothing until the site's owner switches it on, and what came due before that is
held for staff to decide on. Everybody gets the same words and the same link;
whoever presses Stop is never asked again. It loads nothing from elsewhere, so
`CSP` is empty.
"""

from typing import Any

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
