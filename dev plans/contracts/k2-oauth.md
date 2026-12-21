---
feature: K2 step 9, signing in with an outside provider (OAuth 2.0 and OpenID Connect; SPEC 14.2 and 14.3)
status: approved
approved: 2026-12-07, the owner ("Approve as written", with §8's three answers)
plan: decision 0029 (steps 9 and 11 before the site's launch); the owner's "Step 9 contract now", 2026-12-07
pr: #235 (the backend); #272 (the web, with `signin-pages.md` part D)
---

# Contract: K2 step 9, outside sign-in

## 1. Goal

A person signs in, or signs up where the site's mode allows, with an outside provider the site has switched on (Google in step 9; Apple, Microsoft, GitHub and Discord each a small PR after), and links or unlinks providers on their account, with no way to take over someone else's account (SPEC 14.2's OAuth, 14.3). The 11 OAuth cases of the contract suite pass (14.13's items 8 and 9).

## 2. Interfaces

All under `/api/auth/oauth`, the kernel's; `{provider}` is a provider's id: `google` in step 9 (`apple`, `microsoft`, `github`, `discord` after); `test` only in the harness.

- `GET /providers` → `{providers: [{id, name}]}`: those switched on, for the sign-in page. Public.
- `GET /{provider}/start?next=&link=` → 302 to the provider's authorize URL: authorization code with PKCE (S256), a `state`, a `nonce` for OpenID providers, `redirect_uri` exactly `SITE_URL` + `/api/auth/oauth/{provider}/callback`. Sets `__Host-mf_oauth`, 10 minutes, HttpOnly, binding the state to this browser. `link=1` needs a signed-in session with step-up (14.4). 404 `auth.oauth_provider_unknown` for one not on. Rate-limited as sign-in is (14.6).
- `GET /{provider}/callback?code=&state=` (Apple's, after: a cross-site `POST`, `response_mode=form_post`) → the state is checked first: missing, unknown, used, expired or another browser's is 400 `auth.oauth_state_invalid`, and nothing else happens. Then the code is exchanged with the verifier, and an OpenID provider's ID token checked for issuer, audience, expiry, nonce and signature against its published keys (GitHub's, after: the verified primary address from its emails API). Then, 302:
  - **a known identity** (provider + subject) signs its account in, through the second-factor step when the account has a factor, as a password does; `last_used_at` set;
  - **an unknown one whose address the provider verified, matching an account whose address is verified**, is linked and signs in, audited and mailed (`auth.identity_linked`);
  - **an unknown one matching an account where either address is unverified** links nothing: `/sign-in?link={provider}` (sign in the usual way, then link);
  - **an unknown one matching no account** signs up under the site's mode (`sign_up_mode`): open makes a `member`, its address verified only if the provider says so; invite-only and closed go to `/sign-in?oauth=closed`;
  - **a link** (`link=1` in the state) attaches to the signed-in account; 409 `auth.oauth_identity_taken` if another account has it (now `next` with `oauth=taken`: "Changes after approval", item 8).
  - `next` is kept only when it's a path on this site, else `/`.
- `GET /api/auth/identities` → `{items: [{id, provider, email, created_at, last_used_at}]}`, the signed-in account's.
- `DELETE /api/auth/identities/{id}` → 204 with step-up; 409 `auth.last_sign_in_method` unless a password, a passkey or another identity remains. Audited and mailed (`auth.identity_unlinked`).
- **Python:** `kernel/backend/kernel/auth/oauth.py`: `Provider` (frozen dataclass: `id`, `name`, `openid: bool`, `authorize_url`, `token_url`, `issuer | None`, `jwks_uri | None`, `userinfo_url | None`, `scopes`), `PROVIDERS`, `providers_on(config) -> list[Provider]`; routes in `auth/oauth_routes.py`. Authlib is the client (SPEC 14.2), through an httpx transport the tests replace, as payments' Stripe calls are.
- **Web:** the sign-in page's provider buttons (`GET /providers`) under its passkey button; the account page's Connected accounts card (link, unlink with step-up). Drawn to VM Website's boards, drawn first: the backend is built meanwhile.
- **Harness:** `harness/oauth_fake.py`, a `test` provider with its own keys and JWKS; `POST /api/_test/oauth/grant {provider, subject, email, email_verified, name?}` → `{code}`, as the contract suite already calls it.

## 3. Data

- `auth_identity` as it is (`kernel_0002`): provider, subject, email, `email_verified`, `last_used_at`. No provider access token is kept (14.2): no module needs one.
- `auth_token` gains the purpose `oauth_state`: migration `kernel_0018_oauth_state.py` widens `purpose_known`. Its row: the state's keyed hash, 10 minutes, used once; `data` `{provider, next, link_user_id, browser}` (`browser` the keyed hash of `__Host-mf_oauth`'s value), and the PKCE verifier and nonce sealed (`kernel.crypto.seal`).
- Apple sends the name only once: saved to `auth_user.name` at the first sign-in when the account has none.

## 4. Files

`kernel/backend/kernel/auth/oauth.py`, `auth/oauth_routes.py`, `auth/models.py` (the purpose), `kernel/migrations/0018_oauth_state.py`, `auth/mails.py` and the two mail templates, the Settings section `kernel.oauth` (each provider's client id and its secret, sealed, saved after a recent sign-in, the owner's alone, as payments' key, decision 0086; `OAUTH_GOOGLE_CLIENT_ID` and `OAUTH_GOOGLE_CLIENT_SECRET` the fallback, a saved value winning, as the AI key, decision 0058; the redirect address shown to copy), `harness/oauth_fake.py`, `harness/testing.py`; web `kernel/web/src/auth/` (sign-in) and `account/` (the card); `requirements*.txt` (Authlib, hashed); SPEC 14.2, 14.3 and 14.4 (linking and unlinking need step-up), `docs/HOST-VARIABLES.md`, `docs/TESTING.md`, a decision record.

## 5. Conventions this follows

`CLAUDE.md` (Rules: auth starts from 14.13's tests; no secrets); payments' outside calls through a replaceable transport (decision 0086); `auth/ceremonies.py`'s one-time challenge (decision 0028); `auth_token`'s single-use redeem (`auth/tokens.py`); skills `auth-threat-model-checklist`, `alembic-migration-safety`.

## 6. Non-goals

- Keeping or refreshing a provider's access token for its API.
- Native apps (14.14), phone codes, SAML or enterprise sign-in, a hosted sign-in widget.
- A provider skipping the second factor: an outside sign-in is one factor.
- Making a provider's app (Google Cloud, Apple Developer and the rest): those accounts are the owner's.

## 7. Acceptance

- `kernel/tests/contract/test_auth_contract.py`: the 11 OAuth cases lose `@not_built` and pass (unverified never links, twice; links to a verified account; a bad state, three ways; another browser's state; a state works once; `next` stays on the site, three ways).
- New, `kernel/tests/test_oauth.py`: an ID token with the wrong issuer, audience, expiry, nonce or signature is refused; GitHub's verified primary address only; a known identity with a second factor goes to the second-factor step; each sign-up mode; link needs step-up and is refused for another's identity; unlinking the last method is refused; link and unlink audited and mailed; an Apple name kept once.
- Vitest for the buttons and the card; Playwright through the fake provider's own authorize page, both themes, axe.
- Live: one switched-on provider signs in on staging, with the owner's keys.

## 8. Open questions

None. The owner's answers, 2026-12-07: **Google now, the rest after** (one small PR each; Apple's cross-site POST its own); **keys in admin Settings with the host variables as a fallback**; **VM Website draws the buttons and the Connected accounts card first**.

## Changes after approval

Written 2026-12-08 with the backend (decision 0095). Items 4 and 8 change outcomes §2 names, and the owner chose both on 2026-12-08; the rest fill gaps §2 left.

1. **`providers_on(db)`**, not `providers_on(config)`: the saved keys are settings, read from the database. `Provider.issuer` is `issuers`, a tuple: Google writes its issuer two ways (`https://accounts.google.com` and `accounts.google.com`).
2. **The second-factor step** is `/sign-in?oauth=second_factor#challenge=…&methods=…&next=…`: the fragment, which no server or `Referer` sees, holds what sign-in's JSON answer holds; the page sends it on to `POST /sign-in/second-factor`.
3. **A third landing, `/sign-in?oauth=failed`** (`next` with `oauth=failed` for a link): the person cancelled at the provider, the provider refused the code, the ID token didn't hold up, or the account can't sign in. Each is audited with its reason. A wrong state stays the 400 §2 names.
4. **An unverified provider address makes no account** (`/sign-in?oauth=unverified`), where §2 had it sign up unverified. The threat review found the takeover: the identity is a way in added before the address is proven, which SPEC 14.3 forbids, and whoever proves the address later (a reset, the verification link) inherits an account a stranger's provider still signs in to. A link started from another site's page is refused too (403 `kernel.cross_site_write`).
5. **The name** is kept at an identity's first use for every provider, when the account has none, in `auth_user.display_name` (§3 wrote `name`).
6. **The keys' routes** are `GET /api/kernel/admin/oauth` and `PUT` and `DELETE /api/kernel/admin/oauth/{provider}`, for a new permission, `kernel.oauth.manage`, granted to no role (the owner's alone, as §4 asks).
7. **§7's GitHub and Apple rows** (the verified primary address, the name kept once from Apple) are tested with those providers' changes; step 9 tests the name through the `test` provider. §7's Vitest and Playwright come with the web, after VM Website's boards (VM Website, 2026-12-08: not drawn yet).
8. **A link refused because another account has the identity** goes back to `next` with `oauth=taken`, audited, where §2 named a JSON 409: on a browser navigation, a page that can say why reads better than raw JSON. The owner chose it on 2026-12-08, and kept item 4's refusal.

The owner approved two more on 2026-12-17 (`signin-pages.md`, part D, which has their detail; they're built with step 9's web):

9. **Google on `/sign-up` too** (KS1), over the form, with `?next=` carried along. §2 named the sign-in page only. The callback is unchanged.
10. **A browser refused at `/start` or `/callback` gets a page, not JSON** (KS2): a 302 to a fixed address, for a request whose `Accept` has `text/html`. Anything else still gets §2's JSON and status, item 3's 400 for a wrong state among them.

The owner chose Discord to follow Google on 2026-12-19 (decision 0112, which has the detail). One item fills a gap §2 left:

11. **Discord isn't read as an OpenID provider.** Its OpenID document exists, but its docs name no ID token's claims, so who signed in is read from `/users/@me` (scopes `identify email`) with the access token the exchange gave, never kept: `id` (digits) the subject, `email` verified only when `verified` is JSON's `true`, `global_name` else `username` the name. §7's rows hold for it through the harness's `FakeDiscord`, with an answer that doesn't hold up refused (`user_refused`, `user_unreadable`, `user_id`, `user_failed`), and an account with no address at all (one made with a phone alone) refused as `no_email`, as for any provider. Its button is words alone until a board draws Discord's mark.

The owner chose GitHub after Discord on 2026-12-20 (decision 0113, which has the detail). One item fills a gap §2 left:

12. **GitHub is an OAuth app, read through its REST API.** Its token endpoint takes the client's id and secret in the form's body, so a provider names how its client proves itself (`token_auth`). Who signed in is `/user` (scope `user:email`) with the access token the exchange gave, never kept: `id`, a positive integer below 2^63 (int64), the subject, kept as digits; `name`, else `login`, the name. `/user` refused, unreadable or failed is `user_refused`, `user_unreadable` or `user_failed`, and an `id` that isn't such a number is `user_id`. The address is the one `/user/emails` marks `primary`, its list read 100 at a time until the primary is found, ten pages at most, verified only when its `verified` is JSON's `true`; `/user`'s own `email`, the public one, and every other address in the list never count (§7's GitHub row). No primary address is `no_email`; the list refused or unreadable is `emails_refused`, `emails_unreadable` or `emails_failed`. Its button is words alone until a board draws GitHub's mark.

The owner set the last two aside on 2026-12-20 (decision 0114):

13. **Apple and Microsoft wait until the owner asks for them.** Setting up their apps is the cost (Apple's paid membership and six-month signed secret; Microsoft's registration and its untrusted `email` claim). Step 9 is done when Google, Discord and GitHub sign in on staging. §7's Apple rows and the Apple lines in §2 stay for when Apple comes, each provider its own PR, tests first.
