"""campaigns: its email template (kernel.email, decision 0033).

`campaigns.confirm` asks a new sign-up to confirm (double opt-in, §8, 2):
nobody is mailed the news until they click its link. It's a message about
their own request, so it carries no unsubscribe: an address that never
confirms gets nothing more, and its row goes after 30 days. The newsletter
itself is rendered by `render.py` and queued through `email.queue_message`, as
`campaigns.newsletter`, and a test to oneself as `campaigns.newsletter_test`.

The form answers every sign-up alike, so nobody can ask it who's on the list.
`EMAIL_SKIPS` is why one was sent no confirmation, in the words staff read in
the site's email log (the kernel's hook 14, decision 0128).

A newsletter's copies wait in the site's mail queue, longer while the mail
provider is down. `EMAIL_CHECKS` is asked just before each one goes (decision
0159), so nobody who left in the meantime gets it.
"""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from campaigns.models import SetAside, Subscriber
from kernel import email

#: How long a sign-up waits for its link to be clicked; then its row goes.
CONFIRM_WITHIN = timedelta(days=30)

EMAILS: dict[str, email.Template] = {
    "campaigns.confirm": email.Template(
        subject="Confirm your subscription to $site_name",
        text=(
            "Someone, hopefully you, asked for news from $site_name at this address.\n\n"
            "Confirm it: $link\n\n"
            "If it wasn't you, ignore this email and nothing more will be sent.\n"
        ),
        html=(
            "<p>Someone, hopefully you, asked for news from $site_name at this address.</p>"
            '<p><a href="$link">Confirm your subscription</a></p>'
            "<p>If it wasn't you, ignore this email and nothing more will be sent.</p>"
        ),
        label="Newsletter confirmation",
        lasts=CONFIRM_WITHIN,
    ),
}

EMAIL_SKIPS: dict[str, str] = {
    "already_on_list": "This address is already on the newsletter's list.",
    "unsubscribed": "This address unsubscribed from the newsletter, or was taken off its list.",
    "set_aside": "An earlier email to this address bounced or was marked as spam.",
    "asked_again": "It asked again within 10 minutes of its last confirmation.",
    "bot_check": "The bot check held this sign-up.",
}


async def still_wanted(db: AsyncSession, message: email.Message) -> str | None:
    """Whether a queued copy's address is still on the list, as the send run asked
    when it queued it."""
    address = message.to.strip().lower()
    why = await db.scalar(select(SetAside.why).where(SetAside.email_normal == address))
    if why is not None:
        return "unsubscribed" if why == "unsubscribed" else "set_aside"
    status = await db.scalar(select(Subscriber.status).where(Subscriber.email_normal == address))
    return None if status == "subscribed" else "unsubscribed"


EMAIL_CHECKS: dict[str, email.Check] = {"campaigns.newsletter": still_wanted}
