"""The kernel's own mails, as templates a site can reword (decision 0033).

`create_app` declares `TEMPLATES` under the owner `kernel`, as it declares a
module's `EMAILS`, so `create_app(emails={"kernel.sign_in_code": ...})`
rewords one, using only the placeholders it has here. The wording is what
K2's routes said before it moved here (`kernel/tests/auth/test_mail_wording.py`
holds it to that). A link that carries a token arrives whole, as `$link` or
`$undo_link`, so a rewording can't break it; `$site_url/sign-in` is the
sign-in page. Dates stay English (`when`), as does the name a new device
gets when its browser can't be named.

Each route keeps its own builder (`codes._message` and the rest), which
calls `rendered` with its values and hands the `Mail` to `queue`. A template's
`label` is what staff know the mail by, and its `lasts` how long its code or
link works, as its route's own lifetime says (`test_mail_wording.py` holds the
two together; decision 0128).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from kernel.email import Template, queue_message, render


def when(at: datetime) -> str:
    """`March 5, 2026 at 09:07 UTC`: US order (decision 0107)."""
    return f"{at:%B} {at.day}, {at.year} at {at:%H:%M} UTC"


class Mail(tuple[str, str, str | None]):
    """A mail as a route's builder hands it to `queue`: subject, text, and the
    HTML a site's rewording may add (the kernel's own wording has none), with
    the template it's from as its `kind`."""

    kind: str

    def __new__(cls, kind: str, subject: str, text: str, html: str | None) -> Mail:
        made = super().__new__(cls, (subject, text, html))
        made.kind = kind
        return made


def rendered(name: str, **context: str | int) -> Mail:
    """The subject, text and HTML of the kernel's template `name` with
    `context`. The HTML is None unless a site's rewording gives one."""
    message = render(name, context)
    return Mail(name, message.subject, message.text, message.html)


async def queue(db: AsyncSession, to: str, mail: Mail) -> None:
    """Queues `mail` for `to` in the caller's transaction, as its own kind."""
    subject, text, html = mail
    await queue_message(db, to, subject, text, html, kind=mail.kind)


#: What a confirming email says when its link signs its reader up for the news too.
_NEWS = "Confirming also signs you up for our news. You can stop it from any email."


def _undo(what: str) -> str:
    """The lines an "added" mail ends with: the undo link, and the reset."""
    return (
        f"If it wasn't, someone else has your password. Open this link within "
        f"$days days to remove the {what} and sign every device out:\n\n"
        "$undo_link\n\n"
        "Then reset your password at $site_url/sign-in.\n"
    )


def _undone(what: str, label: str) -> Template:
    return Template(
        f"A {what} was removed from your $site_name account",
        f"The link in our email was used: the {what} it was sent for is no longer on your "
        "$site_name account, and every device was signed out.\n\n"
        "Whoever added it knows your password. If you haven't yet, reset your password now "
        "at $site_url/sign-in.\n",
        label=label,
    )


_DAY = timedelta(days=1)
_WEEK = timedelta(days=7)


