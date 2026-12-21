# Side lane (M35): land #283 and #284, then the owner's pick

Written 2026-12-21 by the main lane, from the verified state. **Start it in a worktree** under `.claude/worktrees/` (`CLAUDE.md`, "Two lanes"); `discography-single-from-file-2fee24` was M34's and can be used again if `git status` is clean. The main lane runs beside you in the main checkout.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main`. Read its notes; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Never touch** `docs/HANDOFF.md`, `CLAUDE.md`'s "Current state" or "Last Completed Task", `docs/progress.json` or the ledger. Report in your PR and in this file's Result.
- **Never touch the main lane's files:** `kernel/backend/kernel/auth/`, `kernel/web/src/auth/`, `kernel/web/src/admin/SignInKeys.tsx` and `SettingsPage.tsx`, `harness/oauth_fake.py`, and the themes' `color.provider.*` tokens.
- **A fault's test is seen failing before its fix.**
- **What changes how a page looks lands only after VM Website measures it.**
- **A kernel contract change steps the build** (decision 0102; `0.1.0-dev.10` is next): agree it with the main lane first.
- **One end-to-end run at a time:** tell the main lane before and after.

## 3. The state (verified 2026-12-21)

- `main` is 7cccc86b (#287), then the main lane's docs PR. Kernel `0.1.0-dev.9`; community 0.4.2, campaigns 0.1.4, shop 0.1.8.
- **Yours, open, green:** #283 (`fix/kit-notes-over-dialogs`, head fac63011), the kit's notes over a modal dialog; #284 (`fix/community-narrow-looks`, head 46992031), community 0.4.3. Both are behind `main` (#285 to #287 landed since). The main lane sent VM Website both measure requests on 2026-12-21: #283's three checks and #284's two, at 1440 and 390 px, both themes.
- #284 carries M34's Result, in `dev plans/2026-12-19-side-lane-m34-owner-picks.md`.
- Check again: `gh pr list`, `git log --oneline -5 origin/main`, VM Website's `docs/HANDOFF.md` for its word.

## 4. The job

1. **Land #283 and #284** once VM Website's word comes (to you, or carried by the main lane). For each: merge `main` into the branch, take the generated files from `main` and make them again, run the targeted set, push once, land on green by fast-forward, delete the branch. A fault VM Website finds is a failing test first. After #284 lands, move M34's prompt to `dev plans/done/` in your next PR.
2. **Then the owner's pick.** Put these to the owner, each with its pros and cons and your pick, then build what they choose, one PR each:
   - **KS11** (Admin › AI's note edge, VM Website's find), if the owner wants the kernel changed rather than VM Website's board;
   - **guest erasure (#219):** a guest's checkout pending at erasure keeps the buyer's details once paid. If the owner says it shouldn't, a failing test first, then the fix;
   - **the three old worktrees** (`discography-0-1-0`, `remote-control-standby-7caa13`, `roster-contract-owner-a7eeaa`), removed on the owner's OK (`cmd /c rmdir` each junction first);
   - anything VM Website sends as an ask.

## 5. Ask the owner, don't decide

- Any kernel contract, any wording, anything outward-facing, and anything from after v1.0 (the module roadmap).

## 6. Environment and traps

- The worktree uses the main checkout's `.venv` python and a junction to its `node_modules`; `cmd /c rmdir` the junction before `git worktree remove`.
- `MECHFRAME_REQUIRE_DB=1` for every local pytest; never give pytest a computed path list that may be empty (it runs everything).
- A busy PC: Vitest with `--pool=threads`, `--maxWorkers=1` for `dms.test.tsx`. Specs from a throwaway config in `test-results/e2e-config/` (gitignored) with its `outputDir` outside `test-results/` (the scratchpad), since Playwright empties its output folder before a run, config included; two workers. Delete the config before lint.
- After merging `main`: `python -m tools.themes --check`, `python -m tools.openapi --check` and `mechframe catalog --check` (#287 added two required tokens).
- M34's traps are in its Result. Also: end a background run in the tests' own exit code, and never run Playwright beside pytest. Nobody wakes you when CI passes.

## 7. IDs

- **Yours:** decisions 0109 and 0110; migrations `community_0005`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`.
- **The main lane's:** decisions 0091, 0115 to 0117; `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- PR numbers come from GitHub, read just before the push.

## 8. At the close

Fill in the Result below (what landed, the versions, what's left, IDs used, up to five promotion candidates) and tell the main lane.

## Result

(Empty until the side lane closes.)
