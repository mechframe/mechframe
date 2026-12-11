---
feature: K2 step 11, deleting an account (SPEC 14.7), with the step's census of abuse protection (14.6), the security mails and the data export
status: approved
approved: 2026-12-10, the owner ("All recommended": §8's five answers)
plan: decision 0029 (steps 9 and 11 before the site's launch); the owner's "step 11 next", 2026-12-08
pr: — (read from GitHub at the push)
---

# Contract: K2 step 11, account deletion

## 1. Goal

A person deletes their own account. They ask with step-up and are signed out everywhere. For 14 days, signing in keeps the account. After that, every module's `delete_user_data` runs, the account goes, and `auth.user.deleted` is emitted. The audit log keeps the account's id and never its name or address (SPEC 14.7). Whether the person's IP and browser stay in it until the normal prune is §8, 3. The contract suite's 5 waiting cases for step 11 pass: `POST /api/auth/account/delete` is refused without step-up and taken with it, the delete hooks run, nothing goes before 14 days, and a sign-in cancels a deletion.

The step's other three parts are already built: the data export, the abuse protection and all but one of the security mails (§2 E). Step 11 adds what deletion needs and closes no other gap.

## 2. Interfaces

**A. Asking.** `POST /api/auth/account/delete`, no body. It needs a signed-in session, step-up (`require_recent_auth`, listed in the harness's `step_up` routes) and the same origin. It answers 202 `{"status": "deletion_scheduled", "at": "<ISO 8601>"}` (`docs/contracts/auth-api.md`, as written) and clears the session cookie. Two refusals come first:
- An address not yet confirmed gets 403 `auth.email_unverified`, as the export does (`exports._verified`). Modules find data by address, so an unconfirmed one could be someone else's: a stranger who signed up with a guest's address could otherwise erase that guest's messages and orders (Codex on #239). An unconfirmed account goes after 7 days anyway (`kernel.remove_unverified`).
- The last active owner gets 409 `auth.last_owner`, the code `roles.py` already gives. Before counting the other active owners, an owner's request locks `owner`'s `auth_role` row for update, after the account's own row, as `roles._lock_roles` does before it removes an owner. Two owners asking at once then take turns, and the second is refused (CodeRabbit on #239).

Everything happens in one transaction, under the account's lock (`accounts.held`):
- `status` becomes `deleting`, and `deletion_due_at` is set to `kernel.clock.now()` plus 14 days.
- `session_epoch` goes up, so every session ends, this one too (§8, 1).
- The account's live sign-in codes, links, reset link and email-change link are voided. Undo links stay, as they outlive everything (decision 0030); an undo signs nobody in.
- It's audited as `auth.deletion_scheduled`.
- The mail `kernel.deletion_scheduled` goes out: the date, "sign in before then to keep your account", and a reminder to ask for a copy first.

A `deleting` account already counts as no owner (`owners.py`, `roles.py`), can't be suspended (`moderation.py` refuses anything but `active`) and is skipped by `kernel.remove_unverified`. None of that changes.

**B. Cancelling.** Any sign-in that finishes cancels the deletion: a password, a passkey, a code, a link or a provider, after the second factor where there is one. `routes.open_session` already does this. Step 11 adds the audit entry `auth.deletion_cancelled` and the mail `kernel.deletion_cancelled`. A sign-in that stops at the second-factor step cancels nothing, and neither does a reset, which signs nobody in.

**C. Completing.** The hourly job `kernel.delete_accounts` (`auth/deletion.py`) is built like `kernel.remove_unverified`. It locks due rows (`status = 'deleting'` and `deletion_due_at <= kernel.clock.now()`) with `skip_locked`, up to 100 a batch, and handles each account in a transaction of its own. Inside it, it checks both conditions again. It also checks that the address is still confirmed, because an email change's undo can put back one that never was; the export checks the same at its run (`exports._made`). If the address isn't confirmed, what the account itself holds is still erased, but nothing held at that address is. The hooks get `privacy.by_account(id)`, a `Subject` whose address is `<id>@account.invalid`: RFC 2606's `.invalid` is no one's mailbox, and the id makes it no one else's either. Every hook then finds the account's own rows by its id, while a guest's rows at the unconfirmed address stay (CodeRabbit on #239). The audit entry says which way it went. Then it:
1. runs `privacy.erase(db, subject)`, which is every installed module's `delete_user_data`, on or off, with `Subject(id, email)` or `by_account(id)`;
2. erases the kernel's own data (D);
3. queues `kernel.account_deleted` to the address;
4. deletes the row (§8, 2), which takes the sessions, tokens, factors, identities and roles with it by cascade, and sets the other keys to NULL;
5. records `auth.user.deleted` in the audit log, by the kernel, under the account's id alone;
6. emits `auth.user.deleted` (`events.UserDeleted`).

A hook that raises rolls back that account alone. It's logged with the module's id and the account's id, never the address, and the account waits for the next hour.

Races are settled by the account's row lock, taken in `accounts.lock`'s order:
- A sign-in, a step-up or a request that waited on the lock while the job deleted the row finds no row once it gets the lock. It answers as for an unknown account (sign-in) or 401 `kernel.not_signed_in`, never a 500.
- An export queued before the deletion and run after it writes nothing and mails nothing. `exports._made` already returns once the account is gone; a test holds it there.
- An export try already collecting when the deletion runs can store its ZIP afterwards. Its row stays (D) under its own key (`exports.storage_key`), and the hourly `kernel.prune_exports` leaves a row whose `kernel.privacy_export` job is still queued or running, between retries included. It already tells live jobs apart from stuck ones. So the prune deletes the row and its key's file only once no try can store a ZIP any more, even when a try's own delete failed (CodeRabbit on #239, twice).

**D. The kernel's own data.**
- `kernel_export`: a ready copy's file is deleted at once. Every copy of the account's is marked `failed` with `expires_at` set to now, so the first hourly prune after its job has ended deletes the row with its key's file (the prune already takes rows by `expires_at`). The row isn't deleted in the job, so a ZIP a running try stores afterwards is still found by its key.
- `kernel_moderation_report`: the person's reports keep their reason and lose their `note`. The reporter's id stays plain, as ids do in the audit log, so the case's counts and open queue don't change.
- `kernel_moderation_case`: what the person wrote, as cases quote it (§8, 4).
- `kernel_audit_event`: the entries keep their ids (§8, 3).
- Notifications and their preferences go by cascade, and uploads, settings and writing styles lose their pointer (SET NULL). The rows were already written that way.

**E. Already built: what step 11 checks and leaves.**
- **The export** (hook 7, #109, decision 0052): `POST /api/auth/account/export` with step-up and a confirmed address, the job `kernel.privacy_export`, the mailed link and the 7-day prune. Nothing changes, except D's early removal at deletion.
- **Abuse protection:** each 14.6 row was built with its method and is tested at its threshold:
  - password sign-in, by IP and by the account's tiers, with the known device;
  - codes, by address and by IP;
  - resets;
  - new verification links;
  - email changes, by account and by address;
  - sign-ups, by IP and by address;
  - passkey sign-in;
  - the second-factor check;
  - step-up's 5 failures (the contract suite's item 12; `test_sign_in.py`, `test_sign_up.py`, `test_email_change.py`).

  Deletion needs no new limit: the request ends the session that asked, and step-up's failures already count.
- **Security mails** (14.6, checklist §8): new device, password change, email change with its undo, a factor or passkey added (with its undo) or removed, recovery codes, and a provider linked or unlinked are all sent. The API key's mail is step 10's. Step 11 adds the three in A to C.

**F. Harness.** `GET /api/_test/delete-hooks` → `{"deleted": [user ids]}`, recorded by the probe module's `delete_user_data` and emptied by `POST /api/_test/reset`. The contract suite already calls it.

**G. Web** (§8, 5). The account page gets the board's row: "Delete account. Closes your account for good. We ask you to sign in again first." The button opens a dialog that says what happens: you're signed out now, the account goes on the date, signing in before then keeps it, and a copy of your data has to be asked for first. The dialog links to the "Your data" card, and its button "Delete my account" goes through the step-up dialog. After the 202, the browser goes to `/` with a notice naming the date.

## 3. Data

No new column. `auth_user.status` (`deleting`) and `deletion_due_at` have been there since `kernel_0002`.

Migration `kernel/migrations/0021_deletion_due.py` (`kernel_0021`, after `kernel_0018`; the side lane's `kernel_0020`, when it comes, goes after whichever lands first):
- a partial index `ix_auth_user_deletion_due` on `deletion_due_at` `WHERE deletion_due_at IS NOT NULL`, so the hourly job doesn't scan `auth_user`;
- ~~only if §8, 3 is "scrub": the audit trigger lets an UPDATE set `ip` to NULL and `user_agent` to `''`~~. Not chosen (§8, 3): the audit trigger doesn't change.

The downgrade drops the index. It's not destructive.

## 4. Files

- **Backend:**
  - `kernel/backend/kernel/auth/deletion.py` (new): the route, the job, the kernel's erasure;
  - `auth/routes.py` (the cancel's audit entry and mail);
  - `auth/mails.py` (three templates);
  - `kernel/backend/kernel/moderation.py` (`forget(db, user_id)`, called from `deletion.py`);
  - `kernel/backend/kernel/privacy.py` (`by_account(user_id) -> Subject`) and `auth/exports.py` (the account's copies failed, with `expires_at` now; the prune leaves a row whose job is live);
  - the migration.
- **Harness:** `harness/probe.py`, `harness/testing.py`.
- **Web:** `kernel/web/src/account/Account.tsx`, a new `DeleteAccount.tsx`, the notice on `/`, and the Activity pages' words for the three new audit actions (the account's own and the admin's).
- **Tests:** `kernel/tests/contract/test_auth_contract.py` (marks off), `kernel/tests/auth/test_deletion.py` (new), `kernel/tests/auth/test_mail_wording.py`.
- **Docs:** SPEC 14.7, 14.10 and 11's kernel-events line (`auth.user.deleted` now for deletions too), `docs/contracts/auth-api.md`, decision 0096, `docs/TESTING.md`.

## 5. Conventions this follows

- `CLAUDE.md` Rules: auth starts from 14.13's tests, and every change goes through the spec.
- `auth/unverified.py`: one lock order, `skip_locked`, conditions checked again before the delete.
- `privacy.erase` (hook 7).
- `roles.py`'s last-owner check.
- `auth/mails.py`'s `TEMPLATES` (decision 0033).
- Skills `auth-threat-model-checklist` and `alembic-migration-safety`.
- Memories: rollback expires ORM rows; `begin_nested` flushes first.

## 6. Non-goals

- Staff deleting someone else's account. A person deletes their own, and staff suspend.
- Erasing a guest's data by address alone, which is #219's question.
- A grace period other than 14 days, or a site setting for it.
- Restoring an account after it's gone.
- A Turnstile challenge (14.6's "MAY").
- The API key's mail, which is step 10's.
- Backups and mail-provider logs, which stay outside the database.

## 7. Acceptance

- **`test_auth_contract.py`:** the 2 `account/delete` step-up cases and the 3 deletion cases lose `@not_built` and pass. `test_every_step_up_action_is_marked` keeps waiting on step 10's API keys.
- **`test_deletion.py`:**
  - the last owner is refused, and a second owner's request is taken; two owners asking at once, each the other's only fellow owner, leave one taken and one refused;
  - an unconfirmed address is refused (403 `auth.email_unverified`);
  - an account whose address an undo put back unconfirmed during the grace has its own data erased by its id (the probe's notes), while a guest's contact message and order held at that address stay;
  - an export try that collected before the deletion and stores its ZIP after leaves no file once the prune has run, even when its own delete fails; and a prune run before the try stores its ZIP leaves the row, then removes it and the file once the job has ended;
  - the request ends every session and voids the live codes and links, but not an undo link;
  - each sign-in method cancels a deletion, with its audit entry and mail, while a sign-in stopped at the second factor doesn't;
  - after 14 days and 1 minute, every module's hook runs, the row and its factors are gone, the address can sign up again and `auth.user.deleted` is heard once;
  - one hook raising leaves that account `deleting` and deletes the others, and the log line names no address;
  - a sign-in and a step-up racing the job (the row held, then deleted) answer 401, not 500;
  - an export queued before the deletion writes and mails nothing after it;
  - an account made later at the freed address sees nothing of the old one: the probe's data held by address is gone, and the old account's device cookie doesn't help the new one over the failure limit;
  - the kernel's erasure covers its export copies and their files, the notes on the person's reports, the cases quoting them (§8, 4) and the audit (§8, 3);
  - the three mails' wording.
- Each check in the route and the job gets a planted mutant that a test catches, as in #235.
- Vitest for the dialog and the Activity pages' words. Playwright for the row, the dialog through step-up, and the notice, in both themes with axe. VM Website then measures the row and the dialog.
- Live: nothing is deployed; VM Website's staging after it takes `main`.

## 8. Open questions

None. The owner's answers (2026-12-10) were "All recommended":
- **1 (a):** every session ends at the request.
- **2 (a):** the row is deleted.
- **3 (a):** the audit keeps the IP and browser until the normal prune, so there's no scrub.
- **4 (a):** a case keeps its record and blanks the person's words.
- **5 (a):** the dialog is drawn in the kit's style now, and VM Website measures it after.

The questions as they were asked:

1. **Sessions at the request.** (a) Every session ends, this one too. *For:* "signing in cancels it" means exactly that, and a stolen session can't keep using an account its owner is leaving. *Against:* the person can't download a copy after asking, since signing in cancels, so the dialog has to send them to the export first. (b) The other sessions end and this one stays, with a "Keep my account" button. *For:* they can still fetch a copy. *Against:* it adds a route and a state to every page, and departs from 14.7's "signing in cancels it". **Recommended: (a).**
2. **What's left after 14 days.** (a) Delete the `auth_user` row, as the unverified sweep does. *For:* one path for both sweeps, every foreign key already says what happens, and the address is free to sign up again. *Against:* nothing on the site can say "a deleted account" by id; modules show an author of NULL as they already do. (b) Keep a tombstone: `status = 'deleted'`, the address replaced, no hash. *For:* ids still resolve. *Against:* a second shape every query has to exclude, and a row that is still personal data by its id. **Recommended: (a).** `deleted` stays allowed in the CHECK, unused.
3. **The person's audit entries.** (a) Keep them, with their IP and browser, until the normal prune (`AUDIT_KEEP_DAYS`, a year). *For:* the log stays append-only with no exception, and security records are kept on legitimate interest. *Against:* an IP is personal data, kept up to a year after deletion. (b) Scrub their entries at deletion: `ip` to NULL and `user_agent` to `''`. *For:* only the id is left, which is 14.7's "pseudonymous" read strictly. *Against:* the trigger gains a second switch that allows UPDATE, which is a crack in append-only, however narrow. **Recommended: (a)**, with SPEC 14.10 saying so.
4. **Moderation cases about the person's own words.** (a) Keep the case and blank its `excerpt` and `author_name`. *For:* the moderation history and its counts stay. *Against:* a case with no words to read. (b) Delete closed cases about them and blank open ones. *For:* less kept. *Against:* the "earlier cases" counts change after the fact. (c) Keep the excerpt. *For:* the evidence stays. *Against:* it keeps the person's words after deletion. **Recommended: (a).**
5. **The web.** (a) Build the row from the board and draw the dialog in the kit's style now; VM Website measures it after. *For:* the step ships whole. *Against:* the dialog isn't on a board yet. (b) Ask VM Website to draw the dialog first, and ship the backend meanwhile (step 9's way). *For:* it's drawn before it's built. *Against:* the step stays half-open until the board exists. **Recommended: (a).** The board already draws the row, and the dialog is the kit's `Dialog`.

## Changes after approval

Made while building it (2026-12-10, decision 0096):

- **No deletion mail to an unconfirmed address.** §2 C's step 3 queues `kernel.account_deleted` to the address; the job sends it only while the address is still confirmed, for the reason the hooks get `by_account(id)`: the address may be someone else's.
- **The guest's rows in the test** are the probe module's: its address grant stands in for contact's message and shop's order, which the kernel's tests can't install. The probe's `delete_user_data` records the accounts it erased once their transaction commits, and the harness reads them at `GET /api/_test/delete-hooks`.
- **The contract suite runs the hourly job by name** (`run_hourly`, through `POST /api/_test/jobs`, as `test_hook_privacy` runs the export's prune): `/api/_test/jobs/run` runs only jobs already due, and the scheduler doesn't tick there.
- **The three mails' wording** is checked in `test_deletion.py`, beside the job that sends them.
- **`privacy.erase` wraps a hook's error** in `EraseFailed(module)`, so the job's log can name the module without the error's words, which may hold the address.
- **The end-to-end step-up**: the spec's session is seconds old, so the server would take the request at once. Its first answer is stubbed to the step-up's 403, as after 10 minutes, without moving the clock every spec shares; the step-up and the request sent again reach the server.
- **`docs/TESTING.md`** doesn't exist in this repo; decision 0096's Consequences name the tests.
- **From CodeRabbit's review of #241:** `by_account`'s address is the id in angle brackets at `account.invalid`, which the kernel's address check has always refused, so no row stored at an address can match it (the hook contract, SPEC 7, stays as it is); `exports.forget` holds every copy before naming the ready ones, and the export's store and its check run in a task the try's time limit doesn't stop, so a ZIP landing after the prune took its row is deleted, and if that delete fails, a failed, due row is put back for the prune to try again; a report holds its author's row (a key share) until its case is made, so the job leaves that account for its next run, and a report that waited on a deletion keeps no words; the last mail says the address can be used again only if the site takes new accounts; the dialog can't be put away while its request is on its way, "Ask for a copy first" focuses Your data's heading once a copy is already on its way, and the session is forgotten from the answer itself, without reading it again.