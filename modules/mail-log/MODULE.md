# mail-log

Says what became of every email the site sent, tried to send, or chose not to send, so "I never got it" has an answer in one search. The contract is `dev plans/contracts/mail-log.md`; the kernel's half, which lets a module watch the mail, is hook 14 (decision 0128).

## What it does

**One row for each email to one person:** who it was for, what it was ("Order receipt"), when, how many tries, and how it stands.

| It says | It means |
| --- | --- |
| Waiting | In the queue, or between two tries |
| Sent | The mail server took it. That's all the site can know, unless it comes back |
| Delivered | The person's own mail server took it. Only some mail providers say so |
| Bounced, Marked as spam | It came back, or the person reported it |
| Failed | The mail server refused it, or every try ran out, with why |
| Not sent on purpose | The site chose to send nothing, with why: already on the newsletter's list, say |
| Mail isn't set up | It went nowhere: the site has no mail variables |

**What an email said is never kept:** not its subject, its words, a link or a code in it, or what the mail provider wrote back, which can quote any of them. A reason is one of a fixed list.

**The page,** `/admin/mail`: the last 7 days in one line, then the emails, newest first. Search by a whole address or a part of one; filter by kind and by how it stands. A row opens to its steps, each with its time. An address looked for stays out of the page's own address.

**Try again,** on one that failed, puts the same email back in the queue and uses the same row. It isn't offered for a code or link that has run out, or once its words are gone.

**Newsletters** are left out of the list and the counts until picked: one send is thousands of rows, and `campaigns` has a page for them. They're the kinds named `<module>.newsletter`.

**Clean-up.** An email leaves the log after 30 days. The counts by day stay 13 months and hold nobody's address. An erased person's rows go at once, with the words held for one that failed.

**It can't stop an email or send one twice.** The kernel tells it what happened, in a savepoint or a transaction of its own, and an error here is logged by its type and dropped.

## Use when / avoid when

- Use when: people say an email never came, and someone has to be able to see why.
- Use when: the site sends mail it can't afford to lose, such as codes, receipts, invites and download links.
- Use when: mail is being set up, and each kind has to be seen going out.
- Avoid when: you want to know who opened or clicked an email. Nothing here tracks people.
- Avoid when: you need an old email's words, to read them or send them again. They're never kept.

## What it adds

- **Routes**, under `/api/mail-log/admin`: `GET /mail` (`q`, `kind`, `state`, `cursor`; 50 a page) and `GET /summary` for `mail-log.mail.read`; `POST /mail/{mail_id}/retry` for `mail-log.mail.retry`. `kind=all` is every kind, newsletters too. Refusals: `mail-log.mail_not_found` (404), and `mail-log.not_failed`, `mail-log.run_out` and `mail-log.gone` (409).
- **Tables:** `mail_log_mail` and `mail_log_day` (migration `mail_log_0001`, branch `mail-log`).
- **Permissions:** `mail-log.mail.read` and `mail-log.mail.retry`. **Only the owner has them to start with:** who was emailed what is private. Give a role either one on Roles.
- **Jobs:** `mail-log.prune` (09:25 UTC) and `mail-log.settle` (every 5 minutes: an email whose worker died before it could say how it went is asked about again, as is a failed one that System's Retry may have sent since) by the clock; `mail-log.outcome` when a provider's word comes before the send is written down, a minute later.
- **Dashboard,** under Needs you: a danger when no mail is set up and that stopped an email, or when the last three in a row failed; a warning when 3 or more came back this week. None names a person, and only those who may read the log see them.
- **Audit log:** each Try again.
- **Admin page:** `/admin/mail`, Email log in the sidebar (slot `nav.admin`). No public or account pages, no events and no email of its own.
- **Export and erase:** a person's export has the emails sent to their confirmed address, and erasing them removes the rows.

## Settings and env vars

| Setting | Default | |
| --- | --- | --- |
| `keep_days` | 30 (7 to 90) | How many days an email stays in the log |

No variables of its own. The site's mail variables are the kernel's.

## Install notes

`mechframe add mail-log`, migrate, deploy. It records from then on, and can't say what became of an email sent before it. It needs the kernel at `0.1.0-dev.14`.

- **Bounces** are heard through `campaigns` (0.1.7 on), which reads the site's bounce mailbox or Resend's webhook and reports every email it finds there, not only its own. Without it, Sent is the last word.
- **An older module** whose emails don't name their kind goes in as "Other". Update it to see which is which.
- **Resend:** the site must send by Resend's own API, not its SMTP, for Delivered to show.
- Say in the site's privacy page that it keeps who it emailed, and for how many days.

## Extension points

- A module's email shows under its template's `label`, and `lasts` says how long the code or link in it works (`email.Template`).
- A module that chooses to send nothing says so with `email.skipped(db, kind, to, reason)`, its reasons and their words in its `emails.py`'s `EMAIL_SKIPS`. One stopped just before it went (`EMAIL_CHECKS`, decision 0159) shows the same way.
- Whoever reads what a mail provider says later reports it with `email.outcome(db, message_id, state)`.
- `public.py` and `public.ts` offer nothing.

## Known limits

- By SMTP the site learns only that the mail server took an email, until it bounces. One that lands in a spam folder reads Sent.
- An answer that never came reads Failed with "it may or may not have gone": sending it again could send it twice, so a person decides.
- A site that sends by Resend without `campaigns` hears of no bounce or delivery: a webhook of its own is for 0.2.0.
- Days are UTC's, so "the last 7 days" can turn over in the evening in the US.
- The account's closing email has no address on its row, since that account is gone.

## Source and license

New code for MechFrame, written to `dev plans/contracts/mail-log.md`. The owner's code, proprietary (decision 0008). No new package.
