"""comments' email templates (kernel.email, decision 0033).

- `comments.reply` is the notification of that key (kernel.notifications): a
  member's comment had a reply, mailed as they chose for the key, with the
  kernel's footer and unsubscribe.
- `comments.guest_confirm` asks a guest who ticked "Email me replies" to
  confirm their address before any reply is mailed (§8, 4). It's about their
  own request, so it carries no unsubscribe, as campaigns' confirm doesn't.
- `comments.guest_reply` is a reply mailed to a confirmed guest, with a
  one-click unsubscribe.
"""

from kernel import email

EMAILS: dict[str, email.Template] = {
    "comments.reply": email.Template(
        subject="$name replied to your comment on $title",
        text="$name replied to your comment on $title.\n\nRead it: $link\n",
        html='<p>$name replied to your comment on $title.</p><p><a href="$link">Read the reply</a></p>',
        label="Reply to a member's comment",
    ),
    "comments.guest_confirm": email.Template(
        subject="Confirm to get replies from $site_name",
        text=(
            "Someone, hopefully you, asked $site_name to email replies to their comment"
            " to this address.\n\n"
            "Confirm it: $link\n\n"
            "If it wasn't you, ignore this email and nothing more will be sent.\n"
        ),
        html=(
            "<p>Someone, hopefully you, asked $site_name to email replies to their comment"
            " to this address.</p>"
            '<p><a href="$link">Confirm your address</a></p>'
            "<p>If it wasn't you, ignore this email and nothing more will be sent.</p>"
        ),
        label="Guest's confirmation for replies",
    ),
    "comments.guest_reply": email.Template(
        subject="$name replied to your comment on $title",
        text=(
            "$name replied to your comment on $title.\n\nRead it: $link\n\n"
            "Stop these emails: $unsubscribe\n"
        ),
        html=(
            "<p>$name replied to your comment on $title.</p>"
            '<p><a href="$link">Read the reply</a></p>'
            '<p><a href="$unsubscribe">Stop these emails</a></p>'
        ),
        label="Reply to a guest's comment",
    ),
}
