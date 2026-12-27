# Main lane (M5j): the owner's upload test, then Stripe on staging

Written 2026-12-25 at M5i's close, from the verified state. Main checkout `C:\DEV\AI-DevKit`, on `main`. The side lane runs beside you (`CLAUDE.md`, "Two lanes"); its prompt is `dev plans/2026-12-25-side-lane-m37-empty-note.md`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main` and deploys it to https://vybesite.com. Read its `docs/HANDOFF.md`; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Never type a key for the owner,** never ask for one in chat, never make a provider's account. Give the steps; the owner types.
- **Never sign up, seed or list variables on staging** (VM Website's rule). Reading its public pages and `/api/kernel/health` is fine.
- **What changes how a page looks lands only after VM Website measures it.** A fault found on staging is a failing test here first.
- Keep the buckets' names, account id and key ids out of this public repo.
- Claude's Stripe connector reaches a live account of another product: change nothing through it.

## 3. The state (verified 2026-12-25)

- **`main`:** fa4524ae (#305), then M5i's closing PR, which carries this file (#308; the side lane's #307 was closed unlanded, its Result riding in #308). Kernel `0.1.0-dev.11`. v1.0 at 91% (57 of 62). No other PR is open; the main checkout is on `main`.
- **Step 2b's code is all in:** #300 (ec326bcd) and #304 (c6c2bf70, media 0.2.14), each measured by VM Website. It closes on the owner's upload test.
- **Staging** runs VM Website's take of `main` at ec326bcd (#295 to #300; migrations `discography_0004`, `shop_0002`): checked 2026-12-25, it served the build VM Website's handoff names, health ok.
- **Not taken yet, on the owner's word:** #303 to #305: media's web and the kernel's `kit.css`, with one optional theme token (`ext.color-scheme`). No migration, no variable.

## 4. The job, in order

Most of it is the owner's to do: don't invent work while you wait. Ask the owner whether to take one of the side lane's picks meanwhile.

1. **The owner's upload test on staging:** a WAV of 60 to 100 MB on an album, opening another admin page in the same tab while it goes up (the tab stays open: closing it stops the upload); one reload of the tab while a file goes up, which the browser must ask about first, and staying keeps the upload going; a song by Players › Spotlight › Add track; both played on `/` and `/videos` on a computer and on an iPhone in Safari. A fault is a failing test first.
2. **VM Website measures the states** (`dev plans/contracts/video-and-players.md` §7, Live). Then step 2b is done: its status in `docs/progress.json`, `python -m tools.progress`, and the ledger.
3. **VM Website takes #303 to #305,** on the owner's word, which it asks for. It doesn't hold the test.
4. **Stripe on staging:** the owner's steps are `C:\DEV\VM Website\dev plans\2026-12-24-owner-steps-stripe.md` (a sandbox). Go on when the owner says "Stripe's connected": the webhook, then a test order. Needed before the launch, not the freeze (`dev plans/2026-12-06-v1-gate-evidence.md`).
5. **The freeze** (decision 0091) needs only the owner's word.

## 5. Ask the owner, don't decide

- **The silent video:** its file has sound. Right-click the site's tab: does it say "Unmute site"? Then Chrome muted the site.
- Which lane takes KS16 (it's with the side lane now); the freeze; r2.dev or a custom domain for the public bucket; leaning `CLAUDE.md` (172 lines); the rest of `docs/HANDOFF.md`'s questions.

## 6. Environment and traps

- `docs/HANDOFF.md`'s Notes hold M5i's traps. Python by path, `.venv/Scripts/python.exe -m …`, with `MECHFRAME_REQUIRE_DB=1`. Vitest: `node node_modules/vitest/vitest.mjs run --pool=threads --maxWorkers=2 <paths>`.
- Browser tests: `npm.cmd run build`, then `node node_modules/@playwright/test/cli.js test <spec> --project=chromium --workers=2`, one run at a time across both lanes.
- **A message to a VM Website session waits there until the owner lets it through:** tell the owner in the same turn. Its sessions roll over: find the newest live one first. It measures a local commit before the push.
- Nobody wakes you when CI passes (25 to 37 minutes): run one `gh pr checks <n> --watch` in the background.

## 7. IDs and evidence

- **Main lane:** decisions 0091 and 0118 to 0120; migrations `kernel_0025`, `shop_0003`, `discography_0005`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`. **Side lane:** decisions 0109, 0110; its migrations are in its prompt. PR numbers from GitHub just before each push.
- VM Website's measures of #304: `C:\DEV\VM Website\dev plans\2026-12-25-premerge-media-304.md`.

## 8. Promotion candidates (the owner approves)

- A message to a session in another permission mode waits for its owner: say so at once (`knowledge/owner.md`).
- A layout test that must hold in CI's font: work out the fit from natural widths, hold the layout to it, pin a few cases (`verify-real-pass`).
- A review bot's small note on a green head goes in the next PR: a push cancels the run (`git-and-ci-traps`).
- A row whose name must give way before its buttons: `flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere` on the name, `flex: none` on the buttons (`web-design-studio`).
- A test that counts a shared worker's jobs meets other tests' jobs: assert its own job (`verify-real-pass`).
