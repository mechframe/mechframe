---
feature: K2 step 10, invites (SPEC 14.7), then API keys (SPEC 14.9)
status: approved for part A, invites; part B, API keys, is a draft that waits (§8, 6)
approved: 2026-12-12, the owner ("All recommended": §8's ten answers)
plan: decision 0029 (invites before API keys); the owner's go for this step, 2026-12-11
pr: #251 (this contract), #253 (A)
---

# Contract: K2 step 10, invites and API keys

Two parts, each its own PR: **A, invites**, then **B, API keys**. A is approved and built now. B waits for the first thing that needs a key (§8, 6): it's the design to start from then, and its questions 7 to 9 are confirmed with the owner before it's built.

## 1. Goal

- **A.** Staff invite someone by email, with their role already chosen. The person opens the link, picks a password and has an account with that role. Today an editor or an artist has to sign up as a member first, which a closed or invite-only site refuses.
- **B.** A program (an automation, an agent) calls the site's API with a key that opens only what its maker picked, until it ends or is revoked.

**What's there already (the census):**

| Piece | State |
| --- | --- |
| `auth_token`'s purpose `invite` | In the table's CHECK since `kernel_0002`; nothing writes one |
| `POST /api/auth/sign-up`'s `invite` field | Read by nothing; an invite-only site answers 403 `auth.invite_required` to everyone |
| Who may grant which role | Built: `roles._may_grant` (decisions 0013 and 0045), for a person who has an account |
| `auth_api_key` and its model `ApiKey` | The table since `kernel_0002`; no route, and no code reads a key |
| What a request with a key looks like | **Not specified anywhere**: no header, and no rule for which routes take one (§2 B closes this) |
| `auth_token`'s clean-up | None: rows go only with their account. An invitee has no account, so their address would stay for good (§2 A closes this) |
| Screens | VM Website's `AdminPeople` board draws the Invites tab. Nothing draws the page an invitee lands on, or any key screen |
| Log redaction | `kernel.redact` already hides a whole `mf_live_…` key (run of 32 token characters); a test will hold it there |

## 2. Interfaces

### A. Invites (`kernel/backend/kernel/auth/invites.py`, new)

**Staff's routes.** All behind the admin gate (staff, with a second factor).

| Route | Permission | Answer |
| --- | --- | --- |
| `GET /api/auth/admin/invites?cursor=&limit=` | `auth.user.manage` | 200 `{items: [Invite], next_cursor}`, newest first: those waiting, and those that ended unused in the last 30 days |
| `POST /api/auth/admin/invites` `{email, role}` | §8, 3; **step-up** | 201 `Invite`, the mail queued |
| `POST /api/auth/admin/invites/{id}/resend` | as sending; **step-up** | 200 `Invite`: a new link for 7 days, and the old link stops working. Whoever resends becomes the inviter |
| `DELETE /api/auth/admin/invites/{id}` | as sending | 204, the link dead. No step-up: it only takes away |

`Invite` is `{id, email, role, invited_by: {id, name} | null, sent_at, ends_at, status: "waiting" | "ended"}`.

Refusals when sending, in this order:
- 422 `auth.role_unknown`, and for `owner` 422 `auth.invite_not_owner`: an owner is made in People, never by a link in a mailbox.
- 403 `auth.role_not_yours`: the inviter doesn't hold every permission the role carries. `member` needs none. The same rule holds for resending and revoking.
- 409 `auth.invite_has_account`: the address has a confirmed account (§8, 5). Only staff who can already search People see this.
- 409 `auth.invite_waiting`: a live invite to this address exists. Resend or revoke it. One that ended is replaced.
- 503 `kernel.mail_off`: the site sends no mail (`config.mail_adapter` is blank outside DEBUG), so nobody is told "sent" when nothing went.
- 429: past 20 sends and resends an hour for one account, or 3 mails to one address in 15 minutes.

**The invitee's routes.** Public, 10 a minute per IP each. The token goes in the body, never in a URL the server logs.

- `POST /api/auth/invites/read` `{token}` → 200 `{email, role, role_name, ends_at}`. It changes nothing.
- `POST /api/auth/invites/accept` `{token, password}` → 200 `{"status": "invite_accepted"}`. It signs nobody in, as a reset doesn't; the page goes to sign-in with the address filled in.
- Both answer 400 `auth.token_invalid` for a token that was never issued, is used, revoked or ended, or whose invite no longer holds (below). Accepting also answers 422 `auth.password_rejected`, the link still working.

**Accepting, in one transaction:**
1. The inviter's row is locked and judged again. They must be `active` and still allowed to grant this role. An invite is worth what its sender could do now, as a key is (decision 0013).
2. The role's row is share-locked, and the token redeemed by one UPDATE. Two requests with one link make one account.
3. The account is made with its address **verified**, since the link reached that mailbox and nothing else shows the token (§8, 2). It gets `member` and the invited role, with `granted_by_id` the inviter.
4. `auth.user.created`, `auth.user.verified` and, for a role beyond `member`, `auth.user.role_changed` are emitted. It's audited.

**An unconfirmed account already at the address** is claimed, as a reset claims one (decision 0022): whoever signed up there first never proved the address. Its password is replaced, its name cleared, its sessions ended, its live codes and links voided, its address verified, and the role granted. This happens only while it's `active`, holds no role but `member`, and has no passkey, confirmed TOTP or linked provider. Anything else answers 409 `auth.invite_has_account` and changes nothing.

**What ends an invite early:**
- It's revoked or resent.
- The inviter is suspended: `moderation.suspend` voids their invites, so restoring them revives none.
- The inviter's account is deleted: the rows go by cascade.
- The role is deleted: `roles.delete_role` voids its invites inside its own lock.

**Keeping.** `kernel.prune_invites`, nightly, deletes every invite 30 days after its `expires_at`. Deleting an account also deletes invites sent to its confirmed address.

**Mail.** `kernel.invite`: the site's name, the role's name, the inviter's name if they have one (never their address), the link `/auth/invite?token=…` and its 7 days. It's queued sealed.

**Audit.** `auth.invite.sent`, `auth.invite.resent`, `auth.invite.revoked`, `auth.invite.accepted`, each with `details: {role}` and target `("auth.invite", id)`. The address never goes in.

**Web.**
- `/admin/people/invites`: the board's tab, with the form (email, role, Send invite) and the table (Waiting for, Role, When, Resend, Revoke). `?role=<id>` picks the role. Roles the server would refuse aren't offered (`whyNotGrant`). "Invite someone" on People and Roles opens it.
- `/auth/invite`: a landing in `Landings.tsx`, read through `useAddressToken`. It shows the address and the role, asks for a password, and acts only on its button.
- Settings › Site: the sign-up switch stays as drawn. Its words for `invite` and `closed` now say that people you invite can still join (§8, 4).

### B. API keys (`kernel/backend/kernel/auth/api_keys.py`, new)

**The key.** `mf_<live|test>_<id>_<secret>`: the id is 8 characters of `a-z0-9`, so it never holds the separator, and the secret is `secrets.token_urlsafe(32)`. Only the secret's SHA-256 is kept.

**Sending one.** `Authorization: Bearer mf_…` and nowhere else: never a query, a cookie or a body. With a key present the cookie is ignored.

**Routes that take one** say so: `require_permission("blog.post.edit", api_key=True)` (§8, 8). Every other route never reads the header, so a key there is simply not signed in (401). The kernel refuses `api_key=True` when the app starts on a route that also asks for step-up, and on any `auth.*` permission. A key therefore can't sign in, step up, read an account, invite, change roles or make keys.

**Each use checks, every time:**
- *The key:* its id exists, its secret matches (constant time, with a dummy comparison for an unknown id), it's neither revoked nor ended, its prefix is this deploy's (§8, 9), and its maker is `active`, still staff and still has a second factor. Any of these failing gets the same 401 `auth.api_key_invalid`.
- *The permission:* it's in the key's scopes **and** its maker holds it now. Else 403 `kernel.forbidden`.

**Inside the route** the key's scopes keep holding. `permissions.can` reads them from a context variable the dependency sets, so a module's own `can(...)` further in can't use a permission the key wasn't given.

**Limits.** 120 requests a minute per key; 10 wrong keys a minute per IP, then 429 before any lookup. `last_used_at` is written at most once a minute.

| Route | Who | Answer |
| --- | --- | --- |
| `POST /api/auth/api-keys` `{name, scopes, expires_in_days?}` | **step-up** first, then §8, 7 | 201 `{key, id, name, scopes, expires_at}`, the only time `key` is shown. 1 to 365 days, 90 by default, never "no end". At least one scope, each one held by the maker and taken by some route (422). 20 live keys a person (409 `auth.too_many_api_keys`) |
| `GET /api/auth/api-keys` | signed in | 200 `{items: [{id, name, hint: "mf_live_ab12cd34_…", scopes, created_at, expires_at, last_used_at}]}`, one's own |
| `DELETE /api/auth/api-keys/{id}` | signed in | 204, one's own; 404 `auth.api_key_not_found` |
| `GET` and `DELETE /api/auth/admin/api-keys[/{id}]` | §8, 7 | Everyone's, each with its maker |

**Mail:** `kernel.api_key_created`, to the maker (SPEC 14.6): the key's name, its scopes' words, its end and where to revoke it. **Audit:** `auth.api_key.created` and `auth.api_key.revoked`; and `audit.record(..., request=)` adds `details.api_key` (the 8-character id) to whatever a key does, under its maker as actor.

**A password change or reset leaves keys working**, so a machine doesn't stop when a person changes a password. The mail, the list and a suspension are the answers to a key someone else made.

## 3. Data

| Table | Change | Migration |
| --- | --- | --- |
| `auth_token` | `uq_auth_token_live_invite`, unique on `(email_normal)` `WHERE purpose = 'invite' AND used_at IS NULL`: one waiting invite per address | `0022_invites.py` (`kernel_0022`, after `kernel_0021`) |
| `auth_role_permission` | B, if §8, 7 is (a): `auth.key.manage` for `admin` | `<next>_api_keys.py`, the kernel's next free number when it's built (`kernel_0023` went to decision 0115) |

An invite is an `auth_token` row: `user_id` the inviter (NOT NULL for this purpose by the service), `email_normal` the invitee's address, `data` `{email, role}` (the address as typed, and the role's id), and 7 days. A resend rewrites the row's hash and dates, so its id stays. `auth_api_key` doesn't change. Both downgrades are safe.

