"""site-watch's email templates (kernel.email, decision 0033), for those who hold
`site-watch.site.manage`, as each chose."""

from kernel import email

EMAILS: dict[str, email.Template] = {
    "site-watch.broke": email.Template(
        subject="$headline",
        text=(
            "$what\n\nWhat to do: $fix\n\nThe site: $address\n" "How it stands: $link\n\n$last\n"
        ),
        html=(
            "<p><strong>$what</strong></p><p>What to do: $fix</p>"
            '<p>The site: <a href="$address">$address</a></p>'
            '<p><a href="$link">See how it stands</a></p><p>$last</p>'
        ),
        label="A watched site broke, for staff",
    ),
    "site-watch.mended": email.Template(
        subject="$headline",
        text="$what\n\n$rest\n\nThe site: $address\nHow it stands: $link\n",
        html=(
            "<p>$what</p><p>$rest</p>"
            '<p>The site: <a href="$address">$address</a></p>'
            '<p><a href="$link">See how it stands</a></p>'
        ),
        label="A watched site works again, for staff",
    ),
}
