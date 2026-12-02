# Next session, main lane (M4v): the owner's pick after hook 9, likely step 5's contract (payments, shop, downloads)

Run from `C:\DEV\AI-DevKit`, the main checkout, on `main`. Follow this file from section 4. The project is in `CLAUDE.md`: MechFrame is a library of website modules an agent copies into a site; nothing of it is deployed yet.

## 2. Rules not in a CLAUDE.md

- **You're the main lane** ("Two lanes" in `CLAUDE.md`). Tell the side lane before and after every e2e run; never switch the main checkout's branch for anyone else's work.
- **The side lane's** (in its worktree `roster-contract-owner-a7eeaa`, branch `feat/moderation-queue`, no PR yet): the kernel's Moderation queue screen, `dev plans/contracts/moderation-queue.md`, and comments 0.1.4 for it; migration `kernel_0019` is its. M20 is done (#199); move its prompt `dev plans/2026-12-02-side-lane-m20-community-contract.md` to `dev plans/done/` if it's still there.
- **VM Website:** send its newest Dev session each PR number at the push and the landing. Never edit `C:\DEV\VM Website`.
- **Don't poll CI** (the app's rule). Auto-fix wakes you on failures and comments, not success: give the owner the finish time in Eastern and ask for "land it".

## 3. State (verify it)

Checked 2026-12-02, about 17:15 Eastern (22:15 UTC):
- **`main`:** dec50f2 (#200, hook 9), then this handoff's docs PR (`docs/m4u-handoff`): land it first if it's open, by CI result alone.
- **Open:** nothing of the main lane's. **Worktrees:** the side lane's, and three old ones (section 5).
- **Hooks:** 1 to 9, 11 and 12 are in; only 10, profile tabs, waits (wave 2b). Progress 85% (53 of 62).
- **Versions:** media 0.2.2, featured 0.2.1, discography 0.1.8, comments 0.1.3 (0.1.4 coming), roster 0.1.3, blog 0.1.10, reactions 0.2.1.

## 4. The job, in order

1. **Land the handoff PR**, then republish the ledger (`dev plans/progress-ledger/README.md`; the classifier refuses its last step, deleting the old asset: do 2 to 4 and tell the owner).
2. **Ask what VM Website's Dev 36 found** in #196 and #197 (still unasked): fix what's ours, one PR, tests first.
3. **Ask the owner which is next:** (a) **step 5's contract** (payments, shop, downloads), which I recommend: `downloads` is hook 9's first user (`downloads.file` through `entitlements.py`, guests' purchases kept by address, counted uses spent in its own transaction: `dev plans/contracts/entitlements.md` §2, `docs/plans/vibrant-mindz-module-plan.md` §5, `extraction/downloads.md`); (b) **community's build**, which waits for the Moderation queue screen (side lane) and VM Website's boards; (c) something from VM Website.
4. **Contract first** (`_templates/feature-CONTRACT.md`, decision 0008) for the owner, then PRs, each `module-contract-lint`ed, tests first, and a mutant check.

## 5. Ask the owner, don't decide

- The bucket's CORS at Cloudflare (decision 0080), then a ~400 MB staging upload.
- Removing the worktrees `discography-0-1-0`, `discography-single-from-file-2fee24`, `remote-control-standby-7caa13` (each `node_modules` junction needs `cmd /c rmdir` first), and the ledger's two old assets (`/_blob/003d8ec2802a8e583d2eb07342fe72f4`, and the one replaced by this session's republish).
- Whether other modules' dates follow TimeAgo's US order.

## 6. Environment and traps

- **Suites:** no full local suite before a push. Changed modules' tests, `tests/`, `kernel/tests/contract/` (about 12 minutes), lint, types, Vitest (1 minute); CI's full suite gates landing.
- **Tools (met this session):** a `( ... ) &` subshell inside a background Bash call dies with it: use a `run_in_background` call each. A Python script with quotes and backslashes: Write it, then run it (a heredoc failed). `npm run api:types` rewrites every module's `web/schema.ts` with line endings only: `git checkout --` them and keep the kernel's. A subprocess's output on Windows: `encoding="utf-8", errors="replace"`.
- **Mutants:** a script that changes one line, runs the tests and restores the file in `finally`; wait for it before committing. An alive one is a missing test (two were).

## 7. IDs

- **Yours:** decisions 0086 to 0089; `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`. **The side lane's:** 0085, 0078, 0079; `discography_0004`, `kernel_0019`, `embeds_0001`. Hook 9 used none. PR numbers from GitHub just before each push (the next was 201).

## 8. Candidates for `knowledge/`

- A test that installs a process-wide registry puts back the one that stood before, never an empty one (CodeRabbit on #200; `refs` and `search` tests still install empty).
- Where a denial is promised, say who bypasses it (an owner), in the route's text, the contract and the spec.
- A cache key that holds the person, and no question while the person is unknown, is what keeps one person's answer from standing for the next.
- A mutant run finds defensive lines no test needs (a re-sort after `build` sorted): pass the test unsorted input.
