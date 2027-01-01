# 0165: a site can be used for real with nothing kept, and another site says when that stops working

- **Date:** 2027-01-01
- **Status:** Decided; applied with its PR. The owner rated the module Must on 2026-12-30 and picked it to be built next on 2027-01-01.
- **Context:**
  - A checkout or a form can stop working while its page still opens, and a health check still passes. Only using it says so, and the first to use it is a customer.
  - A site that's down can't say that it is.
  - A test order or a test message each hour would fill the inbox, hold stock, use up order numbers and reach the books.
- **Decision:**
  1. **Hook 18:** a module's `rehearsals.py`'s `REHEARSALS` gives what its visitors do, as the service its real route calls. The kernel runs one inside a transaction it always rolls back (SPEC 1.32).
  2. **Every site says whether they work,** at `GET` and `POST /api/kernel/rehearsals`, to whoever asks: worked or not, never why.
  3. **contact, campaigns and shop fill it.** shop starts a checkout at Stripe and ends it there before it answers.
  4. **The module `site-watch`** runs on another site. It opens each site's pages every five minutes and tries its forms each hour, and emails who looks after it when something breaks and when it works again (`dev plans/contracts/site-watch.md`).
  5. **`outside.certificate` and `outside.certificate_fault`:** how long another site's certificate is good for, and whether one stopped a connection, which link-check had worked out for itself.
- **The choices that are easy to change later:**
  - *Twice, a minute apart,* before anything is called broken or mended. A watcher that cries wolf gets muted.
  - *An email at once,* one for each look, six a day for one site at most.
  - *Admins only.*
  - *Pages every five minutes, forms each hour.*
  - *A certificate is said in the last fifth of its life,* 14 days at most. Let's Encrypt's go from 90 days to 64 in February 2027 and to 45 a year later, renewed a third before the end, so a fixed "30 days" would soon be wrong every time.
- **Alternatives:**
  - *A key each watcher needs:* it would have to be copied from site to site, and a visitor can find out the same by using the form.
  - *Posting the real form with a mark that says test:* each module would have to leave such rows out everywhere, for good, and one that forgot would ship a test order.
  - *A browser that clicks through the site:* it sees more, and needs a machine with a browser in it. `error-desk` tells what visitors' own browsers hit.
  - *A service such as Pingdom or UptimeRobot:* they open pages. None can try a checkout without an order.
- **Consequences:**
  - A rehearsal costs the site what the real thing does, once an hour for each watcher at most, and two calls to Stripe for a checkout. Stripe keeps each as an expired session with no payment.
  - A rehearsal proves that an email is queued, not that it arrives. `mail-log` has that.
  - If the watcher is down, nobody watches. Two sites can watch each other.
  - The spec is 1.32, a minor. The kernel is `0.1.0-dev.37`. 1.31 and `dev.36` are another change's.
- **See:** SPEC 4, 6 and 7; `kernel/backend/kernel/rehearsal.py`; `kernel/backend/kernel/outside.py`; `modules/site-watch/MODULE.md`.
