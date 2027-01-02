# Changelog: review-requests

## 0.1.3

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): customers' names, addresses and what each was asked about are made up, and the stop list's addresses too.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.2

- Changed: the day the work was done offers Today and Yesterday, and says its weekday (the kit's `DatePicker`, decision 0158).
- Fixed: a customer who got the reminder before their first email could go is still counted as asked when that first email is dropped, so nobody asks them again within 180 days.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.1.1

- Fixed: Stop, its page and a mail app's one click work while the module is switched off on Features (decision 0159), so it can be switched off the day review requests end. They answered Page not found.
- Fixed: somebody who presses Stop while a request or its reminder waits in the mail queue isn't sent it. The site's email log says why.
- Fixed: switching review requests off also stops the ones still in the mail queue. Those customers are held, to be asked later, and it doesn't count as having asked them. A reminder is let go.
- Fixed: a customer nobody ever asked is let go 24 months after their day. They were kept for good.
- **To upgrade:** copy the module's files again over the site's. No migration, and no address or answer changes. It needs the kernel `0.1.0-dev.27` or later, so upgrade the kernel first.
- Tests: each seen failing first.

## 0.1.0

- The first build (`dev plans/contracts/review-requests.md`, decision 0152):
  - one email to each customer staff add, three days after the work was done, with a link to the business's Google reviews and, if the owner wants, one other place and one reminder;
  - nothing goes out until the site's owner switches it on, on the module's own page, and only once there's a link, a postal address and mail that works;
  - customers whose day passed while nothing could go are held for a person to decide, never let go at once; a restored site is switched off and holds everyone;
  - the same words for everybody, with no question before the link; a Yelp link refused;
  - Stop by a link or a mail app's one click, with no sign-in, for good; bounces and spam reports on the same Don't ask list, which outlives the customer's row;
  - at most one ask in 180 days, 50 emails a day, and none at night;
  - Content › Review requests (To ask, Asked, Don't ask, The email) and Settings › Review requests;
  - `public.py`'s `ask`, for a module that knows when work is done.
