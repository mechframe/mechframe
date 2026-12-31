"""chargebacks' email templates (kernel.email, decision 0033): one for each of its
notifications, for those who hold `chargebacks.dispute.manage`, as each chose."""

from kernel import email


def _notice(label: str) -> email.Template:
    return email.Template(
        subject="$headline",
        text="$headline.\n\n$sold\n\n$next\n\nOpen it: $link\n",
        html=(
            "<p><strong>$headline.</strong></p>"
            "<p>$sold</p><p>$next</p>"
            '<p><a href="$link">Open the chargeback</a></p>'
        ),
        label=label,
    )


EMAILS: dict[str, email.Template] = {
    "chargebacks.asked": _notice("A buyer's bank asks, for staff"),
    "chargebacks.due_soon": _notice("A bank's deadline is near, for staff"),
    "chargebacks.decided": _notice("A bank decided, for staff"),
}
