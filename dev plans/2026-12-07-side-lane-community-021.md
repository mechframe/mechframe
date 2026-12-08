# Side lane (M27): community 0.2.1

Written 2026-12-07 by the main lane (M5a), from the verified state. You are the side lane (`CLAUDE.md`, "Two lanes"). The last side-lane prompt and its Result: `dev plans/2026-12-07-side-lane-account-pages-and-dms.md`.

- **Where:** a worktree under `.claude/worktrees/` (reuse one that's still there, detached), on a new branch from `main`, with the main checkout's `.venv` python and a `node_modules` junction (`cmd /c rmdir` it before `git worktree remove`).
- **The main lane** builds K2 step 9, outside sign-in (`dev plans/contracts/k2-oauth.md`), in the main checkout.
- **E2E** from the worktree with a throwaway config (`test-results/e2e-config/`, gitignored, `outputDir` in the scratchpad), deleted before lint. Tell the main lane before and after every run.

## The state (verified at M5a's close)

- **`main`:** the docs PR #234 on d639173 (#231, downloads 0.1.2) on f6e8411 (#232); your #233 (community 0.2.0) lands on green after merging `main`.
- **community** is at 0.2.0 once #233 lands (0.1.3 before); downloads 0.1.2 (#231) is in, and `modules/downloads/` is yours again.
- **#233 is in** (added by the side lane, in #233 itself; this line reaches `main` only with it): community 0.2.0 landed by fast-forward after merging #234, on the owner's "land when green" over VM Website's relayed hold, so VM Website measures it on `main`. Its Result is in `dev plans/2026-12-07-side-lane-account-pages-and-dms.md`; check `git log origin/main` for its head.

## The job

**community 0.2.1**, one PR:
1. **VM Website's measure of 0.2.0** (the 22 Messages states, Community's Person card and Unread messages, at 1440 and 390): its items come from VM Website's session (`ListAgents`, the newest "VM Website Dev"), each tested as `modules/community/tests/e2e/boards.spec.ts` measures. If none have come, ask it before building the rest.
2. **DM2:** an @mention in a channel message opens the member's card (the owner's answer, 2026-12-05). It needs each mention's account in the message's answer: write that under `dev plans/contracts/community-dms.md`'s "Changes after approval" first.
3. **CM3:** community's Artists as links to their pages, through hook 11's account pages (`kernel.refs.pages`, #229).

VM Website measures the PR before it lands, as with #231: send it the PR number and head at push, hold the landing for its word, then send it the sha.

## Files and IDs

- **Yours:** `modules/community/`, `modules/downloads/`; decisions 0079, 0092, 0097; migrations `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- **The main lane's:** `kernel/backend/kernel/auth/`, `kernel/migrations/`, `harness/oauth_fake.py`, `harness/testing.py`, `kernel/web/src/auth/` and `account/`, SPEC 14, `requirements*`; `docs/HANDOFF.md`, `CLAUDE.md`'s state, the ledger. The kit and the rest of the kernel need the main lane's OK first, a kernel contract change the owner's.
- **Generated files:** take them from `main` and make them again after merging it, never by hand (`CLAUDE.md` lists them).

## Rules

- **The targeted set before a push:** the changed modules' tests, `tests/`, `kernel/tests/contract/`, lint, types and Vitest. Read the PR number from GitHub just before pushing.
- **Pushes:** push once, then batch the review fixes; reply on each thread and resolve it by its own id.
- **Landing:** merge `main`, run the targeted set, then one chain: fetch, the ancestor check, push to `main`, delete the branches (`&&`). Ask the main lane first if it's waiting on CI.
- **Questions for the owner** give each option's pros and cons (the owner, 2026-12-07).
- **Reporting:** in the PR and in a "Result" section you add here, never in `docs/HANDOFF.md`.

## Result
