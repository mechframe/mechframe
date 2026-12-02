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
2. **VM Website's Dev 36 sent its measures** of media 0.2.2's Video tab against its board (read `C:\DEV\VM Website\dev plans\2026-12-02-adminmedia-video-tab-parity.md`; the stage C pages found nothing of ours). **V2** (16 px under the preview, the board 14) and **V3** (the Title and YouTube link text 1 px low) are CSS fixes, media 0.2.3, a parity spec first. **V1**, Replace for a video (a new file in place keeping its id, as the Images panel's does), needs a contract change for the owner first: say whether title, poster, captions and the YouTube link carry over. Send Dev 36 the PR number at each push and landing.
3. **Ask the owner which is next:** (a) **step 5's contract** (payments, shop, downloads), which I recommend: `downloads` is hook 9's first user (`downloads.file` through `entitlements.py`, guests' purchases kept by address, counted uses spent in its own transaction: `dev plans/contracts/entitlements.md` §2, `docs/plans/vibrant-mindz-module-plan.md` §5, `extraction/downloads.md`); (b) **community's build**, which waits for the Moderation queue screen (side lane) and VM Website's boards; (c) something from VM Website.
4. **Contract first** (`_templates/feature-CONTRACT.md`, decision 0008) for the owner, then PRs, each `module-contract-lint`ed, tests first, and a mutant check.

## 5. Ask the owner, don't decide

- The bucket's CORS at Cloudflare (decision 0080), then a ~400 MB staging upload.
- Removing the worktrees `discography-0-1-0`, `discography-single-from-file-2fee24`, `remote-control-standby-7caa13` (each `node_modules` junction needs `cmd /c rmdir` first), and the ledger's two old assets (`/_blob/003d8ec2802a8e583d2eb07342fe72f4`, and the one replaced by this session's republish).
- Whether other modules' dates follow TimeAgo's US order.

## 6. Environment and traps

- **Suites:** no full local suite before a push: changed modules' tests, `tests/`, `kernel/tests/contract/` (about 12 minutes), lint, types, Vitest; CI gates landing.
- **Tools (met this session):** a `( ... ) &` subshell inside a background Bash call dies with it: use a `run_in_background` call each. A Python script with quotes and backslashes: Write it, then run it (a heredoc failed). `npm run api:types` rewrites every module's `web/schema.ts` with line endings only: `git checkout --` them and keep the kernel's. A subprocess's output on Windows: `encoding="utf-8", errors="replace"`.
- **Mutants:** one line changed, the tests run, the file restored in `finally`; wait before committing. An alive one is a missing test.

## 7. IDs

- **Yours:** decisions 0086 to 0089; `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`. **The side lane's:** 0085, 0078, 0079; `discography_0004`, `kernel_0019`, `embeds_0001`. Hook 9 used none. PR numbers from GitHub just before each push (the next was 201).

## 8. Candidates for `knowledge/`

- A test that installs a process-wide registry puts back the one that stood before, never an empty one (CodeRabbit on #200; `refs` and `search` tests still install empty).
- Where a denial is promised, say who bypasses it (an owner), in the route's text, the contract and the spec.
- Key a cached answer by the person, and ask nothing while the person is unknown.
