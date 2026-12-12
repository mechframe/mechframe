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
4. **Write the Result** below, move `2026-12-11-side-lane-m29-anyof-landing.md` to `done/`, then stop. The next job is the owner's choice: ask with each option's pros and cons.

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

(Written by the side lane at its close.)
