"""downloads' email templates (kernel.email, decision 0033).

- `downloads.ready` goes to the buyer once a purchase is paid, and again when
  staff resend it: each file's title and the page its key opens, where
  Download makes a fresh link. It's about their own purchase, so it carries no
  unsubscribe.
"""

from kernel import email

EMAILS: dict[str, email.Template] = {
    "downloads.ready": email.Template(
        subject="Your downloads are ready",
        text=(
            "Thank you. Here's what you can download:\n\n"
            "$items\n\n"
            "Each link opens a page with a Download button, which says how many downloads "
            "you have left. The links are yours alone: keep this email.\n\n"
            "With an account at this address, you'll find them under Downloads too: $account\n"
        ),
        html=(
            "<p>Thank you. Here's what you can download:</p>"
            '<p style="white-space: pre-line">$items</p>'
            "<p>Each link opens a page with a Download button, which says how many downloads "
            "you have left. The links are yours alone: keep this email.</p>"
            "<p>With an account at this address, you'll find them under Downloads too: "
            '<a href="$account">$account</a></p>'
        ),
    ),
}
