# Next session, main lane (M4x): shop 0.1.0

Written 2026-12-03 at M4w's close, from the verified state. Start it in the main checkout, `C:\DEV\AI-DevKit`, on `main`.

## 1. The project

MechFrame: website modules an agent copies into a site's repo (`CLAUDE.md`, `SPEC.md`). Nothing of MechFrame's is deployed; the first real site is Vibrant Mindz, built in its own session (`C:\DEV\VM Website`, never edited from here).

## 2. Rules beyond the CLAUDE.md files

- **No suite calls Stripe:** shop's tests drive `harness/stripe_fake.py` through the test support's `/api/_test/stripe/...` routes (`harness/testing.py`). Never type a key, never create a Stripe account, never put a key in chat.
- **Build to the approved contract,** `dev plans/contracts/marketplace.md` §2 B, §3 and §7, and read its "Changes after approval" first: payments' notes change what shop calls. A change is a note under that heading; a seam change asks the owner first.
- Tests first, a mutant check, `module-contract-lint`, then the targeted set before the push (the changed modules, `tests/`, `kernel/tests/contract/`, lint, types, Vitest), not the full suite. Run the changed modules' e2e specs locally with `--workers=2`, telling the side lane before and after.

## 3. The state (verified at the close)

See `docs/HANDOFF.md`. At the close, `main` held #211 (payments 0.1.0, MAIN_HEAD), and this close's docs PR was the only open PR. The side lane is mid-job on community 0.1.0 (`2026-12-03-side-lane-community-continue.md`). If a PR is open when you start, land it first by `CLAUDE.md`'s rule.

## 4. The job, in order

1. **shop 0.1.0** (decision 0087; §2 B):
   - `requires` payments `^0.1` and media `^0.2`.
   - **Products:** Publishable (hook 1), a category and tags (hook 2), pictures through media's uses, `about` (hook 11), and variants with stock held (`NOWAIT`, a real race test).
   - **Checkout:** `POST /quote` and `POST /checkout`; the order, its hold and `payments.public.start` in one transaction.
   - **It listens to** payments' three events, each once.
   - **Admin:** products, rates and orders (ship, refund before shipping, receipt, CSV).
   - **Hooks:** `ATTENTION`, `SETUP`, `USES`, `SEARCH`, `server_copy`, `privacy`, the slot `shop.order.actions`, and `SITE_OPTIONS` (hook 12).
   - **Web:** Products, the editor and Orders, to VM Website's boards (read only, in `C:\DEV\VM Website\design\site\`), and `public.ts`'s eight hooks.
   - **The recipes** `collective-with-store` and `shop`.
   - It's large, so if the session runs long, land it in two PRs (backend, then web) rather than end mid-task.
2. **downloads 0.1.0** (§2 C; hook 9's first real user).
3. Send VM Website (the newest "VM Website Dev" session) each PR's number at its push and its landing.

## 5. Ask the owner, don't decide

- Stripe test keys on staging and the webhook endpoint in Stripe (payments' `MODULE.md`, Install notes); the bucket's CORS at Cloudflare (decision 0080).
- Removing the old worktrees (`discography-0-1-0`, `discography-single-from-file-2fee24`, `remote-control-standby-7caa13`, `roster-contract-owner-a7eeaa`, `featured-f5-f6-players-44be67`) and the ledger's old assets.
- Whether other modules' dates follow TimeAgo's US order; whether media's captions "Replace" becomes "Replace captions".

## 6. Environment and traps

- **Commands:** in `CLAUDE.md` and `docs/COMMANDS.md`. Python is `.venv\Scripts\python.exe -m ...`, npm is `npm.cmd`, and Playwright is `node node_modules/@playwright/test/cli.js test <dir> --workers=2`.
- **payments in tests:**
  - payments' contract `conftest.py` has the helpers: `ready(open_=True)` connects, sets the money, pays a test order and opens.
  - Payments' settings are one shared row, so each test sets its own.
  - Steps 2 and 3 read from data across the shared database.
- **The OpenAPI spec merges schemas by name:** don't name a module schema like a kernel one.
- **`When` answers are strings:** send `.isoformat()`.
- **`npm run api:check`** fails locally on CRLF alone. After `npm run api:types`, restore every other module's `schema.ts` whose diff is line endings only.
- **mypy:** a single-file run poisons the cache. Run it project-wide, and clear `.mypy_cache` if it reports a module that does exist as missing.
- **Playwright's `getByText`** matches case-insensitive substrings: use `{ exact: true }` for short words.

## 7. IDs and evidence

- **Main lane:** decisions 0087 (shop), 0088 and 0089; migrations `shop_0001`, `downloads_0001`, `comments_0002`, `blog_0002`, `kernel_0018` and `media_0003`.
- **Side lane:** 0085 and 0079; `community_0001`, `discography_0004`, `embeds_0001` and `kernel_0020`.
- **Memory notes:** `C:\Users\vybec\.claude\projects\C--DEV-AI-DevKit\memory\` (`MEMORY.md` indexes them).

## 8. Promotion candidates

- A fake third-party API behind the SDK's own transport, plus a probe seller that only the test support mounts, so a module is tested over HTTP alone.
- `OWN_ROUTE`: settings that only a module's own route may save.
