# Next session, main lane (M4v): V1's contract, then the owner's pick (likely step 5: payments, shop, downloads)

Run from `C:\DEV\AI-DevKit`, the main checkout, on `main`. Follow this file from section 4. The project is in `CLAUDE.md`: MechFrame is a library of website modules an agent copies into a site; nothing of it is deployed yet.

## 2. Rules not in a CLAUDE.md

- **You're the main lane** ("Two lanes" in `CLAUDE.md`). Tell the side lane before and after every e2e run; never switch the main checkout's branch for anyone else's work.
- **The side lane** (worktree `roster-contract-owner-a7eeaa`) takes featured's F5 and F6 (`dev plans/2026-12-02-side-lane-f5-f6-featured.md`). Ask it to land nothing while you wait on CI for a landing: each of its landings costs you a merge and a 20-minute rerun.
- **VM Website:** send its newest Dev session each PR number at the push and the landing. Never edit `C:\DEV\VM Website`.
- **Landing is one chain:** `git fetch && ancestor check && push to main && { checkout main; delete the branches; }`. Never `;` before the cleanup (it closed #203 once). **Don't poll CI** (the app's rule): Auto-fix wakes you on failures and comments, not success: give the owner the finish time in Eastern and ask for "land it".

## 3. State (verify it)

Checked 2026-12-02, about 21:10 Eastern (02:10 UTC):
- **`main`:** 44027de (#203), then this handoff's docs PR (`docs/m4u-close`): land it first if it's open, by CI result alone.
- **Open:** nothing. **Versions:** media 0.2.3, comments 0.1.4, featured 0.2.1, discography 0.1.8, roster 0.1.3, blog 0.1.10, reactions 0.2.1. Hooks 1 to 9, 11 and 12 are in. Progress 85% (53 of 62).
- **Landed this session:** hook 9 (#200), media 0.2.3 (#203), the kernel's Moderation queue (#202, #204, #205).

## 4. The job, in order

1. **Land the handoff PR**, then republish the ledger (`dev plans/progress-ledger/README.md`; the classifier refuses its last step, deleting the old asset: do 2 to 4 and tell the owner).
2. **V1, Replace for a video** (VM Website's ask; its record `C:\DEV\VM Website\dev plans\2026-12-02-adminmedia-video-tab-parity.md`): a new file in place keeping the video's id, as the Images panel's does. A new route, so **a contract first** for the owner (`_templates/feature-CONTRACT.md`, decision 0008; add it to `dev plans/contracts/video-and-players.md` or a file of its own): say whether title, poster, captions and the YouTube link carry over, and what the file's checks and the bucket's old file do.
3. **Ask the owner which is next:** (a) **step 5's contract** (payments, shop, downloads), which I recommend: `downloads` is hook 9's first user (`downloads.file` through `entitlements.py`, guests' purchases kept by address, counted uses spent in its own transaction: `dev plans/contracts/entitlements.md` §2, `docs/plans/vibrant-mindz-module-plan.md` §5, `extraction/downloads.md`); (b) **community's build** (`dev plans/contracts/community.md`), waiting only for VM Website's boards; (c) something from VM Website.
4. **Contract first** for the owner, then PRs, each `module-contract-lint`ed, tests first, and a mutant check.

## 5. Ask the owner, don't decide

- The bucket's CORS at Cloudflare (decision 0080), then a ~400 MB staging upload.
- Removing the worktrees `discography-0-1-0`, `discography-single-from-file-2fee24`, `remote-control-standby-7caa13` (each `node_modules` junction needs `cmd /c rmdir` first), and the ledger's two old assets.
- Whether other modules' dates follow TimeAgo's US order.

## 6. Environment and traps

- **Suites:** no full local suite before a push: changed modules' tests, `tests/`, `kernel/tests/contract/` (about 20 minutes with the e2e DB shared), lint, types, Vitest; CI gates landing.
- **Tools:** a `( ... ) &` subshell in a background Bash call dies with it: one `run_in_background` call each. A Python script with quotes and backslashes: Write it, then run it. `npm run api:types` rewrites every module's `web/schema.ts`: `git checkout --` only a file whose change is line endings alone, and keep any other change (V1's new route's types, for one). A version bump: `tools.openapi`, `mechframe catalog` (`PYTHONPATH=cli`), `tools.host_variables`.
- **Browser first:** measure a board's number in the e2e browser before changing CSS (the 16 px was a margin on the poster's image class, not the stage's). Mutants: one line changed, the tests run, the file restored in `finally`; an alive one is a missing test.

## 7. IDs

- **Yours:** decisions 0086 to 0089; `comments_0002`, `blog_0002`, `kernel_0018` (after `kernel_0019`), `media_0003`. **The side lane's:** 0085, 0079; `discography_0004`, `embeds_0001`. PR numbers from GitHub just before each push.

## 8. Candidates for `knowledge/`

- A landing is one `&&` chain; the branch is deleted only after the push to main.
- A test's order must not depend on random ids; a registry a test installs is put back as it stood.
- Where a denial is promised, say who bypasses it; key a cached answer by the person.
