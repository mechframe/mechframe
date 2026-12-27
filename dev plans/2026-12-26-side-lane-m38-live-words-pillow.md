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

