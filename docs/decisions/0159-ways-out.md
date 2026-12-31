# 0159: a way out of the site's emails always works

- **Date:** 2026-12-31
- **Status:** Proposed; applied with its PR.
- **Context:**
  - A module that's switched off answered 404 everywhere, its unsubscribe links among them. The links live in emails already sent, so switching the newsletter off stranded everyone on its list. US law wants a way out to work for 30 days after the email, and mail providers judge a sender by the one-click button.
  - An email is queued in the caller's transaction and sent by a worker, seconds later or, while the provider is down, a few tries later. Whoever left in between still got it.
  - A review of `review-requests` found both. The newsletter, guests' replies and the kernel's own notices had the second; the newsletter and guests' replies had the first too.
- **Decision:**
  1. **`kernel.opt_out`,** an access mark in place of `public`: the route answers whatever its module's switch or `MODULES` says.
  2. **module.json's `routes.while_off`,** and `whileOff` on the web route: the page the link opens stays open too. Everything else of the module stays closed.
  3. **`emails.py`'s `EMAIL_CHECKS`,** asked by the worker just before each try, the module on or off: None sends the email, one of `EMAIL_SKIPS` ends it unsent. That's an outcome of its own, `skipped`, never a failure.
  4. **The kernel asks the same of its notices:** one turned off while its email waits isn't sent.
  5. **Every one of them is listed in `tests/test_ways_out.py`,** so the mark can't spread to a route that a switch should close.
- **The choices that are easy to change later:**
  - *A check that can't answer holds the email.* It goes at its next try, or fails after five as any email does, and staff can send it again. The other way round, a broken check would mail people who left.
  - *Transactional mail has no check:* a receipt, a sign-in link, a download.
- **Alternatives:**
  - *Pull the email out of the queue when somebody leaves:* its words are sealed, so the kernel can't tell whose it is without a second list of addresses, and it misses one that staff send again later.
  - *Leave a module's routes open while it sends mail:* a switch that doesn't close the module is no switch.
  - *Warn on the Features page before the switch:* staff would have to remember for 30 days what a link remembers by itself.
- **Consequences:**
  - One small query more for each newsletter, review request, guest's reply and notice sent.
  - A module taken out of the site's code takes its ways out with it, and the data they'd write. That's for 30 days after its last email.
  - The spec is 1.22, a minor. The kernel is `0.1.0-dev.27`. `campaigns`, `comments` and `review-requests` need it.
- **See:** SPEC 5 to 9 and 12; `kernel/backend/kernel/access.py`, `email.py` and `server_copy.py`; `kernel/tests/test_ways_out.py`; `dev plans/contracts/ways-out.md`.
