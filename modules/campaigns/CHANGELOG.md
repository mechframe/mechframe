# Changelog

## 0.1.14

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): subscribers get made-up names and addresses, and the links in their emails don't come along. A test copy leaves the bounce mailbox alone: read there, a report would be moved before the live site saw it.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.13

- Added: the newsletter's sign-up can be tried with nothing kept (`rehearsals.py`, hook 18, decision 0165), so `site-watch` on another site can say when it stops working. No subscriber is kept and no email goes.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.37` or later, so upgrade the kernel first.

## 0.1.12

- Fixed: **Set aside**, on the newsletter's Subscribers, asks why with nothing picked. It started as "It bounced", so an address could go on the record as one that bounced when its owner had asked to stop, and there's no undoing it.
- Fixed: a reason or a note typed in that window and cancelled isn't there the next time it opens, for somebody else.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.11

- Changed: when an email goes out is picked with the kit's `DatePicker` (decision 0158): Tomorrow at 9 AM, Friday, Monday, or a day and time of its own, then the whole of it in words, the weekday and the time zone with it. A time that's gone by, or one the clocks skip, is refused in the page.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.1.10

- Fixed: the unsubscribe link, its page and a mail app's one click work while the newsletter is switched off on Features (decision 0159). They answered Page not found.
- Fixed: somebody who unsubscribes, or is set aside, while their copy waits in the mail queue isn't sent it. The site's email log says why.
- **To upgrade:** copy the module's files again over the site's. No migration, and no address or answer changes. It needs the kernel `0.1.0-dev.27` or later, so upgrade the kernel first.
- Tests: each seen failing first.

## 0.1.9 (2026-12-30)

- Fixed: when someone else saved the newsletter's settings first, Settings says to choose which values to keep and draws the choice, as every other section does. It said so and drew nothing, so the only way on was to reload.
- Fixed: when **Show more** fails, in Emails, Subscribers and Set aside, what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- Changed: the buttons of the module's five dialogs (Delete this draft?, Send it now?, Remove, Set aside, Let newsletters go out again?) stand as every other dialog's do: at the right, the way back first. They stood at the left, the other way round.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.8 (2026-12-30)

- Added: **History** in an unsent email's editor (the kernel's hook 15, decision 0134): the last 50 saves, what differs from now in words, and Bring back this version. It goes through the module's own save, so it's checked as any save is and can itself be undone. On a scheduled email it changes what goes out, as a save there does; one that's sending or sent takes none back.
- Changed: a deleted draft goes to **Trash** for 30 days, and its delete dialog says so. The note after it has Undo. Restored, it's a draft with its id. One that a copy of the site was restored halfway through still knows who had it, so sent again it skips them; the trash keeps those subscribers' ids, never an address.
- It requires the kernel `^0.1.0-dev.15`: run `mechframe upgrade kernel` first. No migration, and no route or answer of the module's own changes.
- **To upgrade:** copy the module's files again over the site's.

## 0.1.7 (2026-12-30)

- Added: a sign-up that's sent no confirmation says why, to a module that keeps the site's email log (the kernel's hook 14, decision 0128): already on the list, unsubscribed, set aside, asked again within 10 minutes, or held by the bot check (`emails.py`'s `EMAIL_SKIPS`). The form answers everyone alike, as before.
- Added: a bounce, a spam report or, by Resend, a delivery is passed on for every email the site sent, a receipt or a sign-in link too, by the id its mail server or Resend knows it by. What sets an address aside is as it was.
- Added: each newsletter goes out as the kind `campaigns.newsletter` and a test as `campaigns.newsletter_test`.
- Needs the kernel `0.1.0-dev.14`. No migration.
- **By Resend:** add the events `email.delivered`, `email.failed` and `email.suppressed` to the webhook to see them in the log; without them nothing else changes.

## 0.1.6 (2026-12-30)

- Added: a site put back from a copy sends nothing by itself (`recovery.py`, hook 13, decision 0126). An email scheduled or half sent when the copy was made is a draft again, and all sending waits: the Newsletter page and the Dashboard say so, and Go on, asked twice, lets newsletters go out again. Anyone who unsubscribed after the copy reads as subscribed again, so there's time to set them aside first. A half-sent email keeps who already had it, however long the wait, so sent again it skips them. Confirmations and tests to yourself still go.
- Added: `DELETE /api/campaigns/admin/hold`, 409 `campaigns.held` from Send while it's on, and `setup.held_from` in the emails' list. The table `campaigns_hold` (`campaigns_0002`).
- Needs the kernel `0.1.0-dev.13`.

## 0.1.5 (2026-12-29)

- Fixed: in an email's editor, when someone else had saved first and "Use theirs" was picked for every field, the question stayed up until "Back to the form". It goes away now, with theirs in the fields.
- **To upgrade:** copy the module's files again over the site's. No migration.

## 0.1.4 (2026-12-19)

- Fixed: an address set aside while its sign-up was being written still got a row. Removed from the list meanwhile, it came back as pending with a confirmation queued; set aside by a bounce or a complaint meanwhile, it was sent the confirmation again. The address is looked at again once its row is held, as "Creating an account"'s yes is (0.1.3): a row the sign-up made is deleted again, one already there stays as it is, and no confirmation is queued.

## 0.1.3 (2026-12-17)

- Added: "Send me news and releases" on the kernel's Create an account (the slot `auth.sign_up`), shown while sign-ups are open and never ticked. The link in the account's own email confirms both, so there is no second confirmation: campaigns hears `auth.news.requested` and subscribes the address at once, from "Creating an account". An address set aside stays out, one removed from the list while the yes is on its way stays removed, and one whose account was deleted since is left alone (decision 0104).
- Needs the kernel `0.1.0-dev.5`.

## 0.1.2 (2026-12-14)

- Changed: every date on the Newsletter page is in US order, "November 22, 2026", whatever order the reader's browser writes dates in (decision 0107; the owner's pick).

## 0.1.1 (2026-11-26)

- The Newsletter section on Settings › Site spaces its parts 18px apart, as the kernel's form cards do (VM Website Dev 22's R3).
- A subscriber's Set aside button is named "Set aside <address>", so its name starts with the words it shows (WCAG 2.5.3). "Set <address> aside" failed axe's `label-content-name-mismatch` whenever a subscriber was listed.

## 0.1.0 (2026-11-23)

- The newsletter (`dev plans/contracts/campaigns.md`): sign-ups confirmed by email from `NewsletterSignup` and contact's news box; a post published with blog's "Email it to subscribers" sent to the subscribers; emails written in Markdown, tested, scheduled and sent at a pace with each subscriber's own one-click unsubscribe; addresses that bounce, complain or unsubscribe set aside for good, from the bounce mailbox over IMAP or Resend's webhook; the Newsletter page, its editor, the confirm and unsubscribe pages, and Settings › Newsletter.
- The kernel's `email.queue_message` on its public surface for it (decision 0062).
