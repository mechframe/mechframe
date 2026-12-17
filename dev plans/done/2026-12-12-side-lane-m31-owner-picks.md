# Side lane (M31): the owner picks the next job

Written 2026-12-12 at the side lane's M30 close, in part 4's own PR, so check section 3 first. **Start it in a worktree** under `.claude/worktrees/` (`CLAUDE.md`, "Two lanes"). The main lane runs beside you in the main checkout.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`) builds the first site from `main`.

## 2. Rules beyond the CLAUDE.md files

- **One PR at a time:** merge `main`, run the targeted set, push once, land by fast-forward once "CI result", "End to end (Playwright, Chromium)" and the bots are clear, delete the branch, tell the main lane.
- **Never touch** `docs/HANDOFF.md`, `CLAUDE.md`'s "Current state" or "Last Completed Task", `docs/progress.json` or the ledger. Report in your PR and in this file's Result.
- **A kernel contract change steps the kernel's dev build** (decision 0102), with a row in `tests/test_kernel_requires.py`'s `ADDED` when modules may call what it adds.
- **One end-to-end run at a time:** tell the main lane before and after.

## 3. The state: check it, don't trust it

- **The owner's four kernel asks:** #245 (0079), #247 (0100) and #249 (0101) are on `main`. `feat/kernel-dev-builds` (0102) is the last.
- **Check it:** `gh pr list --state all --limit 5`, and `git log --oneline -5 origin/main`. If this file is on `main`, it's in. If its PR is open, land it first, as section 2 says.
- **The worktree** `discography-single-from-file-2fee24` was this lane's. Reuse it on a new branch from `main`.

## 4. The job, in order

1. **Finish any landing** section 3 finds.
2. **Ask the owner for the next job,** with each option's pros and cons. Nothing is approved yet. Candidates:
   - **Community's specs under load:** 8 of 18 timed out in a busy local parallel run (2026-12-12); CI passed them all on the same code. Confirm it's load, then fix or quarantine. Test work only.
   - **community's other reads of kernel tables** (`users`, `roles`, grants): the kernel's public surface instead, as decision 0101 did for sessions. It needs a contract, and it touches the kernel beside the main lane.
   - **A gap in community** (its `MODULE.md`, Known limits): unread counts in channels, or pins. It needs a contract and VM Website's boards.
   - **The wording items** in `docs/HANDOFF.md`'s open questions. Small; they need the owner's words.
3. **Write its contract first** if it touches a seam, for the owner's approval.

## 5. Ask the owner, don't decide

The next job, any kernel contract, and anything outward-facing.

## 6. Environment and traps

- The worktree uses the main checkout's `.venv` python and a junction to its `node_modules`; `cmd /c rmdir` the junction before `git worktree remove`.
- Run a worktree's specs with a throwaway config in `test-results/e2e-config/`, its `outputDir` in the scratchpad; delete the config before lint.
- **A route's docstring is in the OpenAPI spec:** after editing one, run `python -m tools.openapi`, then `npm.cmd run api:types`.
- `api:check` fails locally on CRLF copies of the modules' `schema.ts`; stage only those whose content changed.
- `kernel/tests/auth/test_floor.py` can wake about 2 ms early on a loaded Windows machine: run it alone before blaming a change.
- Auto-fix wakes a session for failures and comments, not for green. It won't let you switch branches for its event, so stay on the PR's branch while one is open.

## 7. IDs

- **Side lane:** has 0105 and 0106; migrations `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`.
- **Main lane:** has 0091, 0099, 0103 and 0104; its migrations are in `docs/HANDOFF.md`.

## 8. Promotion candidates (the owner approves)

- Compare times from one clock: the database's `now()` and the app's clock drift, and a test that moves the app's clock shows it.
- Prove a test's fix with the delay really in place: count the injections before trusting the pass.

## Result

Closed 2026-12-12.

- **#250** (decision 0102) landed at 2bb78a75. Codex's finding was right: `mechframe check` passed a site whose kernel was older than a copied module's `requires.kernel`. It fails now, test-first.
- **The owner's pick: account reads** (decision 0105, `dev plans/contracts/kernel-people.md`), in two PRs:
  - #252, f9f97f3c: `kernel.people` and `uploads.key_of`, the kernel `0.1.0-dev.2`, community 0.2.4, and the guard `tests/test_private_tables.py`. SPEC 6 and the change log.
  - #254, f70924be: blog 0.1.11, comments 0.1.5, downloads 0.1.8, media 0.2.7, pages 0.1.2, portfolio 0.1.2 and roster 0.1.5. No module names a kernel table now.
- **Local database tests could skip without a word** on a busy PC: `conftest.py` waits 20 seconds now, not 3. Set `MECHFRAME_REQUIRE_DB=1` so a miss fails instead.
- **Left for a later job:** community's "an @mention opens its card" missed its hover underline once, then passed ten repeats (section 4's first candidate).
- **Next:** `dev plans/2026-12-12-side-lane-m32-owner-picks.md`.
