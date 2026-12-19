---
feature: The sign-in pages - a site's own parts, Create an account's extras, Send it again, and Google's two asks
status: approved
approved: 2026-12-17, the owner ("All recommended": §8's seven answers)
plan: dev plans/done/2026-12-17-next-session-m5f-signin-pages.md (§4, 2); VM Website's ask, its dev plans/2026-12-12-ask-signin-invites.md (SI12 to SI17, SI21) and 2026-12-12-k2-signin-boards.md (KS1, KS2)
pr: #266 (this contract), #270 (A), #271 (B and C), #272 (D)
---

# Contract: the sign-in pages, past today's seams

Four parts, A to D. Each stands alone, built in three PRs (§4). §8 has the owner's answers. The look itself (SI1 to SI11) changes no seam and isn't here.

## 1. Goal

- **A.** A site puts its own mark, art, words and footer on the sign-in pages.
- **B.** Someone making an account can give their name and ask for the news there, and confirms both with one click in one email.
- **C.** Someone whose confirmation email didn't come presses "Send it again" and gets a new link.
- **D.** Google is offered on Create an account too, and someone whose Google sign-in ran out sees a page, not code.

## 2. Interfaces

### A. `defineSite`'s `signIn` (SI12 to SI15)

Beside `accountPages`, every part optional; what a site leaves out stays as today.

```ts
signIn?: {
  /** Beside the site's name, in a 36px box. Today: Settings › Site's logo. */
  mark?: ComponentType;
  /** Beside the form on a wide window: a picture on this site, drawn round at 520px over the glow, and a line under it. */
  art?: { src: string; words?: string };
  /** Create an account's heading and lead. */
  signUp?: { title: string; lead: string };
  /** The footer's words after "© <this year>". Today: the site's name. */
  copyright?: string;
};
```

- `defineSite` refuses an `art.src` that isn't a path on this site or an https address, empty words, and a `mark` that isn't a component, as it refuses a bad `accountPages`.
- The picture is decoration (`alt=""`); `words` is real text, in the display face (800 at 34px, capitals, 18px below). Both go under 980px, as the art does now.
- `mark` draws inside the link home, hidden from screen readers, since the name beside it says it. One that fails to draw is left out, and the page stays.
- The kernel reads it through `KernelSetup.signIn`, set by `mountApp` and the tests' `renderApp`. `SiteAuthParts` is the type's name.

### B. Create an account's extras (SI16, SI17)

- **`POST /api/auth/sign-up` `{email, password, name?, news?}`.** `name` by the Profile page's rules (`names.clean_name`: one line, 120 characters), 422 `kernel.invalid_request` for one it refuses. `news` is a boolean, false by default. The answer is still 202 `{"status": "check_email"}`.
- **An address that has an account:** the same answer and the same notice. Its name is never touched, and `news` is dropped.
- **`news` waits on the confirmation link** (`auth_token.data`, so nothing is kept for an address never confirmed). Pressing that link emits **`auth.news.requested` v1 `{user_id, email, name}`**. A new link carries the wish over. **Nothing else that confirms the address emits it:** a password reset, an accepted invite and a changed address prove whose mailbox it is, but their emails never mention the news, and someone else may have asked for it.
- **campaigns hears it** and subscribes the address at once, with no second email: the link proved it. One set aside stays set aside.
- **The mail says so:** with `news`, the first link goes out as `kernel.verify_email_news` and every later one as `kernel.verify_email_again_news`, each of which adds "Confirming also signs you up for our news. You can stop it from any email." Someone else may have ticked the box for them.
- **The box is campaigns' own,** through a new slot: **`auth.sign_up`**, `{ id, lazy }`, its part given `{ news: boolean, onNews(next: boolean): void }` and drawn under the password. campaigns draws "Send me news and releases" while `useNewsletterOn()`, never ticked. So the kernel names no module, and a site without campaigns has no box.
- **Name** is the form's first field, `autocomplete="name"`, with no "(optional)" on the board; its hint says "The name people see on what you post. You can leave it out."

### C. Send it again, after signing up (SI21)

- **No new route.** The button posts the same form again. `POST /api/auth/sign-up`, for an address whose account is **unconfirmed** and whose password **matches**, voids the last link and mails a new one (`kernel.verify_email_again`, or its news version), with the `news` of the form just sent. Within 60 seconds of the last it sends nothing. Every other address with an account gets today's notice.
- **The answer and its time stay the same:** one Argon2 run either way, hashing for a new address and checking for one with an account.
- The page's toast: "Another link is on its way." It never says whether one was sent. The password stays in the page's memory only, until they leave it.

### D. Google (`k2-oauth.md`'s items 9 and 10)

- **KS1.** `/sign-up` draws the provider buttons too, over its form, with "or" between. The callback already makes an account while the site is open, and goes to `/sign-in?oauth=closed` when it isn't. `?next=` comes along. The name is Google's, and the news box isn't asked there.
- **KS2.** A browser opening a page (`Accept` has `text/html`) that meets a refusal is sent on (302). Anything else still gets today's JSON and status, so the contract suite's 400s stand.

| Refusal | A browser goes to |
| --- | --- |
| Callback: 400 `auth.oauth_state_invalid` | `/sign-in?oauth=failed` |
| Start: 404 `auth.oauth_provider_unknown` | `/sign-in?oauth=failed` |
| Start with `link=1`: 401 not signed in | `/sign-in?next=/account` |
| Start with `link=1`: 403 for step-up, an unconfirmed address or another site's page | `/account?oauth=failed` |
| Either: 429 | `/sign-in?oauth=failed` |

The addresses are fixed: nothing from the request is put in them.

## 3. Data

No migration. `auth_token.data` gains `{"news": true}` on a `verify_email` row. campaigns' `source` gains `sign-up`.

## 4. Files and order

| PR | What | Where |
| --- | --- | --- |
| 1 | A | `kernel/web/src/modules.ts`, `auth/AuthFrame.tsx`, `auth/SignUp.tsx`, `auth/auth.css`, `app/mount.tsx`, the site template's `site.ts`; decision 0103 |
| 2 | B and C | `kernel/tests/contract/test_auth_contract.py` first; `auth/sign_up.py`, `auth/resets.py`, `auth/mails.py`, `kernel/events.py`; `slots/types.ts`, `auth/SignUp.tsx`; campaigns' `events.py`, `service.py` and web; decision 0104 |
| 3 | D, with step 9's web | `auth/oauth_routes.py`, `auth/SignIn.tsx`, `auth/SignUp.tsx`, `account/`; decision 0111 |

Each steps the kernel's dev build (decision 0102), from `0.1.0-dev.4`. SPEC 8 (A, and B's slot), 11 (the event), 14.2, 14.6 and 14.7 change with them.

