"""What's believed of what a look found (contract §2): a watcher that cries wolf gets
muted.

- **Twice, a minute apart,** before anything is called broken, and twice before it's
  called mended. The two needn't be the same trouble: a page that's slow, then gone, is
  broken.
- **What can't be told from here** (`sure=False`) is `unsure` until the thing has worked
  once. From then on it's a break.
- **A file that broke a page and now turns the look away** isn't known to load again, so
  the page stays broken until a look gets an answer.
- **When a certificate or a domain runs out is a date,** not a guess: once is enough.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Final, Literal

from site_watch.asking import Finding, Why
from site_watch.models import Check

#: The looks that have to agree, and how soon the next one is.
TIMES: Final = 2
AGAIN: Final = timedelta(minutes=1)
#: And how long after the first one ended another has to begin to count: somebody may press
#: Look now twice, and a site says the same answer of a form over again for half a minute
#: (`kernel.rehearsal`'s `FAILED_FOR`).
APART: Final = timedelta(seconds=45)
#: A certificate is said in the last fifth of its life, this long before its end at most,
#: and again at a tenth, this long before. Whoever renews it does so at a third.
CERTIFICATE: Final = (timedelta(days=14), timedelta(days=3))
DOMAIN: Final = (timedelta(days=21), timedelta(days=5))

#: What a look changed: it broke, it works again, or there's nothing there any more.
Change = Literal["broke", "mended", "gone"]


def certificate(since: datetime, until: datetime, now: datetime) -> Finding:
    life, left = until - since, until - now
    return _dated(until, left, min(CERTIFICATE[0], life / 5), min(CERTIFICATE[1], life / 10))


def domain(until: datetime, now: datetime) -> Finding:
    return _dated(until, until - now, *DOMAIN)


def _dated(until: datetime, left: timedelta, first: timedelta, last: timedelta) -> Finding:
    why: Why | None = None
    if left <= first:
        why = "runs_out_soon" if left <= last else "runs_out"
    return Finding(why, until=until)


def settle(check: Check, found: Finding, began: datetime, now: datetime) -> Change | None:
    """`check` made what `found` says, as far as it's believed: a look's that began then
    and has ended now. Answers what changed that somebody may want to hear."""
    check.checked_at = now
    if check.state == "broken" and found.why is None and check.detail in found.untold:
        check.doubts, check.doubt_from = 0, None
        return None
    broke = check.status, check.detail
    check.status, check.detail = found.status, found.detail
    if found.took_ms is not None:
        check.took_ms = found.took_ms
    if found.nothing:
        was = check.state
        _becomes(check, "nothing", None, now)
        check.until = None
        return "gone" if was in ("broken", "soon") else None
    if check.kind in ("certificate", "domain"):
        return _dated_settled(check, found, now)
    if found.why is None:
        check.worked = True
        if check.state == "broken":
            if _sure(check, began, now):
                _becomes(check, "good", None, now)
                return "mended"
            check.status, check.detail = broke  # still what's wrong, until that's sure
            return None
        _becomes(check, "good", None, now)
        return None
    if check.state == "broken":
        check.why, check.doubts, check.doubt_from = found.why, 0, None
        return None
    if not found.sure and not check.worked:
        _becomes(check, "unsure", found.why, now)
        return None
    if not _sure(check, began, now):
        return None
    _becomes(check, "broken", found.why, check.doubt_from or now)
    return "broke"


def _dated_settled(check: Check, found: Finding, now: datetime) -> Change | None:
    was, check.until, check.worked = check.state, found.until, True
    if found.why is None:
        _becomes(check, "good", None, now)
        return "mended" if was == "soon" else None
    _becomes(check, "soon", found.why, now)
    return None if was == "soon" else "broke"


def _sure(check: Check, began: datetime, now: datetime) -> bool:
    """Another look that says otherwise than before. True once enough of them do, each a
    while after the first: a site that's starting again fails two looks in a row."""
    if check.doubt_from is None:
        check.doubts, check.doubt_from = 1, now
    elif began - check.doubt_from >= APART:
        check.doubts += 1
    return check.doubts >= TIMES


def _becomes(check: Check, state: str, why: Why | None, since: datetime) -> None:
    if check.state != state:
        check.state, check.since = state, since
    check.why, check.doubts, check.doubt_from = why, 0, None


def in_doubt(check: Check) -> bool:
    """Whether the last look said otherwise than `state`, so the next is a minute off."""
    return check.doubts > 0
