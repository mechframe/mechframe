"""review-requests: its emails (kernel.email, decisions 0033 and 0128).

They're rendered by `render.py`, since the words are the owner's own setting,
and queued as `review-requests.review_request`, `.review_reminder` and
`.review_request_test`. So there's no template to give here, only why one
wasn't sent, in the words staff read in the site's email log, and what's asked
just before one already queued goes (`EMAIL_CHECKS`, decision 0159): whether
the person has pressed Stop since, or the site's owner has switched this off.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import email
from review_requests import service

ASK = "review-requests.review_request"
REMINDER = "review-requests.review_reminder"
TEST = "review-requests.review_request_test"

EMAILS: dict[str, email.Template] = {}

#: The switch went off while the email waited in the mail queue.
SWITCHED_OFF = "switched_off"

EMAIL_SKIPS: dict[str, str] = {
    "stopped": "This address is on the don't-ask list.",
    "asked_lately": "They were asked less than 180 days ago.",
    SWITCHED_OFF: "Review requests were switched off before it went.",
}


async def still_wanted(db: AsyncSession, message: email.Message) -> str | None:
    if await service.is_stopped(db, message.to):
        return "stopped"
    return None if (await service.current(db)).on else SWITCHED_OFF


EMAIL_CHECKS: dict[str, email.Check] = {ASK: still_wanted, REMINDER: still_wanted}
