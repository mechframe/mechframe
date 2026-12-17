---
feature: The sign-in pages - a site's own parts, Create an account's extras, Send it again, and Google's two asks
status: draft
approved: —
plan: dev plans/2026-12-17-next-session-m5f-signin-pages.md (§4, 2); VM Website's ask, its dev plans/2026-12-12-ask-signin-invites.md (SI12 to SI17, SI21) and 2026-12-12-k2-signin-boards.md (KS1, KS2)
pr: #266 (this contract)
---

# Contract: the sign-in pages, past today's seams

Four parts, A to D. Each stands alone, so a "no" to one leaves the rest. §8 has the owner's choices, each with its pros and cons. The look itself (SI1 to SI11) changes no seam and isn't here.

## 1. Goal

- **A.** A site puts its own mark, art, words and footer on the sign-in pages.
- **B.** Someone making an account can give their name and ask for the news there, and confirms both with one click in one email.
- **C.** Someone whose confirmation email didn't come presses "Send it again" and gets a new link.
- **D.** Google is offered on Create an account too, and someone whose Google sign-in ran out sees a page, not code.

## 2. Interfaces (as recommended in §8)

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

### D. Google (changes to `k2-oauth.md`, which takes them as its items 9 and 10 once approved)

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

The first option of each is the recommendation.

**1. Where does a site give its mark, art and words?**

| | Pros | Cons |
| --- | --- | --- |
| **In its code, `site.ts`** | Beside the header, footer and account pages it already gives; checked when the site builds; a drawn mark works | Changing a word needs a deploy |
| In Settings › Site | You change it yourself, at once | More settings for every site; the mark must be a picture; it can drift from the site's own header, which is code |

**2. How much may a site change there?**

| | Pros | Cons |
| --- | --- | --- |
| **Fixed parts: mark, art, its line, Create an account's words, the footer** | Sizes, phone layout and accessibility stay the kernel's, tested once; a kernel update can't break them | Only these parts |
| The site's own components for the whole side panel and footer | Anything can be drawn | Each site tests its own sign-in page; a mistake there can stop people signing in |

**3. Name on Create an account?**

| | Pros | Cons |
| --- | --- | --- |
| **Asked, not required** | The same rule as the Profile page; nobody is stopped; other apps' calls still work | Some accounts have no name until they add one |
| Required | Every comment and message has a name | One more thing to fill in before joining; breaks any caller that sends only an email and password |
| Not asked | Nothing to build | Against your pick for the board; people find Profile later, or never |

**4. "Send me news and releases"?**

| | Pros | Cons |
| --- | --- | --- |
| **One confirmation for both** | One email, one click; nothing kept for an address never confirmed | A new event and slot, and a small campaigns release |
| campaigns' own sign-up, sent beside it | Almost nothing to build | Two emails at once, two clicks; many will press only one |
| No box | Nothing to build | Against your pick for the board; fewer sign-ups for the news |

**5. "Send it again" after signing up?** Today only someone signed in can ask for a new link, and signing up again mails "you already have an account".

| | Pros | Cons |
| --- | --- | --- |
| **The same form, sent again: a matching password gets a new link** | No new public route; only the person who made the account can ask | Works only while that page is open; counts toward the 5 sign-ups an hour from one connection |
| A public "send me a new link" for any address | Works later, from any page | Anyone can aim it at anyone's inbox; decision 0023 turned it down for that |
| No button: "Sign in, and ask for a new one from your account" | Works today, with a change of words | More steps, and not what the board draws |

**6. KS1: Google on Create an account too?** VM Website relays this as your pick; the contract you approved names the sign-in page only.

| | Pros | Cons |
| --- | --- | --- |
| **Both pages** | A new visitor sees it where they start; as your board draws it; no server change | Those people skip the Name and news fields |
| The sign-in page only | As approved; one place to look after | Someone on Create an account never learns Google works |

**7. KS2: what does someone see when Google's sign-in is refused, for example after 10 minutes there?**

| | Pros | Cons |
| --- | --- | --- |
| **Back to Sign in, with "Signing in with Google didn't finish"** | The screen is drawn already; programs still get the 400; small to build | The browser's record shows a redirect, not a 400 |
| A page of its own, keeping the 400 | The status stays exact | A new page to draw and serve from an API address; more to test |
| Leave it | Nothing to build | People read raw code |
