# Changelog: mail-log

## 0.1.3

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): no email comes along, and the days' counts do.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.2

- Fixed: an email that staff sent again and that was then no longer wanted reads "Not sent on purpose" (decision 0159) even when the worker stopped before it could say so. It would have stayed Failed.
- **To upgrade:** copy the module's files again over the site's. No migration, and no address or answer changes.
- Tests: each seen failing first.

## 0.1.1

- Fixed: when **Show more** fails, what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.0

The first version (`dev plans/contracts/mail-log.md`), on the kernel's hook 14 (decision 0128).

- Every email the site sends has a row: who it was for, what it was, how it stands and why, from Waiting to Sent, Delivered, Bounced or Failed.
- One the site chose not to send has a row too, with the reason: a newsletter sign-up from an address already on the list, for one.
- `/admin/mail`, for the owner at first: the last 7 days in a line, search by address, filters by kind and standing, each email's steps, and Try again on one that failed.
- Never kept: an email's subject, its words, a link or code in it, or what the provider wrote.
- The dashboard says when no mail is set up, when the last three failed, and when 3 or more bounced this week.
- Rows go after 30 days (`keep_days`), an erased person's at once. Counts by day stay 13 months, with nobody's address.
