"""my-module: its email templates (kernel.email, decision 0033).

`EMAILS` maps each template's name, `my-module.<name>` (letters, digits and
underscores after the dot), to its wording. A template is `string.Template`
text: `$name` or `${name}` for a value the sender passes, `$$` for a dollar
sign. Every template also gets `$site_name` and `$site_url`. The HTML body is
optional; values in it are escaped, and in the subject they're folded onto
one line. Send one with:

    await email.send("my-module.welcome", address, {"name": user.name})

A site rewords any template through `create_app(emails=...)`, using only the
placeholders this one uses. For example:

    EMAILS = {
        "my-module.welcome": email.Template(
            subject="Welcome to $site_name, $name",
            text="Hi $name,\n\nYou're in. Start at $site_url.\n",
            label="Welcome",
        ),
    }

`label` is what staff call it where the site's emails are listed, and `lasts`
(a timedelta) is how long a code or a link in it works, so a late one isn't
sent again: give it whenever one runs out (decision 0128). A message rendered
elsewhere and queued by `email.queue_message` gives `kind="my-module.<name>"`.

When the module decides to send someone nothing, in silence, it says why with
`await email.skipped(db, "my-module.welcome", address, "already_in")`, each
reason a key of `EMAIL_SKIPS`:

    EMAIL_SKIPS = {"already_in": "They had joined already."}

An email a person can stop (a digest, a newsletter) is asked about once more just
before it goes, module on or off, so one still queued isn't sent after they've
left: None sends it, a key of `EMAIL_SKIPS` doesn't (decision 0159). Its link's
route is marked `kernel.opt_out`, and the page it opens is in module.json's
`routes.while_off`:

    async def still_wanted(db, message): ...

    EMAIL_CHECKS = {"my-module.digest": still_wanted}

A notification key in module.json's `notifications` needs a template of the
same name (kernel.notifications): its subject is the notice's title in the
site, its text and HTML the email. Send one with:

    await notifications.notify(db, user.id, "my-module.something_happened",
                               {"thing": thing.name}, link=f"/my-module/{thing.id}")
"""

from kernel import email

EMAILS: dict[str, email.Template] = {
    "my-module.something_happened": email.Template(
        subject="Something happened to $thing",
        text="Something happened to $thing on $site_name.\n\nSee it: $link\n",
        html='<p>Something happened to <a href="$link">$thing</a> on $site_name.</p>',
        label="Something happened",
    ),
}
