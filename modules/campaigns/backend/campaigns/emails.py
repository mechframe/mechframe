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
"""

from datetime import timedelta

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
