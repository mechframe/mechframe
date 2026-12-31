# 0152: `review-requests`, an email asking a customer for a review, off until the owner switches it on

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. The owner rated the module a must (2026-12-29) and set one condition (2026-12-30): nothing goes out until a site's owner has switched it on. The other calls are the contract's own (`dev plans/contracts/review-requests.md` §8).
- **Context:**
  - It writes to customers who never signed up for anything. A mistake reaches real inboxes, can't be taken back, and can cost the site's mail its good name.
  - Google removes reviews that were bought or asked for only from happy customers, and the FTC can fine for them. Yelp marks a business down for asking at all.
  - Requests pile up while sending is off, and a backlog let go at once is the likeliest accident.
- **Decision:**
  1. **One switch, off by default, in `OWN_ROUTE`:** the Settings form can't change it, and its route needs `review-requests.sending.switch`, which only the owner's role holds. It can't be switched on without a review link, a postal address and mail that goes out.
  2. **A day that passed while nothing could go is held for a person to decide.** Switching on holds them, the job holds what's more than 3 days late, and a restore (hook 13) switches it off and holds everyone. A late reminder is dropped.
  3. **The same email for everybody.** No question before the link, and nowhere in the data to put how someone felt about it.
  4. **It's treated as commercial mail:** a postal address, RFC 8058's one-click stop, and a don't-ask list that outlives the person's row. A customer staff remove after the email went keeps its address and day, so the link in it still works.
  5. **No tracking.** Staff mark who left a review.
  6. **Other modules ask through `public.ask`,** which never fails their transaction and follows the same rules.
- **Alternatives:**
  - *A star question first, with low scores sent to a private form:* what most tools of this kind do, and what Google and the FTC single out.
  - *A campaign of `campaigns`:* its people asked for news, and its unsubscribe is from the newsletter.
  - *The kernel's notifications:* they need an account.
  - *Letting the backlog go when switched on:* customers from months ago would hear from the business on the same afternoon.
  - *Waiting for `google-business`:* a link the owner pastes does the job.
- **Consequences:**
  - Somebody has to add each customer until a module that knows when work is done calls `ask`.
  - `send_hour` is in UTC, since a site has no time zone of its own, so it moves by an hour when the clocks change.
  - Nothing in SPEC or the kernel changes.
- **See:** `modules/review-requests/`.
