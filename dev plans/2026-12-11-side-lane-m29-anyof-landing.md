# Side lane (M29): the anyOf PR's landing, then the owner's next job

Written 2026-12-11 at the main lane's M5c close, from the verified state.

**Start in a worktree** under `.claude/worktrees/`, never in the main checkout (`CLAUDE.md`, "Two lanes"). The anyOf work lives in `.claude/worktrees/discography-single-from-file-2fee24` on `feat/admin-any-permission`. Use the main checkout's `.venv` python and a junction to its `node_modules`. Run `cmd /c rmdir` on the junction before `git worktree remove`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing is deployed. VM Website (`C:\DEV\VM Website`) builds the first site from `main`.

## 2. Rules beyond the CLAUDE.md files

- **Never write** `docs/HANDOFF.md`, `CLAUDE.md`'s state or the ledger: they're the main lane's. Report in your PR and in this file's "Result".
- **`docs/progress.json`** is the main lane's this time. It adds your anyOf PR's number and decision 0097 to step 5's row in its close-out PR, so send it the number when GitHub gives it.
- **Don't touch** `kernel/web/src/account/AccountPage.tsx`: it belongs to DA16, the main lane's next job.
- **Before and after every end-to-end run,** tell the other lane: there's only one `mechframe_e2e`.
- **The owner's word, not yours:** a new job and anything outward-facing.

## 3. The state (verified at M5c's close)

- **`main`:** af57a707 (#241, K2 step 11), then the main lane's docs PR.
- **`feat/admin-any-permission`** (decision 0097: `Permission = string | { anyOf }`, with downloads 0.1.4's Marketplace › Downloads opening for either of two permissions):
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

(The side lane writes this.)