## 4. Files

- **A, backend:** `auth/invites.py` (new), `auth/roles.py` (`may_grant` shared, `delete_role`), `auth/mails.py`, `auth/sign_up.py` (the unused `invite` field goes), `auth/deletion.py`, `moderation.py`, `audit.py`, `app.py`, the migration.
- **A, web:** `admin/People.tsx` and a new `admin/Invites.tsx`, `admin/Roles.tsx`, `admin/Site.tsx`, `admin/actions.ts`, `auth/Landings.tsx`, `auth/SignUp.tsx`'s words, the kernel's routes.
- **B, backend:** `auth/api_keys.py` (new), `auth/dependencies.py`, `auth/permissions.py`, `access.py` (the route audit), `audit.py`, `auth/mails.py`, `auth/exports.py` (the maker's own copy lists their keys), `kernel.json`, the migration. **Web:** a Settings tab, per §8, 7 and 10.
- **Both:** `docs/contracts/auth-api.md`, SPEC 14.1, 14.6, 14.7, 14.9, 14.11 and 14.13 with the change log, decision 0099, `docs/COMMANDS.md`'s generators, `docs/progress.json`.
- **The kernel's build** steps to `0.1.0-dev.2` with A (decision 0102, once #250 is in). A adds nothing a module calls, so it gets no `ADDED` row in `tests/test_kernel_requires.py`. B steps it again and adds one, for `api_key=True`.

## 5. Conventions this follows

- `CLAUDE.md` Rules; SPEC 14.13's tests first; skills `auth-threat-model-checklist` and `alembic-migration-safety`.
- `auth/tokens.py` (keyed hash, one-UPDATE redeem), `auth/resets.py` (claiming an unproven address), `auth/roles.py` (who may grant, and the lock order: accounts, then roles, then tokens), `auth/deletion.py` (a nightly job in batches).
- Lifted: single use, the address bound to the invite and consuming it inside the account's transaction, from Basefra.me's `auth/invites.py`; the invite list, from VybeMindz. Not lifted: VybeMindz's short multi-use codes kept in plain text, and Basefra.me's keys (a fixed role each, no end, no permission check against their maker).
- Memories: ON CONFLICT on a partial index needs its predicate as literal SQL; rollback expires ORM rows; race tests that really race.

## 6. Non-goals

- Inviting an owner, inviting in bulk, or an invite for anyone who holds its link.
- Accepting with Google or a passkey. The person adds either after signing in.
- Roster's "Invite an artist" button. ~~It's a small roster PR after A, pointing at `/admin/people/invites?role=…`~~ Dropped ("Changes after approval", 14); linking the new account to its profile stays as it is.
- The board's Export, its role chips and its reminders.
- Keys for signing a person in, keys that never end, webhooks out, a separate test data set, and OAuth clients (SPEC 14.14).
- Opening any module's routes to keys. That's the first consumer's PR.

## 7. Acceptance

**Threat review** (the checklist, at design; it runs again on each PR's code). A test that doesn't exist yet is named where it will be.

| Threat | Answer | Test |
| --- | --- | --- |
| Staff invite above their rank | `may_grant` at sending, resending and accepting | `test_invites.py`: an admin without a role's permission, all three |
| A hijacked staff session plants accounts | Step-up to send; the inviter judged again; a suspension voids | demoted, suspended, then restored: the link is dead each time |
| A stranger pre-claims the invitee's address | The unconfirmed account is claimed, its password, name and sessions gone | the stranger's password and session fail afterwards |
| …and left a passkey or provider on it | Refused, nothing changed | `auth.invite_has_account` with a passkey present |
| Staff open the link themselves, taking an address they don't own | The token is only ever in the mail | no route, log or audit entry holds it |
| Enumeration | The public routes say nothing without a live token; "has an account" is for staff who can search People | same 400 for unknown, used, revoked, ended |
| One link, two accounts | One-UPDATE redeem | two browsers at once |
| Revoke or role delete racing an accept | Row locks, one winner | each, the row held |
| A mail scanner opens the link | GET changes nothing; only the button's POST does | Playwright: opening it twice |
| Mail flooding | Both send limits | each at its threshold |
| A stranger's address kept for ever | The nightly prune, and erasure by a confirmed address | 30 days and a minute |
| B: a key outlives its maker's rights | Judged at every use | role removed, factor removed, suspended, deletion asked |
| B: a scope escaped inside a route | `can` reads the key's scopes | a probe route whose service asks for a second permission |
| B: a key used as a person | Opt-in routes only, never with step-up | every `step_up` and member route answers 401 |
| B: guessing, timing | 32 random bytes, constant time, one 401, the per-IP limit | unknown id and wrong secret alike |
| B: a key in a log | `kernel.redact` | a request log and an error naming one |

**Also:**
- `test_auth_contract.py`: A adds its routes to the step-up list, with cases for single use, 7 days, the rank rule and the claim. B takes `@not_built` off the 3 waiting cases.
- `test_sign_up.py`: an invite works in the modes §8, 4 names; public sign-up is as it was.
- `test_invites.py`: every refusal in §2 A, the events, the mail's words, and the audit without an address. Each check gets a planted mutant that a test catches.
- Vitest for the tab and the landing. Playwright, with axe, in both themes: send, open, accept, sign in, set up a second factor, reach the admin.
- Live: nothing of MechFrame's is deployed. VM Website measures the tab, then invites a real artist on staging.

## 8. Open questions

None for A. The owner's answer (2026-12-12) was "All recommended", so (a) in each:
- **1:** invites are made in People's Invites tab only.
- **2:** the link travels only by the site's mail.
- **3:** whoever may grant a role may invite someone to it.
- **4:** an invite works in every sign-up mode, closed too.
- **5:** an address that has an account is refused, and People is where it gets the role.
- **6:** API keys wait for the first thing that needs one. The contract suite keeps its 3 API-key cases as expected failures.
- **7 to 9:** recommended answers noted as the start for B; they're confirmed when it's picked up.
- **10:** the Invites tab is built to its board now and the invitee's page in the sign-up page's look, and VM Website measures both before the PR lands.

The questions as they were asked:

1. **Where invites are made.**
   - **(a) Admin › People › Invites**, as the board draws it, with the buttons on People and Roles opening it. *For:* one place to see, resend and revoke them all. *Against:* from Collective › Members it's a jump to another page.
   - (b) There, and a form inside modules such as roster. *For:* an artist is invited where artists are managed. *Against:* a kernel API for modules to send invites, and a second place to keep right.
   - **Recommended: (a).**
2. **How the link travels.**
   - **(a) By the site's mail only.** *For:* opening it proves the mailbox, so the account starts confirmed and one mail is enough; staff can't use it themselves. *Against:* if the mail lands in spam, all you can do is resend.
   - (b) Mail, and a link staff can copy into a text or a chat. *For:* it reaches someone whose mail fails. *Against:* the link proves nothing about the address, so the person must confirm by a second mail anyway, and whoever sees the chat can take the role.
   - **Recommended: (a).**
3. **Who may invite.**
   - **(a) Whoever may already grant the role** (`auth.role.assign`, admins by default), within their own permissions. *For:* inviting is granting early, under one rule, with no new permission. *Against:* an editor can't invite an artist unless you let them change roles too.
   - (b) A new permission, `auth.invite.send`, still within their own permissions. *For:* you could let an editor invite without touching anyone's roles. *Against:* one more permission to understand, and a second way to hand out a role.
   - **Recommended: (a).** (b) can be added later without changing an invite.
4. **Which sign-up modes take an invite.**
   - **(a) Every mode, closed too.** *For:* you can add an editor to a closed site, which nothing but the server's owner command can do today. *Against:* "closed" then means "closed to the public", so `closed` and `invite` differ only in what the sign-up page says.
   - (b) Open and invite-only, not closed. *For:* closed means no new account at all. *Against:* to add one editor you'd open the mode, invite, wait for them, and close it again.
   - **Recommended: (a).**
5. **An address that already has an account.**
   - **(a) Refused, with a link to them in People**, where the role is one switch. *For:* the role is theirs at once, with no mail to wait for. *Against:* one more step for staff than just sending.
   - (b) The invite goes, and adds the role once they sign in and accept. *For:* staff needn't know who has an account, and nobody gets a role unasked. *Against:* a second accept path for signed-in people, with its own tests, for something People already does.
   - **Recommended: (a).**
6. **Whether API keys are built now.**
   - **(a) They wait for the first thing that needs one.** Nothing in MechFrame or on your site does yet; the roadmap's `zapier` (wave 3a), `public-api` (wave 4) and `agent-ready` (wave 5) will. *For:* no new way into the site just before v1.0 and the launch, and the scopes get shaped by a real use. *Against:* step 10 stays half open, and the contract suite keeps 3 expected failures at v1.0, which you accepted for K2 on 2026-12-07.
   - (b) Build them after invites. *For:* K2's step 10 closes and all of SPEC 14.13 passes. *Against:* a screen that makes keys opening nothing until a module takes them, and code to keep safe meanwhile.
   - (c) Build them now with a first use: blog, so an agent or an automation can write drafts on your site. *For:* useful from day one, and the design is tested for real. *Against:* the longest of the three, and a blog release on top, before the launch.
   - **Recommended: (a).** If you'd like an agent posting drafts soon, (c). If they wait, 7 to 9 wait with them.
7. **Who makes keys, and where.**
   - **(a) Staff holding a new `auth.key.manage`** (admins by default), in Admin › Settings › API keys, which lists everyone's. *For:* one list to check and revoke from, and an ordinary member's account can't be scripted. *Against:* a new permission, and an artist can't make one unless you allow it.
   - (b) Everyone, on their own account page. *For:* nearest to SPEC 14.9's words. *Against:* members' keys invite spam bots, and nobody sees them all.
   - (c) The owner alone. *For:* the tightest. *Against:* you become the one who makes every key, and each acts as you.
   - **Recommended: (a).**
8. **What a key can open, and how scopes are picked.**
   - **(a) Only routes a module marks for keys; the maker ticks permissions from those**, grouped as on Roles. *For:* nothing opens by accident, and the list stays short and true. *Against:* each module has to opt in, one release at a time.
   - (b) Every route behind a permission; the maker ticks from all they hold. *For:* everything works at once. *Against:* every admin route becomes reachable by a leaked key, settings and moderation included.
   - (c) As (a), with ready-made sets such as "Write blog posts". *For:* plainer words. *Against:* a second thing to name and keep in step, worth it once there are several.
   - **Recommended: (a).**
9. **What `test` means.**
   - **(a) The deploy decides.** A staging or local deploy (`ROBOTS_NOINDEX` or `DEBUG` on) makes `mf_test_` keys, a live one `mf_live_`, and each refuses the other's. *For:* a copied database carries no working keys across, and a leaked key says which site it opens. *Against:* keys made before a site goes live stop at the launch and must be made again.
   - (b) Only `live`. *For:* simplest. *Against:* staging's keys look like the real ones, and work on the live site if the database is copied there.
   - (c) Stripe's way: a test key sees test data. *For:* safe practice runs on the live site. *Against:* every module would need a second set of data.
   - **Recommended: (a).**
10. **Boards.**
    - **(a) Build the Invites tab to its board now**, and the invitee's page in the sign-up page's drawn look. VM Website measures both before the PR lands. *For:* invites ship whole. *Against:* the invitee's page may change a little once VM Website sees it.
    - (b) VM Website draws the invitee's page first, while the backend is built. *For:* drawn before it's built. *Against:* the PR waits, as step 9's web does now.
    - **Recommended: (a).** The key screen is drawn first whenever keys are built, since nothing like it exists on a board.

## Changes after approval

Made while building A (2026-12-12). None changes an answer in §8; each fills a gap §2 left or tightens it.

1. **Sending, resending and revoking need `auth.user.manage` too,** beside `auth.role.assign`. §2 says "has an account" is for staff who can already search People, and `auth.role.assign` alone doesn't let anyone search. Admins hold both.
2. **The sender is judged on more when the link is opened and accepted:** a second factor and both permissions, not only their status and the role. The role rule can come back (a demotion undone); a suspension voids for good, as §2 says.
3. **An invite whose sender could no longer send it is listed as `ended`,** and the tab says so, since its link no longer works. Resending starts it again under whoever resends it.
4. **`invited_by` is never null.** The rows go with their sender's account, so there's always one; its `name` may be null.
5. **404 `auth.invite_not_found`** for an invite that was accepted, revoked or never was. §2 named no answer.
6. **Sending also refuses an unconfirmed account that accepting couldn't claim** (one with a passkey, a provider or another role), so nobody is mailed a link that can only fail.
7. **A claim voids every live token,** an email change's undo link among them. A reset leaves that one; here it would take the account to the address of whoever made it.
8. **The accepted entry in the audit log says `claimed: true`** when the account was there already.
9. **The note under the table** is true in every mode: "Fans don't need an invite while sign-up is open: anyone can join as a member." The board's says anyone can sign up, which a closed site doesn't allow.
10. **`PageTabs`** (`admin/PageTabs.tsx`) draws People's two tabs and Settings' five from one place, and People's dialog no longer shares a class with its list's names, which had put 20px under each name.
11. **An invite that ended is replaced by the next send,** not only one past its 7 days (CodeRabbit on #253). Staff who couldn't grant its role could neither resend nor revoke it, so it would have held the address for days.
12. **A refused send counts toward no limit,** whichever limit or other send refused it (CodeRabbit on #253).
13. **VM Website's measure of #253** (2026-12-12; its `dev plans/2026-12-12-ask-signin-invites.md`, part 1, the owner's "Those three"): the invitee's page says when the invite ends (IV2); an address with an account by now gets a page of its own in place of the form, with Sign in (IV5), or Go to your account for someone signed in to it already; and on a phone each invite is a block (IV11), through the kit's new `Table` prop `stacks`. Its boards took the rest as built.
14. **Roster's "Invite an artist" is dropped** (the owner, 2026-12-20: "Drop it"). VM Website's Members board no longer draws it, and roster can't know which role an invite should carry. Staff invite an artist from People › Invites with the role set, and link the account to its profile on Members once it's accepted. `?role=` on the Invites tab stays, for any link that opens it with a role picked.
