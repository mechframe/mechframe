# 0111: Signing in with an outside provider, on the pages

- **Date:** 2026-12-17
- **Status:** Decided; applied with its PR. The owner approved the contract's seven answers as recommended on 2026-12-17. The contract is `dev plans/contracts/signin-pages.md`, part D, with `k2-oauth.md`'s web.
- **Context:**
  - The backend has been in since decision 0095, with no button that reaches it. VM Website's Auth and Account boards draw the button, its notices and a Connected accounts card, and ask five things of them (KS1 to KS5), and Google's own G (KS8).
  - A browser refused at `/start` or `/callback` read raw JSON: someone who took over ten minutes at Google saw code.
- **Decision:**
  1. **A button per provider that's on,** a link to its `/start` with `?next=` carried: under the passkey's button on Sign in, and over the form on Create an account (KS1), "or" after them. The words are "Continue with Google", one of the three Google allows.
  2. **The button is Google's own dark one** on every theme: its fill, edge and words are the required tokens `color.provider.google-fill`, `-edge` and `-words`, with the same values in each. The G is Google's own file, never redrawn (KS8). A provider without a mark is words alone.
  3. **A browser refused gets a page** (KS2): when `Accept` has `text/html`, `/start` and `/callback` answer 302 to one of three fixed addresses, with nothing of the request in them. Anything else keeps the problem and its status.
  4. **Why a sign-in ended on `/sign-in`** is said over the ways in (`?link=`, `?oauth=closed`, `unverified`, `failed`). `?link=` goes on to `/account` once they're in (KS3). A second step is read from the address's fragment and taken out of it before the page is painted.
  5. **Connected accounts** on Sign-in and security lists each provider that's on, to connect or disconnect. While the account's address isn't confirmed there's nothing to press (KS5). A provider switched off since can still be disconnected. With none on and none connected there's no card.
  6. **Connecting asks whether the sign-in is recent before it leaves:** `POST /api/auth/step-up/recent` answers 204, or 403 `auth.step_up_required`, and changes nothing. The client's step-up dialog then works as for any write, and `/start` still checks for itself.
  7. **"Google is connected."** (KS4) is said once, on the page's own way back (`/account?connected=google`), and only when the account is on the list.
- **Alternatives:**
  - **Google on Sign in alone.** Not taken (the owner): the callback makes accounts already, and Create an account is where people look for it.
  - **An error page of its own for a refusal.** Not taken (the owner): Sign in has the other ways in right there.
  - **Sending every page visit at `/start` through the step-up by redirect.** Not taken: the dialog exists, and a redirect would need its own page and way back.
  - **The colours written in the kernel's CSS.** Not taken: no colour is written outside a theme, and VM Website's theme has these three under the same names.
- **Consequences:**
  - The kernel is `0.1.0-dev.6`. There is no migration. **A site with a theme of its own adds the three tokens,** or its Google button has no fill.
  - The sign-in pages wait for the list of providers before they draw their ways in, so no button moves the form. A list that can't be read is no buttons, and every other way in works.
  - **The owner's page for the keys, Settings › Sign-in** (SPEC 14.2), came in a PR of its own, right after (#275): a card per provider, drawn as Settings › AI's key is, since no board draws it. It says where the keys in use come from, with the host's client id when the host's pair is in use, shows the redirect address to copy, saves a pair after a recent sign-in, and asks before it removes one. Only the owner has the tab (`kernel.oauth.manage`). The host's `OAUTH_GOOGLE_*` pair switches Google on without it.
- **See:** decisions 0095 (the backend), 0103 and 0104 (the pages' other parts), and 0098 (the account's pages).
