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
