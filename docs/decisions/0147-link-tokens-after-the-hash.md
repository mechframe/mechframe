# 0147: a mailed link's token follows a `#`, so no server is sent it

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. The owner picked it by card, 2026-12-30 ("Check it, then fix it"). Amends the links of decisions 0020 to 0024, 0030, 0051 and 0099, whose records keep the old form as written.
- **Context:**
  - The account's one-time links (confirming an address, signing in, a reset, an invite, an email change and its undo, a second factor's undo) carried their token in the query: `/auth/reset?token=…`. On a test site, an outside visitor asked for one of them a second after its reader opened it.
  - Measured in Chromium on `main`: opening one told the server the token about 22 times. Once in the page's own address, then in the `Referer` of each script, stylesheet and first API call, since `strict-origin-when-cross-origin` gives the site itself the whole address.
  - The kernel's own log never held it (it writes the route's template, and `kernel.redact` drops a query). A host's request log, a CDN or a proxy in front of the site keeps whole addresses, and the kernel has no say there.
  - A token alone changes nothing until its page's button is pressed, works once, and lasts from 10 minutes to 7 days. Whoever reads one in a log inside that time could still press it: for a reset, that's the account.
- **Decision:**
  1. **The token goes after a `#`:** `/auth/reset#token=…`. A browser never puts that part in a request or a `Referer`. The page reads it, takes it out of the address bar before it's painted, and sends it in a POST's body on the press, as before.
  2. **One place makes the link,** `kernel.auth.tokens.link`, for all seven and for `create-owner`'s.
  3. **`?token=` still opens,** for good. A link mailed before a site took this works for up to 7 days more, and nothing is gained by breaking it.
  4. **A link opened over its own page starts it again.** Two addresses that differ only after the `#` are one page to a browser, which then loads nothing. So `fromMail` (`kernel/web/src/auth/token.ts`) draws the page afresh for each token that arrives, and an invite is read again.
  5. **Links that sign nobody in and change no account stay as they are:** a notice's unsubscribe, campaigns' and comments'. Their worst is one address on or off one mailing list. RFC 8058's one-click unsubscribe needs its token in the query, and a site that draws those pages itself reads it there.
- **Alternatives:**
  - *`Referrer-Policy: no-referrer` on these pages:* it ends the `Referer`s and leaves the request itself.
  - *A page that takes the token from the query, keeps it in a cookie and moves on:* the first request has carried it already.
  - *A code to type in place of a link:* sign-in has one. For the rest it's a harder step for everyone.
- **Consequences:**
  - A checker that runs a whole browser on the full address (some mail filters, some safety tools on a computer) still has the token, as it has the mail or the address bar. It still has a button to press, and that is what stops it.
  - A mail service's click tracking still sees the whole link, since it's the one that rewrites it. MechFrame's senders turn none on.
  - A site's own code or test that reads a kernel mail's link looks after the `#` now.
  - The spec is 1.12, a minor. The kernel is `0.1.0-dev.17`.
- **See:** SPEC 14.12; `docs/contracts/auth-api.md`; `kernel/backend/kernel/auth/tokens.py`; `kernel/web/src/auth/token.ts`; `kernel/tests/e2e/mailed-links.spec.ts`, which opens each link from its mail and reads every request the browser makes.
