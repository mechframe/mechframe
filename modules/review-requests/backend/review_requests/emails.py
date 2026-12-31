"""review-requests: its emails (kernel.email, decisions 0033 and 0128).

They're rendered by `render.py`, since the words are the owner's own setting,
and queued as `review-requests.review_request`, `.review_reminder` and
`.review_request_test`. So there's no template to give here, only why one
wasn't sent, in the words staff read in the site's email log.
"""

from kernel import email

ASK = "review-requests.review_request"
REMINDER = "review-requests.review_reminder"
TEST = "review-requests.review_request_test"

EMAILS: dict[str, email.Template] = {}

EMAIL_SKIPS: dict[str, str] = {
    "stopped": "This address is on the don't-ask list.",
    "asked_lately": "They were asked less than 180 days ago.",
}
