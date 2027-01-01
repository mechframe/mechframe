# 0164: a page doesn't say what isn't so: a lost chargeback, a guessed kind, a form nobody can send

- **Date:** 2027-01-01
- **Status:** Decided; applied with its PR. The owner picked the fixes on 2027-01-01.
- **Context:** six small faults, four of them a page saying something untrue.
  - Once a chargeback was lost, Orders said so (shop 0.1.18), and Downloads and Licenses sold went on saying "On hold". The buyer's own pages said "Your bank is looking into this payment" for good. No answer a page reads told the two apart.
  - A new source on a nutrition panel started as "A lab's analysis". Left alone, the public panel said a lab had measured numbers somebody read off a label.
  - Setting a subscriber aside started as "It bounced", on a record nobody can undo.
  - `/sign-up` drew the whole form on a site whose sign-ups are closed, and said so only once it was filled in and sent.
  - Two more were reach, not words: "Search or jump to" closed only on Escape, which a tablet has no key for, and on a phone the dots a channel is dragged by were 30px wide, not 44.
- **Decision:**
  1. **A hold says whether it's lost.** `lost` stands beside `held` on what shop, downloads and licensing answer, to staff and to the buyer. It changes words and nothing else: what's closed was closed already, and a late win opens it, as decision 0153 has it.
  2. **shop tells downloads** by `shop.order.held` v2, `{order_id, held, lost}`, said again when the bank decides for the buyer. downloads runs without shop and can't ask payments about an order it doesn't know.
  3. **The refusals keep their codes,** 409 `downloads.held` and `licensing.held`, with `lost` in the problem. A site's own page that knows the code goes on working.
  4. **A license's public page says "Not valid" for a lost one,** as for one refunded or ended. Anyone may read it, so it doesn't say which.
  5. **Nothing is picked for a person where the pick is a statement of fact.** The list starts at "Choose one", a draft may be saved without, and it can't go on the site, or on the record, until somebody says. A default stays where it's only a setting.
  6. **`GET /api/auth/sign-up`** says who may make an account here, `open`, `invite` or `closed` (SPEC 14.7). The page reads it first, and when it isn't `open` says so with the way to sign in, and no form and no provider's button. If it can't be read the form is drawn, as it was: the server decides either way.
- **The choices that are easy to change later:**
  - *The buyer's words:* "Your bank gave you this payment back, so this is closed. If that's a mistake, write to us."
  - *The site's own words for the sign-up form* (decision 0103) aren't used while it's closed: they're about making an account.
  - *The Sign in page's "Create an account"* still goes to `/sign-up`, which now says at once that it's closed.
- **Alternatives:**
  - *A new code, `downloads.lost`:* a site that draws its own page would have met a code it doesn't know.
  - *The mode in `GET /api/kernel/site`:* every page of the site reads that one, and one page needs this.
  - *downloads asking payments:* it knows an order by its source, not its payment, and needn't have shop at all.
  - *A kind guessed from the name,* "Acme Labs": still a guess.
- **Consequences:**
  - The sign-up mode is public. It was already, to anyone who sent the form.
  - A panel on the site that says "A lab's analysis" may be wrong, and nothing can tell. nutrition-facts' changelog asks its owner to look.
  - A chargeback lost before the update goes on saying On hold on Downloads, unless the bank changes its mind: nothing tells downloads of it again.
  - The spec is 1.31, a minor. The kernel is `0.1.0-dev.36`.
- **See:** SPEC 14.7; `docs/contracts/auth-api.md`; `dev plans/contracts/chargebacks.md` §2; `kernel/web/src/auth/SignUp.tsx`; `modules/downloads/web/api.ts` (`closedWords`).
