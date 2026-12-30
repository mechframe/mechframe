---
feature: mail-log 0.1.0, what became of every email the site sent, tried to send, or chose not to
status: approved
approved: 2026-12-29, the owner ("Approve all, Backups first")
plan: docs/plans/module-roadmap.md, the Care group (picked first by the owner, 2026-12-29)
pr: #343, the kernel's part (decision 0128); #344, mail-log 0.1.0
---

# Contract: `mail-log`

## 1. Goal

Staff type an address and see what the site did about it: which emails, when, and whether the mail server took each one, refused it, or it bounced. When the site chose to send nothing, it says that too, and why.

**Why:** on VM Website's staging a newsletter sign-up of 2026-12-27 never got its email, and nobody can say why. The newsletter sends nothing, on purpose and in silence, to an address already on the list, one that unsubscribed or was set aside, one that asked again within 10 minutes, or one the bot check held. System can show that some job failed, not which email or whose. This page would have answered it in one search.

## 2. Interfaces

**Admin page** `/admin/mail`, "Email log":

- **The top line** is the last 7 days in words: "212 sent, 3 not delivered, 5 not sent on purpose". When the site has no mail set up, it says so first, with how many emails that stopped.
- **A row** is one email to one person: when, to whom, what it was ("Order receipt"), and how it stands. Search by address; filter by kind and by standing. Newsletters are left out until asked for: one send can be thousands of rows, and `campaigns` has its own page for them.
- **A row opened** shows its steps with their times ("Asked for at 8:47 pm. The mail server refused it at 8:47 pm: it doesn't know this address.").
- **Try again**, on a failed one still held, does what Retry does on System. It isn't offered for a code or link that has run out, and not for one that was sent, since its words are gone: the order, the invite or the sign-up it came from sends a new one.

| It says | It means |
| --- | --- |
| Waiting | In the queue, or between two tries |
| Sent | The mail server took it. With SMTP that's all anyone can know until it bounces |
| Delivered | The person's own mail server took it (only where the provider says so) |
| Bounced, Marked as spam | It came back, or the person reported it |
| Failed | Refused, or out of tries |
| Not sent on purpose | The site chose not to, with the reason |
| Mail isn't set up | It went nowhere: this site has no mail variables |

**What's kept, and what never is.** Kept: the address, the kind, the times, the standing, the number of tries and a reason from a fixed list. **Never kept: the subject, the words, any link or code, or the provider's own error text,** which can quote an address or a message. The kernel's rule that no address, subject or body reaches a log (decision 0033) stays as it is for the site's output. This is a table in the site's own database, beside the accounts and orders that already hold the same addresses.

| Route, under `/api/mail-log/admin` | Permission |
| --- | --- |
| `GET /mail?q=&kind=&state=&cursor=`, `GET /summary` | `mail-log.mail.read` |
| `POST /mail/{id}/retry` | `mail-log.mail.retry` |

An owner has both. No other role starts with either: a list of who was emailed what is private.

**New in the kernel, `kernel.email`** (all additions; a module that changes nothing keeps working)

- **`kind=`** on `send`, `queue` and `queue_message`, `<owner>.<name>` as a template's. The first two take it from the template. The kernel's own calls to `queue_message` and those of `campaigns` and `comments` name theirs. Left out, it's `other`.
- **`Template(label=, lasts=)`:** "Order receipt", and for a code or a link, how long it works.
- **`email.skipped(db, kind, to, reason)`:** a module says it chose to send nothing. `reason` is one of the keys the module gives with its words (`EMAIL_SKIPS`), never free text. `campaigns` gives five: already on the list, unsubscribed, set aside, asked again too soon, held by the bot check.
- **`Mailer.send` may answer the message's id** at the provider: Resend's own, or the `Message-ID` the SMTP adapter makes. An adapter that answers None is still right.
- **`email.outcome(db, message_id, state)`:** whoever reads what a provider says later reports it here. `campaigns` already reads the bounce mailbox and Resend's signed webhook: it reports every message it finds there, not only the newsletter's own, so a bounced receipt shows too.
- **The seam, `mail.py`'s `WATCH`,** an `email.Watch` with `queued`, `ended`, `skipped` and `outcome`, called for the modules that are on. **It can never stop or repeat an email:** `queued` and `skipped` run in a savepoint of the caller's transaction, `ended` after the send in one of its own, and an error in any of them is logged by its type and dropped.
- **`email.standing(db, ids)`** and **`email.retry(db, id, by=)`**, over the kernel's own jobs, so the module names no kernel table. The first settles a row whose worker died before it could say.

