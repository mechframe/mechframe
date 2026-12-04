# Side lane (M24): downloads 0.1.0

Written 2026-12-04 by the main lane (M4x), after shop 0.1.0 (#219) landed. You are the side lane (`CLAUDE.md`, "Two lanes").

- **Where:** start in a new worktree under `.claude/worktrees/`, on a new branch from `main`. Use the main checkout's `.venv` python and a `node_modules` junction.
- **The main lane** builds shop 0.1.1's admin pages in the main checkout.
- **E2E:** tell the main lane before and after every run.

## The job

**downloads 0.1.0** (§2 C of `dev plans/contracts/marketplace.md`, approved 2026-12-02). It's hook 9's first real user.

**Read first:**
- the contract's §3, §7 and §8 (6 to 8);
- its "Changes after approval": shop 0.1.0's notes, and payments';
- `modules/shop/MODULE.md`.

**What it builds:**
- **Files** in the private bucket, uploaded straight from the browser through `kernel.uploads` (`public=False`). `REFS` gives `downloads.file`.
  - shop's Delivers offers that type only because downloads listens to `shop.order.paid` (`events.listeners`, decision 0087).
  - A file a variant delivers is in shop's `USES` ("Sold as <product>"): hold its delete with 409 `downloads.in_use`.
- **Grants** through hook 9's `GRANTS`, made on `shop.order.paid` (each line's `delivers`, once per file and order) and revoked on `shop.order.refunded`.
- **Links:** signed links, a use spent in their own transaction under a row lock. A guest's emailed key gets its own page; a member sees theirs in the account.
- **The rest:** `ATTENTION`, `privacy.py`, `public.ts`'s three hooks, and the admin page drawn to VM Website's board (`C:\DEV\VM Website\design\site\AdminDownloads.dc.html`, read only).
- **The slot `shop.order.actions`** ("Resend download links") is drawn by shop 0.1.1, the main lane's. Fill it by name; it's harmless until shop draws it.

**Tests:**
- The contract suite, over HTTP. Use `harness/stripe_fake.py` and shop's contract `Browser` as a pattern: an order paid on the fake makes the grant. No suite calls Stripe or a real bucket (moto's).
- The use counter's race, held in one session while another waits; see shop's `tests/backend/test_orders.py`, checked with a mutant.
- Vitest; e2e in both themes with axe.

**Landing:** one PR, version 0.1.0. Send its number to VM Website's newest Dev session at the push, and the sha when it lands.

## Files and IDs

- **Yours:** `modules/downloads/`; decision 0088 (and 0090 or 0079 if needed); migration `downloads_0001`. If downloads needs a harness probe, it goes in its own new file.
- **The main lane's:** `modules/shop` and `payments`; `docs/HANDOFF.md`, `CLAUDE.md`, `AGENTS.md` and the ledger; decision 0089; migration `shop_0002`.
- **The kit and the kernel** (`kernel/`) need the main lane's OK first.
- **Generated files:** take them from `main` and make them again after merging it, never merging them by hand. `CLAUDE.md` lists them.

## Rules

- **The targeted set before a push:** downloads' tests, `tests/`, `kernel/tests/contract/`, lint, types and Vitest. Read the PR number from GitHub just before pushing.
- **Pushes:** push once, then batch the review fixes.
- **Landing:** one chain: fetch, the ancestor check, push to main, then delete the branches (`&&`). Ask the main lane first if it's waiting on CI.
- **Reporting:** in the PR and in a "Result" section you add here.
