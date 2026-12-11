# Handoff

Overwritten every session. This one: 2026-12-10 to 12-11, Claude Code on the owner's machine, session M5c, the main lane. It wrote K2 step 11's contract, which the owner approved (#239), and built it (#241).
- **Landed this session:** #239 (step 11's contract, approved "All recommended"); #241 (step 11, account deletion, decision 0096) at af57a707 (2026-12-11); the side lane's #240 (refs pins, decision 0092) at 35753a16.
- **`main`** is af57a707 before this docs PR. The side lane's #242 (`feat/admin-any-permission`, decision 0097) is open, pushed once #241 was in. Progress is 54 of 62 steps to v1.0 (87%).

## State

- **K2 step 11, deleting an account, is in** (#241, decision 0096, `dev plans/contracts/k2-lifecycle.md` and its "Changes after approval").
  - `POST /api/auth/account/delete` asks with step-up and a confirmed address. The site's last active owner gets 409 `auth.last_owner`; an owner's request locks `owner`'s role row first. It ends every session, this one too, voids the live codes and links but no undo link, and audits and mails the date.
  - A sign-in that finishes, after its second factor, cancels the deletion, audited and mailed (`open_session`).
  - The hourly `kernel.delete_accounts` (`41 * * * *`) takes each due account in its own transaction. It runs hook 7 by the address, or by `privacy.by_account(id)` once the address is unconfirmed: the id in angle brackets at `account.invalid`, an address the kernel's check (`email.is_address`) has always refused, so no stored row matches it. It fails the account's export copies (`exports.forget`; the prune waits for a live export job) and blanks moderation's quotes and report notes (`moderation.forget`). Then it deletes the row and records and emits `auth.user.deleted`. A raising hook (`privacy.EraseFailed`) holds back its account alone, logged without the address.
  - The web: the account page's last card, "Delete account", from VM Website's `Account.dc.html`, with its dialog in the kit's style ("Ask for a copy first" focuses "Your data"'s button). It goes through the step-up dialog, then home with a notice naming the date. **VM Website measures the card and the dialog** (the owner's answer 5).
  - Tests: the contract suite's 5 step 11 cases pass (`test_auth_contract.py`: 170 pass, 3 wait on step 10's API keys). `kernel/tests/auth/test_deletion.py` has 31 tests; 30 mutants were planted in the route, the job, the prune and the cancel, and each was caught, as was each review fix's. The threat review's two gaps (the confirmed check under the lock, a cross-site request) got tests. Vitest covers the dialog and the Activity words; `sign-in.spec.ts` drives the card, the dialog and the step-up in both themes with axe.
  - **Review:** CodeRabbit found 10 in three rounds, each fixed test-first; no other bot left a finding. The fixes: every export copy is held before the ready ones are named (`exports.forget`); a ZIP landing after its try ran out of time is deleted, and its row put back for the prune if that delete fails (`_store`, shielded and kept in `exports._storing`); a report being made holds its author's deletion back with `FOR KEY SHARE`, and one read before the deletion keeps no words (`moderation._author_stays`); the account-only address is the bracketed id above; the dialog can't be put away while its request is out, and the session is forgotten (`setSessionUser(queryClient, null)`) even when it can't be read again; the last mail says the address is free again. CI was green on af57a707, end to end included.
- **K2 step 9's web** waits for VM Website's boards (the sign-in buttons, the `oauth=` landings with `taken`, Connected accounts, Settings → Sign-in). After that: Google on staging with the owner's keys, then Apple, Microsoft, GitHub and Discord, one PR each.
- **The side lane** (`dev plans/2026-12-08-side-lane-m28-community-then-221.md`, its Result on its branch): community 0.2.1 (#236) and #221's two kernel contracts, both approved as recommended. #240 (decision 0092: `refs.find(pin=True)` and `refs.uses(deleting=True)`, with shop 0.1.4, featured 0.2.3, media 0.2.5 and downloads 0.1.3) is in, its progress row added here. #242, `feat/admin-any-permission` (decision 0097: `Permission = string | { anyOf }`, downloads 0.1.4's Marketplace › Downloads for either of two permissions; worktree `discography-single-from-file-2fee24`) merged #241 in at c81b73e9 and is being pushed. This close-out PR adds #242 to step 5's progress row, so the side lane leaves `docs/progress.json` alone; decision 0097 joins the row's decisions once #242 is on `main` (`tests/test_progress.py` refuses a decision with no record).
- **Step 2b** waits for the owner's CORS and VM Website's measures. **The v1.0 gate's** answers stand (2026-12-07); the freeze is the owner's word.

## Next

1. **Main lane:** VM Website's DA16 (2026-12-11, sent with the owner's OK): a site's own pages in the kernel's account pills (`AccountPage.tsx`'s `PAGES`), likely `defineSite`'s `accountPages: [{ to, label }]` beside `leaveOff`, decision 0098. In the same PR: VM Website's account-page parity, AC1, AC3, AC4, AC7 and AC10 (2026-12-11; its `dev plans/2026-12-11-account-pages-parity.md`). It goes after the side lane's anyOf PR lands, since both touch `kernel/web/src/modules.ts`, and lands on VM Website's measure. Then K2 step 10 (invites and API keys), contract first, on the owner's word, or step 9's web once VM Website's boards are drawn.
2. **VM Website** measures #241's card and dialog when the owner says, redraws the Account boards with DA16's fifth pill, and draws K2's sign-in boards.
3. **Side lane** (`dev plans/2026-12-11-side-lane-m29-anyof-landing.md`): land #242 (`feat/admin-any-permission`); then a new job on the owner's word.

## Open questions for the owner

- **Step 10's invites and API keys:** when to write its contract (roster's "Invite an artist" waits on invites).
- **The freeze** (decision 0091 and SPEC's change log), on your word.
- **Google on staging:** your Google app's keys, saved in Settings → Sign-in once the web is in.
- **The side lane's kernel asks:** `auth.user.verified` carrying the address it confirmed; a way to read a listener's oldest queued job; a public `is_live` for modules (#214).
- **Guest erasure (#219), to confirm:** a guest's checkout pending at erasure keeps the buyer's details once paid.
- **Stripe:** test keys on staging and the webhook, before the launch. **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **Clean-up:** old worktrees (`cmd /c rmdir` each `node_modules` junction first) and the ledger's old assets.
- **Wording:** other modules' dates in TimeAgo's US order; a video's captions "Replace" as "Replace captions"; two Vibrant Mindz phrases drawn in every theme (#218).

## Notes

- **IDs:**
  - **Main lane:** used 0096 and `kernel_0021`. It has 0091 (the freeze's), 0098 (DA16's) and 0099; `kernel_0022`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
  - **Side lane:** used 0092 (#240) and 0097 (its open anyOf PR); it has 0079; `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- **Traps met:**
  - The worker test lists every kernel job (`test_create_worker_builds_what_create_app_would`): a new scheduled job goes there too.
  - A page that ends its own session must move away before reading the session again: the account page's sign-in guard otherwise sends the browser to `/sign-in` first (`DeleteAccount.tsx`, `flushSync`).
  - An end-to-end step-up needs an old session; stub the request's first answer to the step-up's 403 rather than move the clock every spec shares.
  - Mixed line endings in a file defeat a mutant script's exact match: normalize first.
  - `asyncio.shield` keeps a store running past its try's timeout only while something holds the task: keep a reference (`exports._storing`), and have a test await those tasks before it ends, or its session's asyncpg connection leaks (`ResourceWarning`).
  - `FOR KEY SHARE` holds a row against a delete without blocking ordinary updates: `with_for_update(read=True, key_share=True)`.
- **Still true:** no full local suite before a push; CI's full suite gates landing, and Auto-fix doesn't wake on success.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account (Google Cloud's OAuth app is the owner's), and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
