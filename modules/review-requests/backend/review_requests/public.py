"""What another module may call, one that lists review-requests under
`requires.modules`: a booking that's over, an order that arrived.

    from review_requests import public as review_requests

    await review_requests.ask(
        db, source="booking", key=str(booking.id),
        name=booking.name, email=booking.email, about=booking.service, done_on=booking.day,
    )
"""

from __future__ import annotations

import re
from datetime import date

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from review_requests import service
from review_requests.models import MAX_KEY, MAX_SOURCE
from review_requests.schemas import NewReviewRequest

_SOURCE = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")


async def ask(
    db: AsyncSession,
    *,
    source: str,
    key: str,
    name: str,
    email: str,
    done_on: date,
    about: str = "",
) -> bool:
    """Adds a customer to be asked, in the caller's transaction, as staff would:
    True when one was added. The same `source` and `key` again is one request.
    Someone who can't be asked, asked lately or on the don't-ask list or with an
    address that isn't one, is False and never an error, so it can't undo what
    the caller is doing. ValueError only for a `source` that isn't a module's id
    or a `key` that's empty or too long."""
    if not _SOURCE.fullmatch(source) or len(source) > MAX_SOURCE or source == service.STAFF:
        raise ValueError(f"A request's source is the calling module's id, not {source!r}.")
    if not 0 < len(key) <= MAX_KEY:
        raise ValueError(f"A request's key is 1 to {MAX_KEY} characters.")
    try:
        body = NewReviewRequest(name=name, email=email, about=about, done_on=done_on)
    except ValidationError:
        return False
    return await service.add_for(db, source=source, key=key, body=body)
