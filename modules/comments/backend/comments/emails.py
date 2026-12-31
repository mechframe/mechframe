"""comments' email templates (kernel.email, decision 0033).

- `comments.reply` is the notification of that key (kernel.notifications): a
  member's comment had a reply, mailed as they chose for the key, with the
  kernel's footer and unsubscribe.
- `comments.guest_confirm` asks a guest who ticked "Email me replies" to
  confirm their address before any reply is mailed (§8, 4). It's about their
  own request, so it carries no unsubscribe, as campaigns' confirm doesn't.
- `comments.guest_reply` is a reply mailed to a confirmed guest, with a
  one-click unsubscribe. `EMAIL_CHECKS` asks once more just before one goes
  (decision 0159): a guest who stopped them while it waited doesn't get it.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from comments.models import Comment, Guest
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

#: Why a reply wasn't mailed after all, in the words of the site's email log.
EMAIL_SKIPS: dict[str, str] = {"stopped": "They stopped emails about replies."}


async def still_wanted(db: AsyncSession, message: email.Message) -> str | None:
    """Whether the guest still takes replies by email, on any of their comments."""
    takes = await db.scalar(
        select(Comment.id)
        .join(Guest, Comment.guest_id == Guest.id)
        .where(Guest.email_normal == message.to.strip().lower(), Comment.email_replies)
        .limit(1)
    )
    return "stopped" if takes is None else None


EMAIL_CHECKS: dict[str, email.Check] = {"comments.guest_reply": still_wanted}
