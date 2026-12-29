# Main lane (M5l): licensing's staff pages, 0.1.1

Written 2026-12-29 at M5k's close. Main checkout `C:\DEV\AI-DevKit`. The side lane runs beside you (`CLAUDE.md`, "Two lanes"); its prompt is `dev plans/2026-12-29-side-lane-m39-pillow.md`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main` and deploys it to https://vybesite.com. Read its `docs/HANDOFF.md`; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Staging's Stripe takes real money.** Never place an order or a refund, and never press Open it: the owner does all three.
- Never type a key for the owner or ask for one in chat. Never sign up, seed or list variables on staging.
- **What changes how a page looks lands only after VM Website measures it.**
- **A public GitHub reply needs the owner's yes for that PR.** Auto-fix, once the owner has it on for a PR, covers its review threads.

## 3. The state (2026-12-29, about noon Eastern: check it first)

- **`main`:** 13bfc460 (#318). Kernel `0.1.0-dev.11`. v1.0 at 93% (58 of 62).
- **#319, open when this was written:** branch `feat/licensing`, licensing 0.1.0 (the backend) and this handoff. Its code passed the local suites at f8953bc0, and all 26 review threads were answered and resolved. It waited for CI, end to end, and any new review.
- **#320, open:** the side lane's (payments 0.1.10), measured right by VM Website at f7f1fa54. It waited for CI and reviews.
- **Staging** runs `main` at 11f2d271. It has neither #318, #319 nor #320.

## 4. The job, in order

1. **Land #319** if it's still open: fix what CI or a review found, then fast-forward (`CLAUDE.md`, Rules). If #320 landed first, merge `main` and make the generated files again. Everything after builds on it.
2. **Licensing 0.1.1, the staff pages:** Beats, Tiers, Agreements, Licenses and Requests, to `dev plans/contracts/licensing.md` (approved) and its board, "Admin: Marketplace products". The backend and its routes are in: read `modules/licensing/MODULE.md`, then copy how shop's admin is built (`modules/shop/web/pages/`). Tests first, and its end-to-end spec.
   - Staff should be told why nothing sells: no finished agreement, no seller name, or a seller name the PDF can't print (today only a log line).
   - `credit_line` needs its field.
3. **Then 0.1.2, the public pages,** with the search, server copy and acceptance test 12. It lands after VM Website measures it.
4. **What VM Website sends** comes before 2 and 3: a failing test first.

## 5. Ask the owner, don't decide

- The three things a lawyer has to confirm, and the questions in `docs/HANDOFF.md`.
- Any change to the three licenses, their prices or what they allow.

## 6. Environment and traps

- Python by path, `.venv/Scripts/python.exe -m …`; `TEST_DATABASE_URL` is set. The targeted suites take 12 to 18 minutes each in four parallel parts: run them in the background, output to files.
- **A new table or foreign key: run `kernel/tests/auth/test_tables.py` too.** It isn't in the targeted set, and it's what failed #319's first CI.
- A failed job's log: `gh run view <run> --log-failed`. `gh api …/logs` refuses the colour codes.
- `modules/discography/web/schema.ts` shows as changed after `npm run api:types`: line endings only, don't commit it.
- Browser tests: `npm.cmd run build`, then `node node_modules/@playwright/test/cli.js test <spec> --project=chromium --workers=2`; one run at a time across both lanes.

## 7. IDs

- **Yours:** decisions 0119 and 0120; migrations `licensing_0002` on, `kernel_0025`, `shop_0003`, `discography_0005`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`. PR numbers from GitHub just before each push.

## 8. Promotion candidates (the owner approves)

- A module that adds tables runs the kernel's schema-wide tests before its first push (`verify-real-pass`).
- What a buyer accepted is frozen whole, its title included: copy from the sale, never the live row (`stripe-shop-fulfillment`).
- A file stored before its row is saved gets a fixed key, so a retry or an erasure finds it (`stripe-shop-fulfillment`).