TEMPLATES: dict[str, Template] = {
    "kernel.sign_in_code": Template(
        "Your $site_name sign-in code",
        "Your code to sign in to $site_name is $code\n\n"
        "Or open this link to sign in on this device:\n\n"
        "$link\n\n"
        "The code and the link work once, within $minutes minutes.\n\n"
        "If you didn't ask to sign in, ignore this message: nobody can use it "
        "without reading your email.\n",
        label="Sign-in code",
        lasts=timedelta(minutes=10),
    ),
    "kernel.verify_email": Template(
        "Confirm your email for $site_name",
        "Welcome to $site_name. Confirm this is your address by opening this link "
        "within $hours hours:\n\n"
        "$link\n\n"
        "If you didn't make an account, ignore this message: nothing more will be sent.\n",
        label="Sign-up confirmation",
        lasts=_DAY,
    ),
    # The same two for someone who ticked the news box (decision 0104). Someone else may have
    # ticked it for them, so the email whose link signs them up says that it does.
    "kernel.verify_email_news": Template(
        "Confirm your email for $site_name",
        "Welcome to $site_name. Confirm this is your address by opening this link "
        "within $hours hours:\n\n"
        "$link\n\n"
        f"{_NEWS}\n\n"
        "If you didn't make an account, ignore this message: nothing more will be sent.\n",
        label="Sign-up confirmation, with the news",
        lasts=_DAY,
    ),
    "kernel.verify_email_again": Template(
        "Confirm your email for $site_name",
        "Here is a new link to confirm this is your $site_name address. "
        "Open it within $hours hours:\n\n"
        "$link\n\n"
        "Any earlier link no longer works.\n",
        label="Sign-up confirmation, sent again",
        lasts=_DAY,
    ),
    "kernel.verify_email_again_news": Template(
        "Confirm your email for $site_name",
        "Here is a new link to confirm this is your $site_name address. "
        "Open it within $hours hours:\n\n"
        "$link\n\n"
        f"{_NEWS}\n\n"
        "Any earlier link no longer works.\n",
        label="Sign-up confirmation with the news, sent again",
        lasts=_DAY,
    ),
    "kernel.sign_up_exists": Template(
        "Sign-up attempt on $site_name",
        "Someone tried to make a $site_name account with this address, which "
        "already has one, so no new account was made.\n\n"
        "If it was you, sign in at $site_url/sign-in instead, where you can also "
        "reset your password if you've forgotten it.\n\n"
        "If it wasn't you, there's nothing to do.\n",
        label="Sign-up with an address that has an account",
    ),
    "kernel.invite": Template(
        "You're invited to join $site_name",
        "$sender has invited you to join $site_name. Your role there will be $role.\n\n"
        "To accept, open this link within $days days and choose a password:\n\n"
        "$link\n\n"
        "The link works once and is for this address only.\n\n"
        "If you weren't expecting this, ignore this message: nothing is made until you "
        "accept.\n",
        label="Invite",
        lasts=_WEEK,
    ),
    "kernel.second_factor_reminder": Template(
        "Set up a second factor for your $site_name account",
        "Your $site_name account has a role on the staff, and the site's admin opens only "
        "to accounts with a second factor: a passkey, or an authenticator app.\n\n"
        "Sign in here and the page walks you through adding one:\n\n"
        "$site_url/account?needs=second-factor\n\n"
        "If you haven't confirmed your email yet, do that first, from the same page.\n\n"
        "Someone who looks after the site's accounts asked us to send this. If you weren't "
        "expecting it, ignore this message: your account stays as it is.\n",
        label="Reminder to set up a second factor",
    ),
    "kernel.password_reset": Template(
        "Reset your $site_name password",
        "Someone asked to reset the password of your $site_name account. "
        "To choose a new one, open this link within $minutes minutes:\n\n"
        "$link\n\n"
        "The link works once. Resetting signs out every device.\n\n"
        "If you didn't ask, ignore this message: your password stays as it is.\n",
        label="Password reset link",
        lasts=timedelta(minutes=30),
    ),
    "kernel.password_was_reset": Template(
        "Your $site_name password was reset",
        "The password of your $site_name account was reset on $when, "
        "and every device was signed out.\n\n"
        "If that was you, there's nothing to do.\n\n"
        "If it wasn't, someone can read your email: secure your mailbox first, "
        "then reset your password again at $site_url/sign-in.\n",
        label="Password was reset",
    ),
    "kernel.password_changed": Template(
        "Your $site_name password was changed",
        "The password of your $site_name account was changed on $when, and "
        "every other device was signed out.\n\n"
        "If that was you, there's nothing to do.\n\n"
        "If it wasn't, reset your password now at $site_url/sign-in: that signs every "
        "device out, this one too.\n",
        label="Password changed",
    ),
    "kernel.new_sign_in": Template(
        "New sign-in to $site_name",
        "Someone signed in to your $site_name account from a new device "
        "($device) on $when.\n\n"
        "If that was you, there's nothing to do.\n\n"
        "If it wasn't, reset your password from the sign-in page, "
        "$site_url/sign-in: that signs every device out.\n",
        label="New sign-in",
    ),
    "kernel.email_change_confirm": Template(
        "Confirm your new email for $site_name",
        "Someone asked to move a $site_name account to this address. "
        "To confirm it's yours, open this link within 24 hours:\n\n"
        "$link\n\n"
        "Until then the account keeps its old address. "
        "If you didn't ask, ignore this message: nothing changes.\n",
        label="New address to confirm",
        lasts=_DAY,
    ),
    "kernel.email_change_taken": Template(
        "Email change attempt on $site_name",
        "Someone asked to move another $site_name account to this address, "
        "which already has an account, so nothing was changed.\n\n"
        "If it wasn't you, there's nothing to do.\n",
        label="Address change to one that has an account",
    ),
    "kernel.email_change_undo": Template(
        "Your $site_name email was changed",
        "The email address of your $site_name account was changed to another "
        "one. If that was you, there's nothing to do.\n\n"
        "If it wasn't, open this link within $days days to put this address back "
        "and sign every device out:\n\n"
        "$link\n\n"
        "Then reset your password at $site_url/sign-in.\n",
        label="Address changed",
        lasts=_WEEK,
    ),
    "kernel.email_restored": Template(
        "Your $site_name email was restored",
        "The email of your $site_name account is this address again, and "
        "every device was signed out.\n\n"
        "If someone else had changed it, reset your password now at $site_url/sign-in.\n",
        label="Address put back",
    ),
    "kernel.passkey_added": Template(
        "A passkey was added to your $site_name account",
        "A passkey was added to your $site_name account on $when. It can sign "
        "in on its own.\n\n"
        "If that was you, there's nothing to do.\n\n" + _undo("passkey"),
        label="Passkey added",
        lasts=_WEEK,
    ),
    "kernel.passkey_removed": Template(
        "A passkey was removed from your $site_name account",
        "A passkey was removed from your $site_name account on $when, and "
        "every other device was signed out.\n\n"
        "If that was you, there's nothing to do.\n\n"
        "If it wasn't, reset your password now at $site_url/sign-in: that signs every device "
        "out, this one too.\n",
        label="Passkey removed",
    ),
    "kernel.passkey_undone": _undone("passkey", "Passkey taken off by the link in its email"),
    "kernel.totp_added": Template(
        "Two-step sign-in is on for your $site_name account",
        "An authenticator app was added to your $site_name account on $when, "
        "so signing in now asks for one of its codes too.\n\n"
        "If that was you, there's nothing to do. Keep your recovery codes somewhere safe.\n\n"
        + _undo("authenticator app"),
        label="Two-step sign-in turned on",
        lasts=_WEEK,
    ),
    "kernel.totp_removed": Template(
        "Two-step sign-in is off for your $site_name account",
        "The authenticator app was removed from your $site_name account on "
        "$when, and every other device was signed out. Signing in now needs only "
        "your password.\n\n"
        "If that was you, there's nothing to do.\n\n"
        "If it wasn't, reset your password now at $site_url/sign-in: that signs every "
        "device out, this one too. Then turn two-step sign-in on again.\n",
        label="Two-step sign-in turned off",
    ),
    "kernel.totp_undone": _undone(
        "authenticator app", "Two-step sign-in taken off by the link in its email"
    ),
    "kernel.recovery_codes_replaced": Template(
        "New recovery codes for your $site_name account",
        "New recovery codes were made for your $site_name account on $when, "
        "and the old ones no longer work.\n\n"
        "If that was you, keep the new ones somewhere safe.\n\n"
        "If it wasn't, someone is signed in to your account: reset your password now at "
        "$site_url/sign-in, which signs every device out, then make new codes.\n",
        label="New recovery codes",
    ),
    "kernel.data_export_ready": Template(
        "Your $site_name data is ready",
        "The copy of your data you asked for on $site_name is ready. Sign in, then "
        "open this link to download it:\n\n"
        "$link\n\n"
        "It works until $until; then the copy is deleted.\n\n"
        "If you didn't ask for it, someone is signed in to your account: reset your "
        "password now at $site_url/sign-in, which signs every device out.\n",
        label="Copy of their data is ready",
        lasts=_WEEK,
    ),
    "kernel.identity_linked": Template(
        "$provider was linked to your $site_name account",
        "$provider was linked to your $site_name account on $when, so it can sign you in "
        "on its own.\n\n"
        "If that was you, there's nothing to do.\n\n"
        "If it wasn't, someone controls a $provider account with your address: unlink it on "
        "your account page, $site_url/account, and reset your password at $site_url/sign-in.\n",
        label="Outside sign-in connected",
    ),
    "kernel.identity_unlinked": Template(
        "$provider was unlinked from your $site_name account",
        "$provider was unlinked from your $site_name account on $when, and no longer "
        "signs you in.\n\n"
        "If that was you, there's nothing to do.\n\n"
        "If it wasn't, someone is signed in to your account: reset your password now at "
        "$site_url/sign-in, which signs every device out.\n",
        label="Outside sign-in disconnected",
    ),
    "kernel.data_export_failed": Template(
        "We couldn't make your $site_name data",
        "We couldn't make the copy of your data you asked for on $site_name. "
        "Ask again on your account page, $site_url/account, in an hour; if it fails "
        "again, tell the site's team.\n",
        label="Copy of their data failed",
    ),
    # Deleting an account (14.7; decision 0096).
    "kernel.deletion_scheduled": Template(
        "Your $site_name account will be deleted",
        "You asked to delete your $site_name account. It will be deleted on $when, and "
        "every device has been signed out.\n\n"
        "To keep your account, sign in before then at $site_url/sign-in: signing in "
        "cancels the deletion.\n\n"
        "Signing in cancels it, so if you want a copy of your data first, sign in, ask for "
        "the copy on your account page, and ask to delete your account again once it has "
        "arrived.\n\n"
        "If you didn't ask, sign in now to keep your account, then change your password: "
        "someone else may know it.\n",
        label="Account deletion asked for",
    ),
    "kernel.deletion_cancelled": Template(
        "Your $site_name account is no longer being deleted",
        "Someone signed in to your $site_name account on $when, so the deletion you asked "
        "for is cancelled and the account stays.\n\n"
        "If that was you, there's nothing to do. To delete your account after all, ask again "
        "on your account page.\n\n"
        "If it wasn't you, reset your password now at $site_url/sign-in: that signs every "
        "device out.\n",
        label="Account deletion cancelled",
    ),
    "kernel.account_deleted": Template(
        "Your $site_name account has been deleted",
        "Your $site_name account has been deleted, as you asked $days days ago, and what the "
        "site held about you has been removed or made anonymous.\n\n"
        "This is the last message about it. The address is free again: if the site takes new "
        "accounts, you can make one with it at $site_url/sign-up.\n",
        label="Account deleted",
    ),
}
