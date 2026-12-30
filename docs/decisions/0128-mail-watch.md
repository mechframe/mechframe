# 0128: A module may watch what became of each email (hook 14), and it can't stop or repeat one

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. The owner approved `dev plans/contracts/mail-log.md` on 2026-12-29, whose first PR this is.
- **Context:**
  - A newsletter sign-up on a live site never got its email, and nobody could say why. The newsletter sends nothing, on purpose and in silence, to an address already on the list, one that unsubscribed or was set aside, one asking again within 10 minutes, or one the bot check held. The System page can say some job failed, never which email or whose.
  - The `mail-log` module (the next PR) answers that on a page. It needs to hear of every email, and the kernel had thrown away what it would hear: `queue_message` lost the template's name, an adapter's answer was dropped, and a failed email's words were wiped, so nobody could send it again.
  - Decision 0033's rule stands: no address, subject or body reaches a log. A table in the site's own database, beside the accounts and orders that already hold the same addresses, is another thing, as long as it never holds the words.
- **Decision:**
  1. **Every message has a kind,** `<owner>.<name>`: its template's name, or `kind=` on `email.queue_message`. A call without one goes in as `other`, so a site's older module still sends. In this repo a test reads every call and fails on one that names none (`test_every_message_rendered_outside_a_template_names_its_kind`).
  2. **`Template(label=, lasts=)`:** what staff call the email, and how long the code or link in it works, so a late one isn't sent again. Every kernel mail gives both where they apply, held to the lifetimes its routes use. A site's rewording may change the label, never `lasts`.
  3. **Hook 14, a module's `mail.py`:** `WATCH`, an `email.Watch` with `queued`, `ended`, `skipped` and `outcome`. It hears an address, a kind, times, the number of tries, the id at the provider and a reason from a fixed list, `email.REASONS`. It never hears the subject, a word, a link or a code, or the provider's own error text, which can quote an address or the message.
  4. **It can't stop an email or repeat one.** `queued`, `skipped` and `outcome` run in a savepoint of the caller's transaction, so what they write is kept or undone with the caller's change, and an error in one undoes only itself. `ended` runs after the job's own outcome is written, outside the job's timeout, in a transaction of its own with 10 seconds to finish: whatever it does, the email has gone or failed already. Any error is logged by its type and dropped.
  5. **A message keeps its id when it's tried again.** The id is in the sealed payload and is the job's `key`, so the new job a retry makes tells of the same message, and a log keeps one row for it.
  6. **A failed email's words are held, sealed, only while a module that's on watches the mail,** up to the 30 days a failed job is kept, so staff can try it again. With nobody watching they are wiped as before (decision 0035). `email.forget` wipes them sooner, for the watcher's own clean-up and for a person who asks to be forgotten. System's Retry works on a held one too.
  7. **`email.skipped`** says a module chose to send nothing, for a reason that is a key of its `emails.py`'s `EMAIL_SKIPS`: a fixed sentence, never free text. **`email.outcome`** is for whoever reads what the provider says later. **`email.standing`, `retry` and `forget`** work over the kernel's own jobs, so a module names no kernel table (decision 0105).
  8. **An adapter may answer the message's id** at the provider: the Message-ID the SMTP adapter makes, or Resend's own. One that answers None is still right. `MailError` gains `reason`.
  9. **campaigns 0.1.7** gives its five reasons and reports every bounce, complaint and delivery its bounce mailbox and Resend's webhook bring, whichever part of the site sent the email. The public form still answers every sign-up alike. **comments 0.1.7** names its two kinds.
  10. **The kernel is `0.1.0-dev.14` and the spec is 1.3,** a minor: it adds, and breaks nothing. A module that uses any of this requires `^0.1.0-dev.14` (`tests/test_kernel_requires.py`).
- **Alternatives:**
  - **An event for each email.** Rejected: an event is a job, so each email would queue another, a newsletter of 5,000 another 5,000, and its payload would hold an address.
  - **The kernel keeping the log itself.** Rejected: a list of who was emailed what is private, and a site that doesn't want one shouldn't hold one.
  - **Telling `ended` inside the send's job.** Rejected: a watch that raised or hung would fail the job after the email had gone, and the worker would send it again.
  - **Keeping every failed email's words.** Rejected: they hold links and codes. They're held only where a page exists to use them, and never for one that was sent.
  - **Keeping the provider's own error.** Rejected: it can quote the address, the subject or a line of the message. The fixed list says enough to act on.
- **Consequences:**
  - A new `queue_message` call names its kind or fails a test, and a template without a label reads as its name in words ("Gift card" for `shop.gift_card`).
  - What a provider never says stays unknown: by SMTP, Sent means the mail server took it, until a bounce comes back.
  - The labels of shop's, downloads', licensing's, community's and contact's own templates follow in a small PR of their own.
- **See:** `kernel/backend/kernel/email.py`, `mail_adapters.py`, `worker.py` and `jobs.py`; `modules/campaigns/backend/campaigns/emails.py`, `bounces.py` and `webhooks.py`; `kernel/tests/test_email_watch.py`; `kernel/tests/contract/test_hook_mail_watch.py`; SPEC sections 4, 6 and 7; decisions 0033, 0035, 0052, 0062, 0100, 0102, 0105 and 0126.
