"""Which copies stay (`dev plans/contracts/backups.md` §2): the newest of each
of the last days that have one, of each of the last weeks, and of each of the
last months. Days, weeks and months with no copy don't count, so a site whose
copying stopped keeps the ones it has instead of watching them age out.

And every copy for two days, whatever else there is: one asked for in the
afternoon, because something went wrong at noon, mustn't cost the night's copy
from before it."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

#: How long every copy stays.
RECENT = timedelta(days=2)


def kept(
    copies: Iterable[tuple[uuid.UUID, datetime]],
    *,
    now: datetime,
    daily: int,
    weekly: int,
    monthly: int,
) -> dict[uuid.UUID, tuple[str, ...]]:
    """Each copy that stays, and as what: `daily`, `weekly`, `monthly`, or
    `recent` where it's none of them."""
    rules = (
        ("daily", daily, "%Y-%m-%d"),
        ("weekly", weekly, "%G-%V"),  # the ISO week, and the year it's in
        ("monthly", monthly, "%Y-%m"),
    )
    seen: dict[str, set[str]] = {name: set() for name, _, _ in rules}
    found: dict[uuid.UUID, tuple[str, ...]] = {}
    for ident, at in sorted(copies, key=lambda each: each[1], reverse=True):
        why = []
        for name, most, form in rules:
            when = at.astimezone(UTC).strftime(form)
            if when not in seen[name] and len(seen[name]) < most:
                seen[name].add(when)
                why.append(name)
        if why:
            found[ident] = tuple(why)
        elif at > now - RECENT:
            found[ident] = ("recent",)
    return found
