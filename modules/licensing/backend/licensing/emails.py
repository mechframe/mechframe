"""licensing's email templates (kernel.email, decision 0033).

- `licensing.ready` goes to the buyer once a license is issued, and again when
  staff resend it: the page its key opens, with the files and the agreement.
  An email carries no attachment, so the agreement is there as a PDF. It's
  about their own purchase, so it carries no unsubscribe.
- `licensing.sold_already` tells a buyer who paid for an exclusive someone else
  had first that the whole payment is on its way back.
- `licensing.license_issued` and `licensing.request_received` are the
  notifications of those keys, for staff, as each chose. `$about` and `$who`
  are the beat and the name cut short, so a subject always fits.

`label` is what staff know each by in a site's email log (decision 0128).
"""

from kernel import email

EMAILS: dict[str, email.Template] = {
    "licensing.ready": email.Template(
        subject="Your license for $beat",
        text=(
            "Thank you. Your $tier license for $beat is ready.\n\n"
            "Your files and your agreement: $link\n\n"
            "License $license. Anyone can check it at $check\n\n"
            "The first link is yours alone: keep this email.\n"
        ),
        html=(
            "<p>Thank you. Your $tier license for <strong>$beat</strong> is ready.</p>"
            '<p><a href="$link">Your files and your agreement</a></p>'
            '<p>License $license. Anyone can <a href="$check">check it</a>.</p>'
            "<p>The first link is yours alone: keep this email.</p>"
        ),
        label="License ready",
    ),
    "licensing.sold_already": email.Template(
        subject="Your payment for $beat is being refunded",
        text=(
            "Someone else's payment for the exclusive license for $beat reached us before "
            "yours, so we can't sell it to you. We've refunded your payment of $price in "
            "full. Your bank may take a few days to show it.\n"
        ),
        html=(
            "<p>Someone else's payment for the exclusive license for <strong>$beat</strong> "
            "reached us before yours, so we can't sell it to you.</p>"
            "<p>We've refunded your payment of $price in full. Your bank may take a few days to "
            "show it.</p>"
        ),
        label="Refund: sold to someone else first",
    ),
    "licensing.license_issued": email.Template(
        subject="$about: a $tier license was sold",
        text="$buyer bought a $tier license for $beat: $price.\n\nLicense $license\n",
        html="<p>$buyer bought a $tier license for <strong>$beat</strong>: $price.</p>"
        "<p>License $license</p>",
        label="License sold, for staff",
    ),
    "licensing.request_received": email.Template(
        subject="$who asks for a license: $about",
        text=(
            "$name ($email) asks for a license for $beat.\n\n"
            "For: $use\nCompany: $company\nProject: $project\nBudget: $budget\n\n$message\n\n"
            "Answer them at $email.\n"
        ),
        html=(
            "<p>$name ($email) asks for a license for <strong>$beat</strong>.</p>"
            "<p>For: $use<br>Company: $company<br>Project: $project<br>Budget: $budget</p>"
            '<p style="white-space: pre-line">$message</p><p>Answer them at $email.</p>'
        ),
        label="License request, for staff",
    ),
}
