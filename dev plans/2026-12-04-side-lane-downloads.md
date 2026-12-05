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

## Result (2026-12-05, side lane M24)

- **PR #221**, branch `claude/side-lane-downloads-0-1-0-bd0df8`: downloads 0.1.0, decision 0088, migration `downloads_0001` (after `kernel_0017`). What it does: `modules/downloads/MODULE.md`. What differs from §2 C: the contract's "Changes after approval", downloads' entry.
- **Tests:** backend 13 (the last use's race held in one session while another waits, and a link signed before its use is spent with storage off, each checked with a mutant; privacy and erasure; the files list's pages; a grant alone holding a delete); the contract suite 31, over HTTP with `harness/stripe_fake.py` and moto; Vitest 13; e2e 2, both themes with axe. Coverage 87%. The targeted set (downloads', shop's and payments' tests, `tests/`, `kernel/tests/contract/`) found one thing, the migration's kernel dependency, fixed; then lint, types and Vitest (1549) clean.
- **The e2e** hears purchases from a new harness probe, `harness/probe_orders.py` (`probe-orders`, emitting shop's own `shop.order.paid` and `.refunded`), mounted in `harness/testing.py`: a real purchase goes through payments, whose spec resets the site's Stripe settings while others run. It runs in the general project, not "marketplace" (the main lane agreed).
- **The review, one push:** Codex (2) and CodeRabbit (6 inline, 20 in its summary). Fixed, each with a test seen failing first: both lists page; a guest's purchase joins the account whose confirmed address paid it (at delivery, and on `auth.user.verified`); an erasure is kept 30 days so a queued purchase heard after it makes nothing; a gone file is in the admin's Activity; the email names no account's Downloads with `in_account` off (`downloads.ready_keys`); a revoked key says "refunded or revoked"; the Rules card, Add a file and the account's Downloads keep what's in hand. The tests: backend Rules reset before each test, storage blanked against `.env`, the race seen waiting on the lock (`pg_stat_activity`), erasure rolled back by the caller, a grant alone holding a delete, an order's resend rotating the key, the signed link fetching the file's own bytes, Vitest's dates local and no request unanswered. Kept, with reasons on the threads: the delete racing a variant's save (hook 11's), and the page's one permission; `GET /mine` unpaged (below).
- **A chore folded in:** CI's npm audit met a new advisory, GHSA-3924-r96c-gp9w (minimatch 11.0.6 to 11.0.9, dev-only, low). The override is now 11.0.10 (`package.json`, `package-lock.json`, the site template's two files made again); no allowlist entry.
- **Left for the main lane:**
  - `docs/progress.json` and the ledger: step 5's note gains downloads 0.1.0 and #221.
  - Hook 11: a delete and a new reference to the same thing can both commit (read, not locked); closing it is the kernel's `refs`, for media, featured and downloads alike.
  - The kernel's admin routes and nav entries name one permission; "any of" would let a role with only `downloads.access.manage` open Downloads.
  - Filling the slot `shop.order.actions` with `ResendLinks` (props `{orderId, number, status, delivers}`) once shop 0.1.1 names it: a downloads 0.1.1 patch.
- **For VM Website:** `Options(path="/marketplace/downloads")` in `app/site/options.py`, and its key page drawn from `useKey`; Account › Downloads is the `account.section`.
- **Follow-up (contract lint):** `GET /mine` answers every purchase a person has, not a page: bounded by what one person buys, but not cursor-paginated as SPEC asks of lists. `GET /admin/files` and the purchases page (Codex on #221).
