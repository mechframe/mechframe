"""backups' emails (kernel.email, decision 0033), each a notice of the same
key: one when copying starts failing and one when it works again, to whoever
holds `backups.backup.manage`."""

from __future__ import annotations

from kernel import email

EMAILS: dict[str, email.Template] = {
    "backups.failing": email.Template(
        subject="$site_name's backups aren't working",
        text=(
            "$site_name's backups aren't working.\n\n"
            "$why\n\n"
            "The copies made before are still there. Until this is fixed, there's no new one: "
            "what's added to the site from now on would be lost with it.\n\n"
            "See what's wrong: $link\n\n"
            "You'll get one more email, when they work again.\n"
        ),
        html=(
            "<p>$site_name's backups aren't working.</p>"
            "<p>$why</p>"
            "<p>The copies made before are still there. Until this is fixed, there's no new one: "
            "what's added to the site from now on would be lost with it.</p>"
            '<p><a href="$link">See what\'s wrong</a></p>'
            "<p>You'll get one more email, when they work again.</p>"
        ),
        label="Backups stopped working",
    ),
    "backups.working": email.Template(
        subject="$site_name's backups work again",
        text="$site_name's backups work again.\n\nSee them: $link\n",
        html='<p>$site_name\'s backups work again.</p><p><a href="$link">See them</a></p>',
        label="Backups work again",
    ),
}