## 5. Conventions this follows

`accountPages` (decision 0098) for A; contact's news box and `contact.news.requested` (`campaigns/events.py`) for B; decisions 0020 and 0023 for C, and 0095 for D; the `auth-threat-model-checklist` skill.

**The threats, and the test that closes each** (all new, written first):

| Threat | What holds it |
| --- | --- |
| The extras say whether an address has an account | The same status, body and time with a name and `news`, known address or not |
| Signing up renames someone | An existing account's name is unchanged, confirmed or not |
| Signing someone else up for news | Nothing until they press a link whose own email says what it does; a reset, an invite or a changed address confirms them without it |
| Send it again floods an inbox | 60 seconds apart and 3 in 15 minutes to one address; 5 sign-ups an hour per browser address, as now |
| Send it again tells a guesser their password is right | The same answer and time; only the mailbox sees which mail came |
| Someone claims an address with their own password, then asks for links | No more than today's first link does: the owner's own sign-up has another password, so it gets the notice |
| KS2's redirect sent elsewhere | Fixed addresses; the state is still checked first, and nothing else happens |

## 6. Non-goals

- A site drawing a whole sign-in page itself, or rewording every kernel screen.
- Rewording "Sign in", "Reset password" or the mails' landings.
- Name or news for an invited person's page, or after Google.
- A news box on a site without campaigns.

## 7. Acceptance

- **A:** Vitest for each part given, left out and refused; `auth-boards.spec.ts` measures the mark, the art's line and the footer at 1440 and 390; axe in both themes.
- **B and C:** the contract suite's rows above; a reset, an accepted invite and a changed address each confirm an address that has `news` waiting and emit nothing; every email whose link carries `news` says so; campaigns' test that one link both confirms and subscribes, and that a set-aside address stays out; Playwright from the form to the Subscribers tab.
- **D:** the contract suite unchanged and green; new tests that `Accept: text/html` gets each address in the table.
- **Live:** VM Website measures each PR against its Auth board before it lands.

## 8. Open questions

None. The owner's answer (2026-12-17) was "All recommended". The other options, with their pros and cons, are in this file at d4094caa (#266).

1. **A site's mark, art and words** come from its code, `site.ts`, not Settings › Site.
2. **What a site may change** is the fixed parts in §2's A, not components of its own for the whole panel.
3. **Name** on Create an account is asked, never required.
4. **"Send me news and releases"** takes one confirmation for both the account and the news.
5. **"Send it again"** posts the same form again, and a matching password gets a new link. There is no public route for it (decision 0023 stands).
6. **KS1:** Google is on Create an account and on Sign in.
7. **KS2:** a browser refused goes back to Sign in, with "Signing in with Google didn't finish".

## Changes after approval

Made while building; none changes an answer in §8.

1. **`art.src` takes an imported picture too** (A). Vite writes one under 4 KB into the code as a `data:image/` address, in a build and not in dev, so a refusal would have passed in dev and stopped the built site. In an `<img>` it can't run a script.
2. **`copyright` with a © in it is refused** (A): the page writes the © and the year, and the footer would have said them twice.
3. **The glow behind the art is cut at the page's edge** (with A; VM Website's SI22). It is wider than the art, so from 985 to 1275 px wide the pages scrolled sideways.
4. **A route to ask for a recent sign-in** (D): `POST /api/auth/step-up/recent`, 204 or 403 `auth.step_up_required`, changing nothing. Connecting leaves the site, and the step-up dialog opens only on a refused write, so without it the person would be sent back to `/account?oauth=failed` with no way to confirm.
5. **Any refusal of a link** goes to `/account?oauth=failed` (D): a provider not on and the limit too, where §2 had `/sign-in?oauth=failed` for those. Whoever starts a link is signed in, and Sign in sends them to their account anyway, with the same notice.
6. **Google's three colours are required theme tokens** (D), `color.provider.google-*`, under the names VM Website's theme already has. The kernel writes no colour outside a theme.
