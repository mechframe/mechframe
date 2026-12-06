# Next session, main lane (M4y): shop 0.1.1, the admin pages

Written 2026-12-04 at M4x's close, from the verified state. Start in the main checkout, `C:\DEV\AI-DevKit`, on `main`.

## 1. The project

MechFrame: website modules an agent copies into a site's repo (`CLAUDE.md`, `SPEC.md`). Nothing of it is deployed. The first real site, Vibrant Mindz, is built in its own session (`C:\DEV\VM Website`); never edit it from here.

## 2. Rules beyond the CLAUDE.md files

- **No suite calls Stripe:** tests drive `harness/stripe_fake.py`. Never type a key, create a Stripe account or put a key in chat.
- **Build to the approved contract,** `dev plans/contracts/marketplace.md` §2 B and §7; read its "Changes after approval" first. A seam change asks the owner.
- **Before a push:** tests first, a mutant check, `module-contract-lint`, the targeted set.
- **E2E** locally with `--workers=2`; tell the side lane before and after each run.

## 3. The state (verified at the close)

- **`main`:** 74d8f9c (#219, shop 0.1.0 with the kernel's `events.listeners`) on 987d410 (#218, community 0.1.2), then this close's docs PR (#220). The checkout is on `main`, clean.
- **Open PRs:** none. #219's last run was green (Python, e2e). Every review thread is answered and resolved.
- **Progress:** 85% (53 of 62). Step 5 is "next": shop 0.1.1 and downloads are left. Step 4 waits for VM Website's measures of community 0.1.2.
- **Deployed:** nothing of MechFrame's. VM Website was told (Dev 41) to wait for shop 0.1.1 before taking shop.
- **Half-done:** nothing. downloads 0.1.0 is the side lane's, not started.

## 4. The job, in order

1. **shop 0.1.1: Marketplace › Products, its editor and Orders,** to VM Website's boards (read only): `C:\DEV\VM Website\design\site\AdminProducts.dc.html` and `AdminOrders.dc.html`, with `design/specs/admin-look.md`. The editor has no board (§8, 9): draw it on the kit, as portfolio's.
   - **Products:** the list (`q`, category, cursor). The editor: title, slug, line, words; pictures from media's picker; category and tags; About and Delivers through `/api/shop/admin/refs` and `/refs/pick`; variants (price, stock, pre-order, ships, delivers); the version on save with the 409 `shop.changed` dialog; publish, unpublish, and delete held by `shop.in_use`.
   - **Orders:** the four views with `counts`, an order's panel, ship with tracking, refund before shipping (`shop.refund_underway` shown), resend the receipt, the CSV, and the rates where the board puts them.
   - **`module.json`:** add back the admin routes and `nav.admin` (Products, Orders under Marketplace, by `shop.product.manage` and `shop.order.manage`), and the web slot `shop.order.actions` on an order's panel (downloads fills it).
   - **Tests:** Vitest per page; e2e: a product made, published, bought on the fake's page, shipped, and a second refunded, in both themes with axe; board checks after comments' `boards.spec.ts` at 1440 and 390, measured by the font. CHANGELOG, then bump to 0.1.1.
2. **Tell VM Website:** each PR's number at its push and its sha at landing, to the newest "VM Website Dev" session.
3. **Then downloads 0.1.0** only if the side lane didn't take it (`dev plans/2026-12-04-side-lane-downloads.md`).

## 5. Ask the owner, don't decide

The open questions in `docs/HANDOFF.md`: a public `is_live`; community's CM3 links and its Vibrant Mindz words; Stripe test keys and webhook on staging; the bucket's CORS; old worktrees and ledger assets; two wording questions.

## 6. Environment and traps

- **Commands:** `CLAUDE.md`, `docs/COMMANDS.md`. Playwright: `node node_modules/@playwright/test/cli.js test <dir> --workers=2`.
- **shop's contract `Browser`:** `ready()`, `product()`, `rates()`, `checkout()`, `pay()`, `refund_in_dashboard()`; each checkout test sets its own rates.
- The handoff's "Traps met": the sequence default, the JSONB `USES` column, and running the `kernel.refs.uses` readers' tests.
- `npm run api:check` fails locally on CRLF alone: restore line-ending-only `schema.ts` diffs. mypy project-wide only.

## 7. IDs and evidence

- **Main lane:** decision 0089; migrations `shop_0002`, `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`.
- **Side lane:** 0088, 0090, 0079; `downloads_0001`, `community_0002`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- Memory: `C:\Users\vybec\.claude\projects\C--DEV-AI-DevKit\memory\MEMORY.md`.

## 8. Promotion candidates

- A real race test: hold the row in one session, start the second in a task, show it waits, commit, and prove it with a mutant.
- `events.listeners`: offer another module's type only when that module acts on your event.
