"""downloads' email templates (kernel.email, decision 0033).

- `downloads.ready` goes to the buyer once a purchase is paid, and again when
  staff resend it: each file's title and the page its key opens, where
  Download makes a fresh link. It's about their own purchase, so it carries no
  unsubscribe.
- `downloads.ready_keys` is the same while the Rules keep downloads out of
  accounts (`in_account` off): it names no account's Downloads (CodeRabbit on
  #221).
"""

from kernel import email

_SUBJECT = "Your downloads are ready"
_TEXT = (
    "Thank you. Here's what you can download:\n\n"
    "$items\n\n"
    "Each link opens a page with a Download button, which says how many downloads "
    "you have left. The links are yours alone: keep this email.\n"
)
_HTML = (
    "<p>Thank you. Here's what you can download:</p>"
    '<p style="white-space: pre-line">$items</p>'
    "<p>Each link opens a page with a Download button, which says how many downloads "
    "you have left. The links are yours alone: keep this email.</p>"
)

EMAILS: dict[str, email.Template] = {
    "downloads.ready": email.Template(
        subject=_SUBJECT,
        text=(
            _TEXT + "\nWith an account at this address, you'll find them under Downloads too: "
            "$account\n"
        ),
        html=(
            _HTML + "<p>With an account at this address, you'll find them under Downloads too: "
            '<a href="$account">$account</a></p>'
        ),
        label="Download links",
    ),
    "downloads.ready_keys": email.Template(
        subject=_SUBJECT, text=_TEXT, html=_HTML, label="Download links, by email only"
    ),
}