**Settings** (`mail-log`): `keep_days`, 30 (7 to 90). No variables.

**Dashboard:** a danger when nothing has gone out for the last three tries in a row, or mail isn't set up and something was stopped by it; a warning when 3 or more emails bounced this week. Neither names a person.

## 3. Data

`mail_log_0001`, not destructive:

| Table | Columns |
| --- | --- |
| `mail_log_mail` | `id` (the kernel's id for the message), `kind`, `address`, `address_normal` (indexed), `state`, `reason`, `tries`, `message_id` (indexed), `asked_at`, `ended_at` |
| `mail_log_day` | `day`, `kind`, `state`, `count` |

A row goes after `keep_days` (`mail-log.prune`, daily). The daily counts stay 13 months and hold nobody's address.

**Personal data.** `export_user_data` gives a person their rows; `delete_user_data` deletes them, by the address they'd confirmed.

## 4. Files

- **PR 1, kernel:** `email.py`, `mail_adapters.py`, `modules.py` and each `queue_message` call's `kind`; `campaigns` (`skipped`, `outcome`) and `comments` (`kind`); SPEC 6 and 7 (a new minor version) and a decision record beside 0033.
- **PR 2, the module:** `modules/mail-log/` with its backend, migration, `privacy.py`, `dashboard.py` and `web/pages/AdminMail.tsx`.

## 5. Conventions this follows

Decisions 0033 (email), 0035 (jobs), 0062 (`queue_message` made public), 0100 (nothing slips between an erasure and a queued job), 0105 (no kernel table named by a module). The page is built from the kit's `Table`, `mf-admin-look`, as System's failed jobs are.

## 6. Non-goals

- Keeping or showing an email's words, and sending an old one again.
- Opens and clicks: no tracking pixels.
- A webhook of its own, for a site that sends by Resend without `campaigns` (0.2.0).
- A person's own list of the emails they were sent.
- Texts and push messages: a log for those comes with the module that sends them.

## 7. Acceptance

- **Failing first:** a newsletter sign-up from an address already on the list, one that unsubscribed, one set aside, one asking again within 10 minutes and one the bot check holds each leave a row with its reason. The public form still answers all of them alike.
- Every email the kernel and the modules can send leaves one row with its own kind, held by a test that lists every call, so a new one can't go in as `other`.
- A search of the whole table for a sent email's subject, link and code finds nothing.
- `WATCH` raising in each of its four places: the email still goes, once, and the caller's change is still saved.
- A refused email reads Failed with its reason, Try again sends it, and it then reads Sent on the same row.
- A bounce report for a receipt, read by `campaigns`' job, turns its row to Bounced.
- With no mail set up, a sign-up's row says so and the dashboard's danger shows.
- 30 days on, the row is gone and the day's count isn't. An erased account's rows are gone at once.
- 100,000 rows: a search by address answers in under 100 ms on CI's database.
- The page at 1440 and 390 px in both themes, axe clean.

## 8. As built

Made while building the module, each inside what's above:

- **`outcome_at`,** a column more: when a bounce, a delivery or a complaint was heard, so a row's steps give its time.
- **`mail-log.settle`,** every 5 minutes, asks the kernel about an email still waiting after 10 minutes, for the one whose worker died before it could say how it went. It asks about a failed one too, which System's Retry may have sent since.
- **A provider's word can come before the send is written down,** a webhook being faster than the worker. A word on a message nobody here has seen is looked at once more, a minute later (`mail-log.outcome`), then let go.
- **The page keeps itself fresh** while an email on it is waiting: every 5 seconds for one about to go, each minute at most until a next try.
- **The daily counts are made as rows go,** by the clean-up and by an erasure, and shown as "Month by month" under the list: sent, not delivered, not sent on purpose, stopped with no mail set up, and newsletters.
- **A newsletter is a kind named `<module>.newsletter`.** It's left out of the week's line and the bounce warning too, and counted beside them.
- **The dashboard's "nothing has gone out" leaves out refusals of one person's address:** the mail server answered for those, so the site's mail works.
- **An account's closing email has no address on its row,** since its account is gone, and its words are wiped if it fails.
- **A provider that takes an email and later says it can't be sent** has a reason of its own.
- **An address looked for never goes into the page's own address,** where a browser would keep it. The kind and the standing do.
- **Four refusals for Try again:** 404 `mail-log.mail_not_found`, and 409 `mail-log.not_failed`, `mail-log.run_out` and `mail-log.gone`.
