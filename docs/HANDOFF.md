# Handoff

Overwritten every session. This one: 2026-12-03 to 12-04, Claude Code on the owner's machine, session M4w, the main lane (one context compaction partway through).
- **Landed:** #211, payments 0.1.0 (9aa46d5), the Marketplace's first PR; then #213, payments 0.1.1, VM Website's board parity (PY1, PY2 and the money note's 10px; b2d3157); then #215, payments 0.1.2 (PY7, 0666240); then #216, payments 0.1.3 (PY3, PY5, PY9; 744b38c); then #217, payments 0.1.4 (PY10 to PY13) and community 0.1.1 (a mention's caret), with this handoff's changes.
- **Open:** nothing. The side lane landed #214, community 0.1.0 (ab6eb63), and removed its worktree.
- **`main`** holds #217 (payments 0.1.4) on top of #214 (community 0.1.0, ab6eb63) and #216 (744b38c). Progress is 85% (53 of 62). Step 5 (the Marketplace) is "next": payments is in, shop and downloads are left.

## State

- **payments 0.1.0 (#211, decision 0086):** Stripe's hosted Checkout for any module through `payments.public` (`start`, `checkout`, `details`, `refund` and four reads).
  - **The webhook:** signed and checked within 300 s of the kernel's clock; each event id kept once; one transaction. Five Stripe events (the review added `refund.updated` and `refund.failed`). It emits `payments.checkout.completed`, `.expired` and `payments.refund.issued`, in that order even when Stripe's refund notice comes first.
  - **Refunds:** `refund()` refunds what's left after a part refunded in Stripe's dashboard; a failed refund stays failed, may be tried again, and raises the Dashboard's `payments.refund_failed`.
  - **The currency lock:** an advisory lock keeps the currency every open checkout was made in (`service.CURRENCY_LOCK`).
  - **Marketplace › Payments,** to VM Website's AdminPayments board: Connect Stripe, the five steps, the notices' check, the money settings and Open it.
  - **The Dashboard's** `payments.connect` and `payments.notices`, and the daily `payments.prune_events`.
  - **The kernel's `OWN_ROUTE`,** the owner's choice: a module's `schemas.py` names fields the Settings form's save refuses (SPEC 7). `tools/host_variables` names the page that saves them (`OWN_PAGES`).
  - `stripe` 17.1.0 is pinned with hashes. `harness/stripe_fake.py` stands in for Stripe (sessions, refunds, endpoints, signed notices, a hosted page), and `harness/probe_payments.py` is a seller the test support mounts.
  - **Tests:** 31 contract, 24 backend and 12 Vitest; backend coverage 92% at the first push; e2e in both themes with axe; `module-contract-lint` clean. The review threads (Codex, CodeRabbit) were answered in three fix pushes; the later two took CodeRabbit's follow-ups (Save waits for the read after a conflict; a dashboard refund first heard failed is kept; the fake keeps its deadline and its idempotency per mode). One, binding the fakes per app rather than per process, waits for its own PR.
  - **The contract's "Changes after approval"** lists every way it differs from §2 A.
- **payments 0.1.1 (#213):** VM Website took 0.1.0 (its 129fa3a, on staging, Stripe not connected) and measured AdminPayments against its board. PY1: payments' small text was `font-size: var(--mf-type-small)`, invalid because the token is a whole `font`, so 16px; it's `font:` now, at the board's 14, 13 and 12px. PY2: the board's gaps and the side cards' 18px, then the money note 10px under its form (the owner's yes, through VM Website). `payments.spec.ts` measures both, in both themes at 1440 and 390, before its flow.
- **payments 0.1.2 (#215):** VM Website took 0.1.1 (its 4f64ed3, on staging) and measured PY1, PY2 and the note as the board's. PY7: 0.1.1 set a provider's name to the softer `--mf-color-text`; it inherits the admin frame's `--mf-color-text-strong` again, as the board draws it, at 14px. PY8: `type.small`'s 150% line height stays, and the owner redraws the board to it.
- **payments 0.1.3 (#216):** the owner picked every recommended option on PY3 to PY6, and added PY9. PY3: Open it is the secondary button until every earlier step is done, then primary, so the page's one primary is the next step's. PY5: in payments' form, Sales tax's switch label takes the field label's style (the theme's meta size, muted, 400), as Currency's. PY9: the page's stack is 20px, so the cards sit 20px under the alert. PY4 (the words), PY6 (no Dashboard warning row) and Check disabled until connected are the board's side. `payments.spec.ts` checks all three, each seen failing first.
- **community 0.1.0 (#214, decision 0085), the side lane's:** channels, messages, threads, mentions, holds, slow mode, announcements, reports and the live socket through Postgres `LISTEN`/`NOTIFY`; Admin › Community › Channels; the kernel's `get_db` and `module_is_on` take `HTTPConnection`. Its Result is in `dev plans/2026-12-02-side-lane-community-build.md`. VM Website took 0.1.0 at ab6eb63 and keeps its own stand-in at `/community` until 0.1.2 draws the boards (the owner's call). Step 4 stays "next" till then: the take's CM1 to CM6 (the guest page) and CA1 to CA5 (AdminChannels), then canvas 149's signed-in states (CW1 to CW4, the owner's words). community 0.1.1 (#217) fixed a race #217's Web check met: a picked mention's caret was set a frame late, so a key typed first landed behind it ("hi" sent as "ih"); it's set as the words commit now, and a test holds the frame to prove it.
- **payments 0.1.4 (#217):** VM Website took 0.1.3 (its 5960be1, on staging) and measured PY3, PY5 and PY9 closed, then four more, there since 0.1.2; the owner asked for all four. PY10: no gap between a provider's words and its pill, so Stripe's line wraps as the board's. PY11: no rule above Sales tax's row in payments' form (the kit's admin switch keeps its rule elsewhere). PY12: a step's mark 26px with its border inside. PY13: the grid 20px both ways, stacking at 960px, where every admin board stacks. `payments.spec.ts` checks each, seen failing first.
- **Step 2b** has every PR in and waits for the owner's CORS and VM Website's measures.

## Next

1. **Main lane:** `dev plans/2026-12-03-next-session-m4x-shop.md`: shop 0.1.0 (§2 B, decision 0087), then downloads 0.1.0.
2. **Side lane:** `dev plans/2026-12-04-side-lane-community-boards.md`: community 0.1.2, VM Website's board patch on the owner's word (VM Website calls it 0.1.1; #217 took that number).

## Open questions for the owner

- **A public `is_live` for modules** (a kernel contract change): community's socket can't check the kernel's idle and staff session lifetimes, private in `auth.sessions`, so it checks the session's row, end and epoch and asks again over HTTP every 10 minutes (#214's description).
- **Stripe:** test keys on staging, and the webhook endpoint in Stripe's dashboard (payments' `MODULE.md`, Install notes), for a test order on staging.
- **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **Removing the old worktrees** `discography-0-1-0`, `discography-single-from-file-2fee24`, `remote-control-standby-7caa13`, `roster-contract-owner-a7eeaa` and `featured-f5-f6-players-44be67` (each `node_modules` junction needs `cmd /c rmdir` first), and **the ledger's old assets**.
- **Dates:** whether other modules' dates follow TimeAgo's US order.
- **Two "Replace" buttons** in a video's panel when it has captions: whether the captions one becomes "Replace captions".

## Notes

- **IDs:**
  - **The main lane used** decision 0086 and migration `payments_0001`. **It has left** decisions 0087 (shop) to 0089, and migrations `shop_0001`, `downloads_0001`, `comments_0002`, `blog_0002`, `kernel_0018` and `media_0003`.
  - **The side lane has** 0085 and 0079, and `community_0001`, `discography_0004`, `embeds_0001` and `kernel_0020`.
- **Traps met:**
  - The whole-app OpenAPI spec merges schemas by name. A module schema named like a kernel one (`Checked`) renamed the kernel's in the committed spec, so give module schemas their own names.
  - `When` in kernel answers is a string: send a datetime with `.isoformat()`.
  - Running mypy on one file leaves a cache the project-wide run then trusts (`payments` has no `public`). `rm -rf .mypy_cache` and rerun.
  - The route audit refuses a router-level `public` beside a route's permission: give each route its own access.
  - Playwright's `getByText` matches case-insensitive substrings, so "Test mode" also hit a toast and a step. Use `{ exact: true }`.
  - `kernel/tests/auth/test_tables.py` wants an index on every foreign key: CI failed #211's first push on `payments_refund.by`.
  - Contract suites move the kernel's clock and leave it moved: a backend test run after them in one process must read `kernel.clock`, never `datetime.now`.
  - Each contract test starts from the real clock, and payments' pruning keeps only the newest notice: a notice sent at a moved clock outlives the pruning test's own. Send none after `browser.advance` in a test that runs before it.
- **Still true:** no full local suite before a push; CI's full suite (about 20 minutes) gates landing, and Auto-fix doesn't wake on success.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe; its fake's keys are made-up strings split in two so no scanner reads them as real.
