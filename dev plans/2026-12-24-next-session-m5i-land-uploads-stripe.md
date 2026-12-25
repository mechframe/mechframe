# Main lane (M5i): land #300, then the owner's upload test and Stripe

Written 2026-12-24 at M5h's close, from the verified state. Main checkout `C:\DEV\AI-DevKit`, on `main`. The side lane runs beside you (`CLAUDE.md`, "Two lanes"); its prompt is `dev plans/2026-12-24-side-lane-m36-small-faults.md`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main` and deploys it to https://vybesite.com. Read its `docs/HANDOFF.md`; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Never type a key for the owner,** never ask for one in chat, never make a provider's account. Give the steps; the owner types.
- **Never sign up, seed or list variables on staging** (VM Website's rule).
- **What changes how a page looks lands only after VM Website measures it.** A fault found on staging is a failing test here first.
- Keep the buckets' names, account id and key ids out of this public repo.

## 3. The state (verified 2026-12-24)

- **`main`:** 6016368f (#299), then the docs PR that carries this file. Kernel `0.1.0-dev.11`. v1.0 at 91% (57 of 62).
- **#300, open:** `feat/ask-before-leaving-upload`, in the worktree `.claude/worktrees/leave-upload`. Run `git pull --ff-only` there first, and check that its HEAD is what `gh pr view 300 --json headRefOid --jq .headRefOid` prints: after 4343cf6e, a commit answers cubic's second review (a long file name no longer widens Media's panel). The owner's "Carry on": a new song or video goes on uploading while other admin pages are used in the same tab; closing or reloading the tab asks; replacing a video, and Players' uploads, still ask first. media 0.2.13, discography 0.1.11, featured 0.2.7. No migration. Web tests (303) and the three modules' browser tests pass here; CI was still running at the close; no review thread was open.
- **VM Website** was asked on 2026-12-24 to measure #300's head: check that its verdict names a commit with all of the code you land (a later merge of documents alone needs no new measure). Staging runs `main` at 426a34ea (to #294); its take of #295 to #300 is one take, on the owner's word, with migrations `discography_0004` and `shop_0002`.

## 4. The job, in order

1. **Land #300.** Read its checks, its threads and VM Website's word (`gh pr view 300`; `C:\DEV\VM Website\dev plans\2026-12-24-premerge-leaving-up4.md`). A fault is a failing test first. Merge `main` in: if `docs/PROGRESS.md` or `rows.json` conflicts, take `main`'s and run `python -m tools.progress`. Then fast-forward, delete the branch, remove the worktree (`cmd /c rmdir` its `node_modules` first), and update `CLAUDE.md`'s versions.
2. **VM Website takes `main`,** on the owner's word, which it asks for.
3. **The owner's upload test on staging:** a WAV of 60 to 100 MB on an album, opening another admin page in the same tab while it goes up (the tab stays open: closing it stops the upload); a song by Players › Spotlight › Add track; both played on `/` and `/videos` on a computer and on an iPhone in Safari. VM Website then measures the states (`dev plans/contracts/video-and-players.md` §7, Live), and step 2b closes.
4. **Stripe on staging:** the owner's steps are written, `C:\DEV\VM Website\dev plans\2026-12-24-owner-steps-stripe.md` (a sandbox). Its test order is needed before the launch, not the freeze (`dev plans/2026-12-06-v1-gate-evidence.md`).
5. **The freeze** (decision 0091) needs only the owner's word.

## 5. Ask the owner, don't decide

- **The silent video:** its file has sound. Right-click the site's tab: does it say "Unmute site"? Then Chrome muted the site.
- The freeze; r2.dev or a custom domain for the public bucket before launch; leaning `CLAUDE.md` (171 lines); the rest of `docs/HANDOFF.md`'s questions.

## 6. Environment and traps

- `docs/HANDOFF.md`'s Notes. Python by path, `.venv/Scripts/python.exe -m …`, with `MECHFRAME_REQUIRE_DB=1`. Vitest: `node node_modules/vitest/vitest.mjs run --pool=threads --maxWorkers=2 <paths>`.
- Browser tests: `npm.cmd run build`, then two workers, one run at a time across both lanes. From a worktree, a throwaway config in `test-results/e2e-config/`, deleted before lint.
- With #300 an upload outlives its page, never its tab: a web test lets go of the tab's hold and waits for the old page to go before it lands a file.
- Nobody wakes you when CI passes (25 to 38 minutes): ask the owner to say "land".

## 7. IDs

- **Main lane:** decisions 0091 and 0118 to 0120; migrations `kernel_0025`, `shop_0003`, `discography_0005`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- **Side lane:** decisions 0109, 0110; its migrations are in its prompt. PR numbers from GitHub just before each push.

## 8. Promotion candidates (the owner approves)

- React Router asks only the last blocker registered: one leave guard per page (`vite-env-and-build-config`, or a new React skill).
- A question open while its facts change keeps its buttons and changes only its words (`verify-real-pass`).
- CI's fonts are wider than this PC's: hold a dialog's size by the longest words, not by a measured height (`verify-real-pass`).
- A presigned part needs its `ETag` exposed by the bucket's CORS (`connector-builder`).
- A second rule for a taken CSS class breaks its other users: search the name first (`git-and-ci-traps`).
