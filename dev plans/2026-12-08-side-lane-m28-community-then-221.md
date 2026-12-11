# Side lane (M28): community 0.2.1's landing, then #221's two kernel contracts

Written 2026-12-08 by the main lane (M5b), from the verified state. You are the side lane (`CLAUDE.md`, "Two lanes"). The last side-lane prompt and its Result: `dev plans/2026-12-07-side-lane-community-021.md`.

- **Where:** a worktree under `.claude/worktrees/` (reuse one that's still there, detached), on a new branch from `main`, with the main checkout's `.venv` python and a `node_modules` junction (`cmd /c rmdir` it before `git worktree remove`).
- **The main lane** writes K2 step 11's contract (deletion with its grace, data export, abuse protection, the remaining security mails), then builds it in `kernel/backend/kernel/auth/`.
- **E2E** from the worktree with a throwaway config (`test-results/e2e-config/`, gitignored, `outputDir` in the scratchpad), deleted before lint. Tell the main lane before and after every run.

## The state (verified at M5b's close)

- **`main`:** #238 (CI's Python job to 45 min; payments' stale-signature flake) on the main lane's close-out, #237, on top of 8f042b23 (#235, K2 step 9's backend, which added `kernel_0018` and decision 0095).
- **#236** (community 0.2.1, `feat/community-021`, 9ecc4540 at the close): CI was green and VM Website cleared it. CodeRabbit then left two minor findings: a block didn't reach the other side's open conversation live, and a thread root's mention opened two cards. The last side-lane session was fixing them inside `modules/community/`. Check `gh pr view 236` and its worktree before redoing anything.
- **Nothing is deployed.** The other open PRs: none.

## The job, in order

1. **community 0.2.1** (`feat/community-021`): if it hasn't landed, read its PR and your last prompt's Result. Finish VM Website's measure, then land it: merge `main`, make the generated files again, run the targeted set, then fast-forward.
2. **#221's two kernel contracts**, on the owner's word. Ask the owner first, with each option's pros and cons:
   - hook 11's delete racing a new reference: the reference is read, not locked;
   - admin routes and nav naming one permission: "any of" would let a role with only `downloads.access.manage` open Downloads.
   With a yes, write a one-page contract for each in `dev plans/contracts/` and have it approved before any code. These are `kernel/backend/kernel/refs.py` and the admin nav, not `auth/`: tell the main lane which files you take.

## Files and IDs

- **Yours:** `modules/community/`, `modules/downloads/`, and the kernel files #221's contracts name, once the main lane agrees; decisions 0079, 0092, 0097; migrations `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- **The main lane's:** `kernel/backend/kernel/auth/`, `kernel/migrations/` (except `kernel_0020`), `harness/oauth_fake.py`, `harness/testing.py`, `kernel/web/src/auth/` and `account/`, SPEC 14, `requirements*`; `docs/HANDOFF.md`, `CLAUDE.md`'s state, the ledger. A kernel contract change is the owner's.
- **Generated files:** take them from `main` and make them again after merging it, never by hand (`CLAUDE.md` lists them).

## Rules

- **The targeted set before a push:** the changed modules' tests, `tests/`, `kernel/tests/contract/`, lint, types and Vitest. Run the whole of each test file you change. Read the PR number from GitHub just before pushing.
- **Pushes:** push once, then batch the review fixes; reply on each thread and resolve it by its own id.
- **Landing:** merge `main`, run the targeted set, then one chain: fetch, the ancestor check, push to `main`, delete the branches (`&&`). Ask the main lane first if it's waiting on CI.
- **Reporting:** in the PR and in a "Result" section you add here, never in `docs/HANDOFF.md`.

## Result

- **Job 1, community 0.2.1 (#236), is done:** landed by fast-forward of `feat/community-021` after the main lane's #237 and #238 (CI's Python job to 45 minutes: three attempts on #236's last head ran out of time at 98% with no test failing), with `main` merged in and the progress files made again from it. The whole report is the last prompt's Result (`dev plans/2026-12-07-side-lane-community-021.md`).
  - **CodeRabbit on #236**, five findings, each seen failing first: a block or an unblock tells both sides' sockets to read the card again (`dm.card`, live.py and live.ts); a thread root's mention opens the clicked copy's card alone (Message.tsx); and the inbox, its pages past the first held in the component, is one infinite query, so the socket's word reads every loaded page again, each from the cursor the page before it now gives (Inbox.tsx), so a block reaches a row past the first page; and More conversations lets a read the socket began finish before it adds a page, where `fetchNextPage` would have cancelled it (Inbox.tsx). The fifth, from its look at the merge of #238: a block between the page's read and the socket joining the hub reached no socket, so each socket now reads the direct messages again once, on the server's first `online` frame, which `presence_for` sends only after the join (live.ts, client only).
  - **VM Website** re-measured 4f43291 (Dev 45, "Re-measured at 4f43291" in its record): every earlier result the same to the pixel, and the thread copy's card exact at 1440 and 390. It re-measured 438ee4a, with the inbox's infinite query, the same to the pixel. The last fix, More conversations waiting for the socket's read, came after it, drawing the same button; VM Website gave its word on it before the landing.
  - **Checks at the landing:** community's tests, payments' contract tests, `tests/` and `kernel/tests/contract/` (941 passed, 1 skipped, 8 xfailed, after merging #238), Vitest (1,620 after the fifth fix), community's e2e specs (18), ruff, black, mypy, typecheck and lint, all green; CI and the review bots clear on the head.
- **Job 2, #221's two kernel contracts, is done** (2026-12-10, worktree `discography-single-from-file-2fee24`). Each was written first as a one-page contract; the owner approved both as recommended ("Approve both"). Each contract's "Changes after approval" holds what the build changed.
  - **#240, `feat/refs-pins`, a delete can't race a new reference** (decision 0092, `contracts/refs-delete-race.md`):
    - `kernel.refs.find(..., pin=True)` takes a shared transaction lock on each thing a save stores; `kernel.refs.uses(..., deleting=True)` takes an exclusive one before a delete reads its uses.
    - The lock is on `(refs.LOCK_CLASS 84712036, refs.lock_key(type, id))`, taken in the keys' order and after the checks.
    - shop 0.1.4 and featured 0.2.3 pin; media 0.2.5 and downloads 0.1.3 lock their deletes.
    - Tests: seven kernel race tests on real Postgres with two sessions, and one per module path, each seen failing first; eleven mutants caught.
    - Local checks: the targeted set (1,184 passed), Vitest and the four modules' e2e (30 of 30) were green.
  - **#242, `feat/admin-any-permission`, an admin page any one of several permissions opens** (decision 0097, `contracts/admin-any-permission.md`):
    - `Permission = string | { anyOf }` and `holds` come from `@/kernel`; admin routes, every link slot and `RequirePermission` take one.
    - The start refuses an `anyOf` of fewer than two different keys, and a loaded link with one is left out with a warning.
    - downloads 0.1.4's Marketplace › Downloads opens for `downloads.file.manage` or `downloads.access.manage`.
    - Tests: Vitest, each seen failing first; eleven mutants caught.
    - Local checks: Vitest (1,644), the typecheck, lint, and downloads' e2e plus the kernel's admin spec (22 of 22) were green. After merging #241: the targeted set (849 passed), ruff, black, mypy, typecheck, lint, Vitest (1,650) and downloads' e2e (7 of 7), all green.
    - downloads' Install notes say to upgrade a kernel older than 0097, which never matches the `anyOf` and shuts the page; a Known limit says nothing refuses that pair, since a manifest can't require a kernel version (the owner's open question).
    - It was pushed after #240 and #241 landed, since it builds on #240's downloads 0.1.3.
  - **Left to the main lane:** `docs/progress.json`'s rows for both PRs.
- **IDs used:** decisions 0092 and 0097, and the kernel's lock class 84712036 (`refs.LOCK_CLASS`); no migration. Free still: decision 0079; migrations `community_0003`, `discography_0004`, `embeds_0001` and `kernel_0020`.
