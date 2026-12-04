"""community's email templates (kernel.email, decision 0033): its two notices,
in the site by default and mailed only as the person chose for the key, with
the kernel's footer and unsubscribe.

- `community.reply`: someone replied to your message, inline or in your thread.
- `community.mention`: someone mentioned you, once, when the message shows.
"""

from kernel import email

EMAILS: dict[str, email.Template] = {
    "community.reply": email.Template(
        subject="$name replied to you in #$channel",
        text="$name replied to you in #$channel.\n\nRead it: $link\n",
        html='<p>$name replied to you in #$channel.</p><p><a href="$link">Read the reply</a></p>',
    ),
    "community.mention": email.Template(
        subject="$name mentioned you in #$channel",
        text="$name mentioned you in #$channel.\n\nRead it: $link\n",
        html='<p>$name mentioned you in #$channel.</p><p><a href="$link">Read it</a></p>',
    ),
}
