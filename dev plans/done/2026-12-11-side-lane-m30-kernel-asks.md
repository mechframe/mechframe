# Side lane (M30): the owner's kernel asks, parts 2 to 4

Written 2026-12-11 at the main lane's M5d close, from the verified state. **Start it in a worktree** under `.claude/worktrees/` (`CLAUDE.md`, "Two lanes"); the main lane runs beside you in the main checkout, on K2 step 10's contract (`dev plans/2026-12-11-next-session-m5e-k2-step10-contract.md`).

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`) builds the first site from `main`.

## 2. Rules beyond the CLAUDE.md files

- **One PR at a time,** each landed before the next is pushed: merge `main`, run the targeted set, land by fast-forward once "CI result", "End to end (Playwright, Chromium)" and the bots are clear, delete the branch, tell the main lane.
- **Never touch** `docs/HANDOFF.md`, `CLAUDE.md`'s "Current state" or "Last Completed Task", or the ledger: report in your PRs and in this file's Result. The main lane folds your results into step 5's row in `docs/progress.json`.
- **One end-to-end run at a time:** tell the main lane before and after.

## 3. The state (verified at M5d's close)

- **`main`:** the main lane's M5d docs PR on 042c1b0d (#246, DA16, decision 0098).
- **Part 1 is in:** #245, `auth.user.verified` v2 `{user_id, email}`, decision 0079, downloads 0.1.5, at 7a6e0fbc.
- **Part 2 is open:** #247, `feat/jobs-oldest`, `jobs.oldest` (decision 0100), last at f903ebe2 / 7b047bb1. It needs `main` merged (SPEC's change log, the decisions README and `docs/progress.json` changed).
- **Part 3 is local:** `feat/session-live` at 2c469c2e in worktree `discography-single-from-file-2fee24`, `kernel.session_live` with community's socket asking it (decision 0101).
- **Part 4 isn't started:** the kernel's version for dev builds (decision 0102, the owner's "Count dev builds"). #246 landed before it, so DA16 folds into `0.1.0-dev.1` and part 4 steps from there as its decision says.
- The session that ran parts 1 to 3 may still be going: check `gh pr list` and the worktree's branches before doing anything.

## 4. The job, in order

1. **Land #247:** merge `main`, take the generated files from `main` and make them again, run the targeted set, land on green.
2. **Part 3:** push `feat/session-live` once #247 is in, then land it the same way. Community's specs run under parallel load with timing flakes in live and DM (a different one each run, the baseline clean): read the log before blaming the change.
3. **Part 4:** the version for dev builds (decision 0102): `kernel/kernel.json`, `kernel/backend/kernel/version.py`, `kernel/web/src/version.ts`, kept in step by their tests.
4. **Write the Result** below, move `2026-12-11-side-lane-m29-anyof-landing.md` to `done/` (done), then stop. The next job is the owner's choice: ask with each option's pros and cons.

## 5. Ask the owner, don't decide

The next side-lane job, and anything outward-facing.

## 6. Environment and traps

- The worktree uses the main checkout's `.venv` python and a junction to its `node_modules`; `cmd /c rmdir` the junction before `git worktree remove`.
- Run the worktree's specs with a throwaway config in `test-results/e2e-config/`, its `outputDir` in the scratchpad; delete the config before lint.
- Through `npx.cmd`, a `|` in `-g` or `-t` reaches cmd as a pipe.

## 7. IDs

- **Side lane:** used 0079 (#245); 0100 to 0102 for parts 2 to 4; has 0105 and 0106; migrations `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`.
- **Main lane:** has 0091, 0099, 0103 and 0104; migrations `kernel_0022`, `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.

## Result

Written 2026-12-12 (Eastern) in part 4's PR, before it landed. The state after that is GitHub's.

- **Part 2, #247** (`jobs.oldest`, decision 0100, downloads 0.1.6): on `main` at 06c966d2 by fast-forward, 2026-12-12 at 08:17 Eastern (13:17 UTC), CI green on that commit. Its review changed the kernel too:
  - an admin's retry keeps the job's first `created_at` (Codex);
  - `created_at` is the kernel's clock, and a delivery's is its event's `emitted_at` (CodeRabbit);
  - no migration for older rows: none exist (decision 0100's alternatives; CodeRabbit withdrew it).
- **Part 3, #249** (`kernel.session_live`, decision 0101, community 0.2.2): on `main` at 1d566774 by fast-forward, 2026-12-12 at 10:05 Eastern (15:05 UTC), CI green on that commit, its full end-to-end run included. CodeRabbit found two:
  - community could be added to a kernel without `session_live`: part 4 closes it;
  - the idle-socket test could close for a missed pong: fixed there and in the older test beside it, both seen failing under a one-second delay.
- **Part 4, this PR** (the kernel counts dev builds, decision 0102): `0.1.0-dev.1`, #246 included; community 0.2.3, downloads 0.1.7, featured 0.2.4, media 0.2.6 and shop 0.1.5 require it. The targeted set: 1,541 passed, 1 skipped, 3 xfailed; Vitest 1,664; lint, types and the generators' checks.
- **Not proven:** community's specs had 8 of 18 time out in a busy local parallel run. The live pair passed 6 of 6 alone; the 6 board specs weren't run again locally. CI's full run on #249 passed them all, which points to load.
- **For the main lane:** step 5's row in `docs/progress.json` gains #247, #249 and this PR, with decisions 0100 to 0102. K2 step 10 steps the kernel to `0.1.0-dev.2`.
- **IDs used:** 0100 to 0102. 0105, 0106 and the migrations are free.
- **Next:** `2026-12-12-side-lane-m31-owner-picks.md`.
