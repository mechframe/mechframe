# Side lane (M38): the words a live shop shows its owner, Pillow 13.1, then the owner's pick

Written 2026-12-26 by the main lane, from the verified state. **Start it in a worktree** under `.claude/worktrees/` (`CLAUDE.md`, "Two lanes"): `discography-single-from-file-2fee24`, M37's, can be used again once it's clean (`git fetch`, then `git switch -c <branch> origin/main` in it). The main lane runs beside you in the main checkout.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main`. Read its notes; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Never touch** `docs/HANDOFF.md`, `CLAUDE.md`'s "Current state" or "Last Completed Task", `docs/progress.json` or the ledger. Report in your PR and in this file's Result.
- **The main lane's freeze** touches `SPEC.md`, and the `module.json` of blog, community and payments: tell it before you open a PR in payments.
- **Staging's Stripe takes real money:** never place an order or a refund there, and never open the shop. The owner alone does all three.
- **A fault's test is seen failing before its fix.** What changes how a page looks, or its words, lands only after VM Website measures it.
- **A kernel contract change steps the build** (decision 0102; `0.1.0-dev.12` is next): agree it with the main lane first.
- **One end-to-end run at a time:** tell the main lane before and after, and before you land.

## 3. The state (verified 2026-12-26)

- `main` is 11f2d271 (#313), then the main lane's closing PR. Kernel `0.1.0-dev.11`; payments 0.1.7, shop 0.1.9, media 0.2.14, featured 0.2.8, downloads 0.1.10. No other PR was open.
- M37 landed #311, #309 and #313: its Result, with its traps, is `dev plans/done/2026-12-25-side-lane-m37-empty-note.md`.

## 4. The job, in order, one PR each

1. **"Test order" on a site that takes real cards.** Before the Marketplace opens, its owner checks it with an order. If the site's key is live, that order charges a real card, but the pages still call it a test:
   - `modules/payments/web/api.ts`, `STEP_WORDS.test_order`: "Check that test payments work", "Buy something in test mode, end to end…";
   - `modules/payments/web/pages/AdminPayments.tsx`, the closed banner: "only you can check out: a test order", and the step's button, "Run a test order", which `STEP_WORDS` doesn't reach;
   - `modules/shop/web/pages/ProductsAdmin.tsx`, `closedWhy`: "place a test order";
   - VM Website's own cart, `site/cart/CartView.tsx`: "this will be a test order". That one is theirs to change.
   - The page already knows its `mode`. **Put the wording to the owner first,** with pros and cons and your pick: words that change with the mode (exact, more to draw and test), or one wording true in both (smaller, vaguer). AdminPayments is a VM Website board, so its words move there too.
2. **Pillow 13.1, once it's out** (planned for 2027-01-02; 13.0.0 was the newest on 2026-12-26): raise the floor in `requirements.in`, compile the pins again, remove CVE-2026-137940 from `tools/pip_audit_allow.json` (decision 0116). **The entry ends 2027-01-15, and CI fails on every PR after that:** if 13.1 is late, ask the owner before then.
3. **Then the owner's pick,** each with pros and cons and yours: one copy of `tabHold` in the kit (three modules and `ui/unsaved.ts` have it; a kernel build step); an answer for a 404 or 405 from the API itself, whose `detail` is empty; anything VM Website sends.

## 5. Ask the owner, don't decide

- Any kernel contract, any wording, anything outward-facing, and anything from after v1.0 (the module roadmap).

## 6. Environment and traps

- The worktree uses the main checkout's `.venv` python and a junction to its `node_modules`; `cmd /c rmdir` the junction before `git worktree remove`.
- `MECHFRAME_REQUIRE_DB=1` for every local pytest; never give pytest a path list that may be empty (it runs everything).
- Vitest with `--pool=threads --maxWorkers=2`. Browser tests from a throwaway config in `test-results/e2e-config/`, its `outputDir` in the scratchpad, its `webServer` timeout 300 s; delete it before lint. Never beside pytest.
- After merging `main`: `npm.cmd run api:check`, `$env:PYTHONPATH = "cli"; python -m mechframe catalog --check` (in Git Bash, `PYTHONPATH=cli python -m mechframe catalog --check`), and `--check` on `python -m tools.openapi`, `tools.themes`, `tools.event_schemas`, `tools.host_variables` and `tools.site_template`.
- A message to a VM Website session waits until the owner lets it through: tell the owner in the same turn.
- Nobody wakes you when CI passes (25 to 37 minutes): one `gh pr checks <n> --watch` in the background.

## 7. IDs

- **Yours:** decisions 0109 and 0110; migrations `community_0005`, `embeds_0001`, `kernel_0020`, `kernel_0024`.
- **The main lane's:** decisions 0091, 0118 to 0120; `kernel_0025`, `shop_0003`, `discography_0005`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- PR numbers come from GitHub, read just before the push.

## 8. At the close

Fill in the Result below (what landed, the versions, what's left, IDs used, up to five promotion candidates) and tell the main lane.

## Result

**State, 2026-12-29.** The owner asked both lanes to finish what they were on and hand off, so jobs 2 and 3 weren't started.

- **Landed: #318** (13bfc460, 2026-12-29), payments 0.1.9 and shop 0.1.10, by fast-forward on green CI with no review thread open.
  - **The words follow the key,** the owner's pick over one wording for both modes. With a live key the banner says an order charges a real card, step 2 reads "Check that real payments work", and its button "Place a real order". With a test key or none, nothing moves. Products says "place an order to check it" for either.
  - **The step's tick follows the key too,** the owner's pick: opening on a live key needs one paid live order, and refunding it keeps the tick. A Marketplace that's already open stays open when its keys change.
  - **A race CodeRabbit found:** a key changed as the owner opened could be merged into the save after the steps were checked. A key's change and a save of the money settings now hold `service.SETTINGS_LOCK` from their read to their commit; `test_opening_lock.py` fails with the lock off.
  - VM Website measured it right at 4dec9d93, on a stand-in Stripe, at 1440, 768, 390 and 320. No web file changed after that.
- **Open: payments 0.1.10,** branch `fix/roles-order-words`, this file's PR. On Roles, the Payments permission's line ends "place an order to check it while it's closed" (the owner's words, 2026-12-28). One line in `module.json`; no code and no migration. **It lands only after VM Website measures the Roles page.**

**The owner's picks:** "Words follow the key"; "The tick follows the key"; the line for VM Website's own cart and product pages, "The Marketplace isn't open yet: only you can check out, to try it before it opens." (built there, live separately); "yes" to the Roles line.

**IDs used:** none. Decision 0086 was amended. Decisions 0109 and 0110 and section 7's four migrations are still free.

**For VM Website, taking `main`:** #318, web and backend of payments and shop.

**Left:**
- **Pillow 13.1, the next side lane's first job:** 13.0.0 was still the newest on PyPI on 2026-12-29. It's planned for 2027-01-02. The allowlist's entry ends 2027-01-15, and CI fails on every PR after that: if 13.1 is late, ask the owner before then.
- **Then the owner's pick,** section 4's job 3.
- **A discography web test failed once** in a full Vitest run beside other suites: "asks before the tab closes between two songs, while the first one's track is being made" (`Bucket.puts` 2, not 1). Alone, its file passes, and CI passed. An upload left over from an earlier test is the likely cause, not proven.

**Traps met:**
- A test that sleeps and then trusts that another session is waiting on a lock can pass without the lock. Ask `pg_locks` for the queued request, and always end the waiting task, or a failure hangs the teardown.
- A review fix pushed while CI runs starts it and the bots again: #318 took five pushes. Batch what's known first.
- Auto-fix can't be turned on until the owner counts the PR as the session's ("Linked by Claude" on its row).
- The local suites are slower beside other sessions' work: `tests` and `cli/tests` took 14 minutes in one part.

**Promotion candidates:**
1. "Prove a lock test by running it with the lock taken out, and wait on `pg_locks`, never a sleep", for `verify-real-pass`.
2. "A check made before the save's own lock can be passed by a change between them: hold one lock from the read to the commit", for a backend skill.
