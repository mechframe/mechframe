# Side lane (M29): the anyOf PR's landing, then the owner's next job

Written 2026-12-11 at the main lane's M5c close, from the verified state.

**Start in a worktree** under `.claude/worktrees/`, never in the main checkout (`CLAUDE.md`, "Two lanes"). The anyOf work lives in `.claude/worktrees/discography-single-from-file-2fee24` on `feat/admin-any-permission`. Use the main checkout's `.venv` python and a junction to its `node_modules`. Run `cmd /c rmdir` on the junction before `git worktree remove`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing is deployed. VM Website (`C:\DEV\VM Website`) builds the first site from `main`.

## 2. Rules beyond the CLAUDE.md files

- **Never write** `docs/HANDOFF.md`, `CLAUDE.md`'s state or the ledger: they're the main lane's. Report in your PR and in this file's "Result".
- **`docs/progress.json`** is the main lane's this time. Its close-out PR adds #242 to step 5's row, and the main lane adds decision 0097 there once #242 is on `main`.
- **Don't touch** `kernel/web/src/account/AccountPage.tsx`: it belongs to DA16, the main lane's next job.
- **Before and after every end-to-end run,** tell the other lane: there's only one `mechframe_e2e`.
- **The owner's word, not yours:** a new job and anything outward-facing.

## 3. The state (verified at M5c's close)

- **`main`:** af57a707 (#241, K2 step 11), then the main lane's docs PR.
- **#242, `feat/admin-any-permission`** (decision 0097: `Permission = string | { anyOf }`, with downloads 0.1.4's Marketplace › Downloads opening for either of two permissions):
  - #241 is merged in at c81b73e9;
  - the targeted set was running, and the push came next;
  - see where it stands with `gh pr list --state all --limit 5`.
- **The last side lane's Result** is in `dev plans/2026-12-08-side-lane-m28-community-then-221.md` on that branch: community 0.2.1 (#236), #240 and this PR.

## 4. The job, in order

1. **If the anyOf PR isn't on `main` yet, land it:**
   - merge `main`;
   - run the targeted set: Vitest, typecheck, lint, `tests/`, `kernel/tests/contract/`, and downloads' end-to-end spec plus the kernel's admin spec;
   - land it by fast-forward once "CI result", "End to end (Playwright, Chromium)" and the bots are clear;
   - delete the branch, chaining the cleanup with `&&`;
   - tell the main lane.
2. **Write the Result** below, then stop. The next job is the owner's choice. Ask with each option's pros and cons. The candidates in `docs/HANDOFF.md`'s open questions:
   - `auth.user.verified` carrying the address it confirmed;
   - a way to read a listener's oldest queued job;
   - a public `is_live` for modules (#214).

## 5. Ask the owner, don't decide

The next job; any kernel change beyond the anyOf PR.

## 6. Environment and traps

- **The worktree's specs** use a throwaway Playwright config inside it, `test-results/e2e-config/`. Its `outputDir` goes in the scratchpad, and you delete the config before lint (`CLAUDE.md`, "Two lanes").
- **Generated files** come from `main` and are made again after a merge, never merged by hand.
- **Review bots:** push once, batch the fixes, then reply to each thread and resolve it by its id.

## 7. IDs

- **Side lane:**
  - used 0092 (#240) and 0097 (anyOf);
  - has decision 0079;
  - has migrations `community_0003`, `discography_0004`, `embeds_0001` and `kernel_0020`.
- **Main lane:**
  - has decisions 0091, 0098 (DA16's) and 0099;
  - has migrations `kernel_0022`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003` and `downloads_0002`.

## Result

Written by the side lane that built #242, still running when this prompt landed (worktree `discography-single-from-file-2fee24`, 2026-12-11). What #242 holds, and its checks before the push, are in `2026-12-08-side-lane-m28-community-then-221.md`'s Result.

- **#242 merged `main` three times:**
  - #241 at c81b73e9. SPEC's change log runs 0097, 0096, 0092 under 2026-12-10, and the decisions README runs 0095, 0096, 0097.
  - #243 at 33cbebdc and #244 at dc2197d2, both clean. `dev plans/README.md` was the only file shared.
- **Before the push** (42334e8c): an older kernel's `session.can` never matches the `anyOf` object, so downloads 0.1.4's page and link would be shut to everyone. downloads' Install notes say to run `mechframe upgrade kernel`, and a Known limit says nothing refuses that pairing.
- **Checks after #241:**
  - targeted set: 849 passed, 1 skipped, 3 xfailed;
  - ruff, black, mypy (380 files), typecheck and lint;
  - Vitest: 1,650;
  - downloads' e2e: 7 of 7. The kernel's admin spec was last run before #241 (22 of 22 with downloads'); CI's e2e runs it.
  - After #243 and #244 (docs only): `tests/`, 507 passed, 1 skipped.
- **Review:** Codex had no findings on 84d4c70. CodeRabbit had two Minor findings, both fixed test-first in one push: `isPermission` refuses an `anyOf` with a hole (`Array.from` first, since `every` skips holes), and Add a file closes when the session stops holding `downloads.file.manage` and doesn't come back with it. Each test was seen failing, and each fix's mutant was caught. After the fixes, typecheck, lint and Vitest (1,653) are green.
- **Landed** (the next side-lane session) at 15921592 by fast-forward, 2026-12-11 at 15:07 Eastern (20:07 UTC); GitHub shows #242 merged.
  - On that head: "CI result", "End to end (Playwright, Chromium)", Python, Web and gitleaks all passed.
  - Codex found nothing; CodeRabbit's two threads are resolved; cubic is neutral.
  - `main` hadn't moved past a7289d31, already merged in. The targeted set wasn't run again: CI's full suites passed on the exact commit that landed.
  - `feat/admin-any-permission` is deleted here and on GitHub. The worktree stays, detached at `main`.
  - The main lane (session 83) is told: decision 0097 for step 5's row; DA16 can start; this lane has no end-to-end run going.
  - No new IDs.
- **For the owner:**
  - The next job: the three candidates in section 4.
  - A module can't require a kernel version. Both #240 (shop 0.1.4) and #242 (the kernel's `anyOf`) document an older pairing instead of refusing it.
