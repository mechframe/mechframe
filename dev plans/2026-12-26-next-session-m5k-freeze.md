# Main lane (M5k): the v1.0 freeze, on the owner's word

Written 2026-12-26 at M5j's close, from the verified state. Main checkout `C:\DEV\AI-DevKit`, on `main`. The side lane runs beside you (`CLAUDE.md`, "Two lanes"); its prompt is `dev plans/2026-12-26-side-lane-m38-live-words-pillow.md`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main` and deploys it to https://vybesite.com. Read its `docs/HANDOFF.md`; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Staging's Stripe takes real money** (live mode, the owner's choice). Never place an order or a refund, and never press Open it: the owner does all three.
- **Never type a key for the owner,** never ask for one in chat, never make a provider's account. Claude's own Stripe connector isn't the site's connection: change nothing through it.
- **Never sign up, seed or list variables on staging.** Reading its public pages and `/api/kernel/health` is fine.
- **What changes how a page looks lands only after VM Website measures it.** A fault found on staging is a failing test here first.
- Keep the buckets' names, account id and key ids out of this public repo.

## 3. The state (verified 2026-12-26)

- **`main`:** 11f2d271 (#313), then documents only: #314 and a correction to it. Kernel `0.1.0-dev.11`. v1.0 at 93% (58 of 62). No other PR was open.
- **Step 2b is done:** the owner's uploads passed on a computer and an iPhone, and VM Website measured the live states.
- **Stripe on staging:** connected; **checkout and refunds are unproven.** The owner said an order and its refund both worked, but VM Website's session found neither in the site's records (11:38 pm Eastern). It comes before the launch, not the freeze.
- **Staging** runs `main` at 11f2d271, #313 included: health ok, by its public address and VM Website's handoff.

## 4. The job, in order

1. **The freeze** (decision 0091), once the owner says yes. If they haven't, ask first, with the pros and cons in `docs/HANDOFF.md`. The gaps the gate found are closed (`dev plans/2026-12-06-v1-gate-evidence.md`). In one PR:
   - run the gate's rows again for blog, community and payments on today's `main` (the evidence is from 2026-12-06, and all three have changed since), and add what you find to that file;
   - the decision record 0091, and SPEC's title, version line and change log ("v1.0");
   - `status` from `experimental` to `stable` in those three modules' `module.json`, then `mechframe catalog` and `python -m tools.host_variables`; `docs/COMMANDS.md` lists what else to make again if a version changes;
   - ask before you change a version number: whether the kernel leaves `0.1.0-dev.11`, and whether the three modules go to 1.0.0. The evidence names only their status.
2. **What VM Website sends,** a failing test first.
3. **Then ask the owner** what comes next: the site's launch is VM Website's, and `docs/plans/module-roadmap.md` is after v1.0.

## 5. Ask the owner, don't decide

- The freeze, and the version numbers with it.
- The order on staging: where it was placed, if they haven't said (`docs/HANDOFF.md`).
- The silent video ("Unmute site"?), the public bucket's address, leaning `CLAUDE.md` (172 lines): each in `docs/HANDOFF.md` with its pros and cons.

## 6. Environment and traps

- `docs/HANDOFF.md`'s Notes hold M5j's traps. Python by path, `.venv/Scripts/python.exe -m …`, with `MECHFRAME_REQUIRE_DB=1`. Vitest: `node node_modules/vitest/vitest.mjs run --pool=threads --maxWorkers=2 <paths>`.
- Browser tests: `npm.cmd run build`, then `node node_modules/@playwright/test/cli.js test <spec> --project=chromium --workers=2`, one run at a time across both lanes.
- A message to a VM Website session waits there until the owner lets it through: tell the owner in the same turn, and find its newest live session first.
- Nobody wakes you when CI passes (25 to 37 minutes): one `gh pr checks <n> --watch` in the background.

## 7. IDs

- **Main lane:** decisions 0091 and 0118 to 0120; migrations `kernel_0025`, `shop_0003`, `discography_0005`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`. **Side lane:** in its prompt. PR numbers from GitHub just before each push.

## 8. Promotion candidates (the owner approves)

- Before steps for a site another session runs, read that session's newest notes, uncommitted ones too: M5j gave test-card steps for a site in live mode (`knowledge/owner.md`).
- Read every address and button name in the code before giving it to the owner (`verify-real-pass`).
- A line that explains a button is tested at the sizes where the button is off screen (`verify-real-pass`).
- One slow test file sets a parallel run's time: split it by test id (`verify-real-pass`).
