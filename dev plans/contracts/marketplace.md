---
feature: Step 5, the Marketplace: payments, shop and downloads (Vibrant Mindz's launch; MechFrame's v1.0 gate)
status: approved
approved: 2026-12-02, as recommended ("Approve as recommended": §8's nine answers); §8, 3's "where does it ship at launch?" stays the owner's to enter as rates on the admin
plan: `dev plans/2026-12-02-next-session-m4v-step-5.md` §4, 3; `docs/plans/vibrant-mindz-module-plan.md` §5; `dev plans/contracts/entitlements.md` §2
pr: — (each read from GitHub just before its push)
---

# Contract: the Marketplace

## 1. Goal

The Vibrified Marketplace opens: a fan buys a CD, vinyl, a poetry book, a one-of-one painting or a shirt, and it's shipped; or an exclusive video or rap battle, and downloads it. They pay on Stripe's own page, signed in or as a guest. Staff list products, ship and refund orders, and see who downloaded what, on VM Website's boards AdminProducts, AdminOrders, AdminDownloads and AdminPayments (`C:\DEV\VM Website\design\site\`). The site's own Shop, Product, Cart and Downloads pages (already built on stand-ins) read the modules' `public.ts`. Three modules, each usable alone where it can be: `payments` takes money for any module, `shop` sells, `downloads` delivers files, also to whoever another module grants them (hook 9).

VM Website's recorded calls (`design\specs\backend-plan.md`), taken as given: cards, Apple Pay and Google Pay on hosted Stripe Checkout, PayPal later; USD with no sales tax at launch, Stripe Tax a switch for later; a painting has stock 1 and links to `portfolio`; the permissions `shop.product.manage`, `shop.order.manage` and `payments.settings.manage` (owner only).

## 2. Interfaces

**A. payments 0.1.0** (decision 0086). Settings (sealed `SecretStr`): `stripe_secret_key`, `stripe_webhook_secret`; plain: `currency` (`usd`, fixed once a checkout exists), `collect_tax` (false: Stripe Tax), `open` (false: §8, 4), `seller_name`, `seller_address`, `policies_url` (on receipts and Stripe's page). Permission `payments.settings.manage` (owner only).

- **`payments.public`**, for modules that list it in `requires`:
  - `await start(db, *, purpose: str, lines: Sequence[Line], user_id, email: str | None, success_path, cancel_path, shipping: Shipping | None) -> Checkout {id, url, expires_at}`: a Stripe Checkout Session, mode `payment`, card only (Apple Pay and Google Pay come with it on Stripe's page, so a completed session is paid), each line's `price_data` from the caller's own rows (§8, 2), expiring in 30 minutes. `purpose` is `<module>.<thing>:<id>`. `Line {name, amount (minor units, > 0), quantity, image: str | None}`; `Shipping {countries: tuple[str, ...], rates: tuple[Rate, ...]}`, at most 5 rates, `Rate {label, amount, min_days, max_days}`. 503 `payments.not_connected`; 503 `payments.closed` unless `open` or the person holds `payments.settings.manage` (a test order).
  - `await checkout(db, id) -> Paid {id, purpose, status, live, currency, subtotal, shipping, tax, total, paid_at}`; `await details(db, id) -> Buyer {email, name, address, rate_label, card_last4}`, read from Stripe when asked, so payments keeps no one's address.
  - `await refund(db, id, *, by) -> Refund {id, status, amount}`: the whole payment.
  - `await connected(db) -> bool`, `await is_open(db) -> bool`, `await currency(db) -> str`, `await seller(db) -> Seller`.
- **Events:** `payments.checkout.completed` `{checkout_id, purpose}`, `payments.checkout.expired` `{checkout_id, purpose}`, `payments.refund.issued` `{refund_id, checkout_id, purpose, amount, full}` (a refund made in Stripe's dashboard too).
- **HTTP** (`/api/payments`): `POST /webhooks/stripe` (exempt from the cross-site check, as SPEC 15 has it): the signature checked with the sealed secret and Stripe's 300 s window (400 otherwise), the event's id kept once (a repeat is 200 and nothing), `checkout.session.completed`, `.expired` and `charge.refunded` handled in one transaction. `GET /admin/payments` → the board's page: the five steps (§8, 4), the provider, mode (test or live, from the key), the last verified event, the money settings. `PUT /admin/payments/stripe` `{secret_key, webhook_secret}`, `require_recent_auth()`, the key checked with Stripe before it's sealed (422 `payments.key_refused`); `DELETE` the same; `POST /admin/payments/check`: Stripe lists an enabled endpoint at this site's address with the three events.
- **Dashboard** (hook 8): `SETUP` `payments.connect` ("Connect Stripe"); `ATTENTION` when checkouts lapse with no event from Stripe (its notices may be failing).

**B. shop 0.1.0** (decision 0087; requires `payments ^0.1`, `media ^0.2`). Permissions `shop.product.manage` (admin, editor), `shop.order.manage` (admin). `SITE_OPTIONS = shop.public.Options(path="/shop")` (hook 12; VM Website's `"/marketplace"`): the pages' base for links, server copy and Stripe's return addresses.

- **Products:** `Publishable` (hook 1); a category (`shop.category`, one) and tags (`shop.tag`: "CD", "Parental Advisory") through taxonomy (hook 2); pictures through `media.public` uses; `about` (hook 11: the release behind "Listen first", the painting in `portfolio`); one or more variants, each `{label, price, stock (null: unlimited), preorder, ships, delivers: [{type, id}]}`. A variant that doesn't ship sells one at a time. **Delivers** picks, through hook 11's `pick`, a thing of a type given by a module that's on and lists `shop.order.paid` in `events.listens`: so `downloads.file` now, licensing's and print-on-demand's later, and shop imports none of them.
- **Public HTTP** (`/api/shop`): `GET /status` `{open, currency}`; `GET /products?category=&about=&cursor=` (published, 40 a page, `max-age=60`); `GET /products/{slug}`; `POST /quote` `{lines: [{variant_id, quantity 1-10}]}` (25 lines at most) → the lines at today's prices, stock and totals, gone ones flagged; `POST /checkout` `{lines, country?}` (`rate_limit("10/10m")`) → 201 `{url}`: the order made `pending` with its stock held, then `payments.start`, in one transaction (409 `shop.sold_out` naming the variants, 503 `shop.closed`). Whatever `start` refuses with (503 `payments.not_connected` or `payments.closed`, or an error from Stripe) rolls that transaction back: no order is kept and nothing stays held. A session Stripe made before a failed commit expires unanswered, its `.expired` finding no order; `GET /orders/mine` (signed in: the account's Orders and Downloads' "Things on their way", with "Track it"); `GET /orders/view/{key}` (the thank-you page's order, the key in Stripe's return address).
- **Listens:** `payments.checkout.completed` → the order `paid` with Stripe's amounts and `details`, the receipt (`shop.receipt`), staff told (`shop.order_paid`), `shop.order.paid` emitted `{order_id, number, user_id, email, name, lines: [{line_id, title, quantity, delivers}]}`; `.expired` → stock given back; `payments.refund.issued` (full) → `refunded`, unshipped stock back, `shop.order.refunded` `{order_id, line_ids}`.
- **Admin HTTP:** products `GET /admin/products?q=&category=&cursor=`, `POST`, `GET`/`PATCH`/`DELETE /admin/products/{id}` (`version`, 409 `shop.changed`; delete held while an order names it: unpublish instead; since 0.1.13 a deleted product waits in the trash for 30 days, hook 15, `revisions.md`), publish and unpublish; `GET`/`PUT /admin/rates`; orders `GET /admin/orders?q=&view=to_ship|shipped|digital|refunded&cursor=`, `GET /admin/orders/{id}`, `POST .../ship` `{tracking}` (emails `shop.shipped`), `POST .../refund` (409 `shop.already_shipped`, as the board offers Refund only before shipping), `POST .../receipt`, `GET /admin/orders.csv`.
- **Hooks:** `ATTENTION` "2 orders are waiting to ship"; `SETUP` `shop.product` and `shop.publish`; `USES` (the products delivering each thing, so downloads shows "sold as" and holds a delete); `SEARCH` and `server_copy` (each product's page with Product JSON-LD, `/shop` itself); `privacy.py` (an erased person's orders keep their amounts, lose name, email and address); the web slot `shop.order.actions`, filled by a module that delivers (downloads' "Resend download links").
- **Web:** Marketplace › Products, its editor and Orders, to the boards; `public.ts`: `useShopStatus`, `useProducts`, `useProduct`, `useCart` (the cart in the browser, as the site's stand-in keeps it), `useQuote`, `useCheckout`, `useMyOrders`, `useOrderView`.

**C. downloads 0.1.0** (hook 9's first user). Permissions `downloads.file.manage` (admin, editor), `downloads.access.manage` (admin). Settings: `per_purchase` (5), `link_minutes` (5, at most 360), `email_guests` (true), `in_account` (true): the board's Rules.

- **Files** in the private bucket at `downloads/<id>/<uuid>`, up to 2 GiB, straight from the browser through `kernel.uploads` (`public=False`): `POST /admin/files/uploads` → ticket, `POST /admin/files` `{upload_id, title}`, `GET /admin/files`, `PATCH` / `DELETE /admin/files/{id}` (409 `downloads.in_use` naming shop's `USES`). `REFS` gives `downloads.file`.
- **Grants:** `GRANTS = (Purchases(),)` for `downloads.file`: a grant row not revoked whose `user_id` is the person's, or whose address is their confirmed one (a guest's purchase, joined on `auth.user.verified`).
- **Listens:** `shop.order.paid` → a grant per delivered file (unique by file and order: a repeat delivery makes none), `per_purchase` uses, and `downloads.ready` mailed with a key per file (guests while `email_guests`; members too); `shop.order.refunded` → those lines' grants revoked (§8, 6); `auth.user.deleted` → theirs deleted.
- **HTTP:** `GET /mine` (signed in, `in_account`) → each grant's file, size, bought, order and uses left; `POST /files/{id}/link` under `require_access("downloads.file", param="id", permission="downloads.file.manage")` → `{url, expires_at}`, a signed link of `link_minutes`: a grant of its own spends a use in its own transaction, checked again under a row lock (409 `downloads.used_up`); any other grant (an owner, staff, `memberships` later) spends none. `GET /keys/{key}` and `POST /keys/{key}/link` (public, `rate_limit("20/10m")`): the same for the emailed key's one grant (§8, 7). Admin: `GET /admin/grants?file=&q=&cursor=`, `POST /admin/grants/{id}/more` `{uses}`, `.../revoke`, `.../resend`, `POST /admin/orders/{order}/resend`.
- **Hooks:** `ATTENTION` "Someone used all their downloads"; `privacy.py`; the slot `shop.order.actions`.
- **Web:** Marketplace › Downloads to its board; `public.ts`: `useMyDownloads`, `useDownloadLink`, `useKey`.

## 3. Data

Money in integer minor units with the order's `currency`; every personal field under `privacy.py`. No row-level security: each route checks its permission.

| Table (migration) | Columns |
|---|---|
| `payments_checkout` (`payments_0001`) | `id` PK; `provider_id` unique; `purpose` (indexed), `live`, `status` (`open`, `paid`, `expired`); `currency`; `subtotal`, `shipping`, `tax`, `total` (null until paid); `payment_ref`; `user_id` FK `auth_user` SET NULL; `created_at`, `expires_at`, `paid_at` |
| `payments_refund` | `id`; `checkout_id` FK; `provider_id` unique; `amount`; `status` (`pending`, `succeeded`, `failed`); `by` FK SET NULL; `created_at`, `settled_at` |
| `payments_event` | `provider_id` PK; `type`, `live`, `received_at`; kept 30 days (the job `payments.prune_events`) |
| `shop_product` (`shop_0001`) | `id`; `slug` unique; `title`, `line`, `description_md`, `description_html`; `about_type`, `about_id` (both or neither); `Publishable`'s columns; `version`; times |
| `shop_variant` | `id`; `product_id` FK CASCADE; `label`, `price` > 0, `stock` ≥ 0 or null, `held` ≥ 0, `preorder`, `ships`, `delivers` jsonb (≤ 10), `position`; `held <= stock` |
| `shop_product_image` | `product_id`, `image_id`, `position`; PK the first two |
| `shop_rate` | `id`, `label`, `amount`, `countries` char(2)[], `min_days`, `max_days`, `position` |
| `shop_order` | `id`; `number` unique from 1001; `view_hash`; `status` (`pending`, `paid`, `expired`, `refunded`), `fulfilment` (`none`, `to_ship`, `shipped`); `checkout_id` unique; `user_id` FK SET NULL; `email`, `name`, `address` jsonb, `rate_label`, `card_last4`, `live`; the four amounts, `currency`; `tracking`; `created_at`, `paid_at`, `receipt_at`, `shipped_at`, `refunded_at` |
| `shop_order_line` | `id`; `order_id` FK CASCADE; `variant_id` FK SET NULL; `product_title`, `variant_label`, `unit_price`, `quantity` 1-10, `ships`, `delivers` |
| `downloads_file` (`downloads_0001`) | `id`; `key` unique; `title`, `filename`, `content_type`, `bytes`; `version`; `created_by` FK SET NULL; times |
| `downloads_grant` | `id`; `file_id` FK RESTRICT; `source` (`shop.order:<id>`); `user_id` FK SET NULL, `email`; `uses_left`, `uses`; `key_hash` unique; `revoked_at`; `created_at`; unique (`file_id`, `source`) |

## 4. Files, in four PRs, each `module-contract-lint`ed, tests first, a mutant each

1. **payments 0.1.0** (decision 0086): `modules/payments/`; the `stripe` package with hashes in `requirements.txt` (`CLAUDE.md`'s Stack, `docs/TESTING.md`); `harness/stripe_fake.py`, a fake Stripe with its own hosted page that posts signed webhooks, so no suite calls Stripe.
2. **shop 0.1.0** (decision 0087). 3. **downloads 0.1.0**. Each with its catalog row, OpenAPI, event schemas and host variables made again, and the recipes that sell (`collective-with-store`, `shop`).
4. **The v1.0 gate** (SPEC 19): `dev plans/<date>-v1-gate-evidence.md`, once community's build (chat) is in too (§8, 9).

No kernel change. VM Website gets each PR's number at its push and landing.

## 5. Conventions this follows

`CLAUDE.md` (Rules, Two lanes); SPEC 5 to 8, 11, 14.7, 15 and 19; `contracts/entitlements.md`, `featured.md` (hook 11), `video-and-players.md` (uploads, hook 12); the skills `stripe-shop-fulfillment` (the webhook writes orders; amounts from Stripe; idempotent), `module-contract-lint`, `alembic-multi-module-migrations`, `verify-real-pass`; comments' guest tokens (`token_hash`), discography's `delete_files` job.

## 6. Non-goals

- PayPal; subscriptions (`memberships`); discounts, gift cards, tips; partial refunds; delayed payment methods (bank debits, buy now pay later).
- Weight- or carrier-priced shipping, labels, a carrier's tracking read back; taxes other than Stripe Tax's switch.
- Licensing and the beat store (step 6), print-on-demand (step 7), artists' splits beyond the Payments page's line.
- Importing products (the board's Import: WooCommerce holds only its samples); a cart kept on the server or across devices.
- A file replaced in place; streaming instead of downloading; a manual "give access".

## 7. Acceptance

- **payments:** a bad or stale signature 400 and nothing written; one event twice changes once; paid, expired and a dashboard refund each emit once; a key Stripe refuses 422 and nothing sealed; the keys' save needs a recent sign-in and `payments.settings.manage` (anonymous 401, admin 403); closed refuses all but the owner's test order.
- **shop:** prices and totals from the rows and Stripe, never the browser; a checkout whose `start` is refused keeps no order and holds no stock; two checkouts for a painting's last one, the second 409 `shop.sold_out` (a real race, `NOWAIT`), its stock back on expiry; a paid order's receipt, staff note and event once each; refund refused once shipped; Delivers offers only listening modules' types; each route's access; Vitest for the cart and the editor.
- **downloads:** a grant per delivered file, once; a member's link spends one use, a guest's key one, the last 409; a guest's grant opens for an account only once its address is confirmed; a refund revokes; an owner's or editor's preview spends none; the file never public (a signed GET, `attachment`).
- **E2E:** a guest buys a CD and a video on the fake Stripe page; the order is to ship; the video downloads by its emailed key and in the account; staff mark the CD shipped. A second order, the video alone, is refunded, and its key stops working. axe clean.
- **Live:** test keys on staging, a test order end to end; VM Website measures the four admin boards at 1440 and 390; then live keys and the owner's first real order.

## 8. Open questions

1. **Connecting Stripe?** *Recommended:* you paste a restricted key and the webhook's signing secret on Payments ("Connect Stripe" opens that dialog, with the key's permissions listed). *The other way:* Stripe Connect's sign-in, which needs a VybeCode platform account at Stripe first.
2. **Prices?** *Recommended:* sent with each checkout from the site's own rows, so nothing is copied into Stripe and staff never see a Stripe id. *The other way:* each variant synced to a Stripe Product and Price on save, as the `stripe-shop-fulfillment` skill does.
3. **Shipping by region?** Stripe's page shows one fixed list of rates whatever the address. *Recommended:* each rate covers a set of countries; with more than one region the cart asks "Ships to" first (a picker VM Website draws), and Stripe takes an address only there. *The other way:* every rate shown on Stripe's page for every country shipped to, the buyer picking. And where does it ship at launch?
4. **Opening the Marketplace?** *Recommended:* payments' own switch (the board's step 5, "Open it"), since the shop module must already be on for products and the test order; until it's on, the site says it's opening soon and only you can check out. *The other way:* the Features switch the board names, with the test order run some other way.
5. **Stock during checkout?** *Recommended:* held for Stripe's 30 minutes, so a painting can't sell twice. *The other way:* taken at payment, and a second buyer refunded.
6. **Refunds?** *Recommended:* the whole order, before it ships, as the board offers; unshipped stock goes back and the order's downloads stop. *The other way:* downloads kept after a refund.
7. **Guests' downloads?** *Recommended:* the emailed link opens a small page (`<path>/downloads/<key>`, for VM Website to draw) with Download, counting uses as the account does, for as long as the purchase stands. *The other way:* no key page: a guest signs up with that address to download.
8. **Defaults?** *Recommended:* 5 downloads a purchase, links of 5 minutes (SPEC's default), files up to 2 GB.
9. **Order?** *Recommended:* these three PRs now, and community's build when VM Website's boards are in; the v1.0 gate after both. The product editor, the thank-you, closed and sold-out states, a variant picker and an empty Downloads aren't on a board: MechFrame draws its admin ones on the kit, the site's are VM Website's.

## Changes after approval

- **A refused checkout start** (CodeRabbit on #207): §2 B made the order `pending` and held its stock before `payments.start` but named no release if `start` refused, so a one-of-one could stay held. The order, its hold and `start` are now one transaction, rolled back on any refusal; §7 checks it.
- **The refund in the e2e** (CodeRabbit on #207): §7's e2e refunded the video from the order whose CD had shipped, which §2 B refuses (a refund is the whole order, before shipping). The refund is now a second order's, the video alone.
- **payments 0.1.0, as built** (decision 0086):
  - **A kernel addition, the owner's choice (2026-12-03):** the kernel's Settings form let any `kernel.settings.manage` holder save a module's settings, so an admin could have swapped the Stripe key. A module's `schemas.py` may now give `OWN_ROUTE`, the fields only its own routes save (SPEC 7); every one of payments' is in it. This contract had said no kernel change.
  - **The money settings' own route,** `PUT /admin/payments/settings` `{version, changes}`, since the Settings form no longer saves them: the currency (409 `payments.currency_fixed` once a checkout exists), Stripe Tax, the seller's details and the Open switch.
  - **Opening needs steps 1 to 4** (409 `payments.not_ready`), each read from data: connected; a paid checkout (a test order; with a live key, a real one); a notice in the key's mode; the seller's name and address. Since payments 0.1.9 the paid checkout counts in the key's mode too (the owner, 2026-12-27): a shop that moves from a test key to a live one while it's closed makes a real order before it opens. One already open stays open when its keys change.
  - **The test order while closed** passes `kernel.entitlements` on the lock `payments.test_order` with `payments.settings.manage`, rather than a check of payments' own.
  - **31 minutes,** not 30: Stripe takes 30 at the least, by its own clock.
  - **The notices' prune** keeps each mode's newest notice, so the page's "last notice" stays.
  - **Five notices, not three** (Codex on #211): a pending refund ends by `refund.updated` or `refund.failed`, and a card refund can fail after it succeeded, so the endpoint sends both too; a failed refund is kept failed and the Dashboard's `payments.refund_failed` says the buyer needs refunding another way. Stripe doesn't promise its notices' order: a refund's that comes before the payment's completes the checkout first, from its session read from Stripe.
  - **What's left, and the currency lock** (CodeRabbit on #211): after a part refunded in Stripe's dashboard, `refund` refunds what's left rather than answering the part as the whole; and a checkout being started holds payments' currency lock shared to its seller's commit, a currency change holding it alone, so §2 A's fixed currency holds under a race. Neither changes a seam.
  - **Shipping rates** aren't on Payments' money settings, as the board draws them: they're shop's (`GET`/`PUT /admin/rates`), handed to `start`. The board's "Splits between artists" card is the site's choice, not drawn.
- **shop 0.1.0, as built** (decision 0087):
  - **A kernel addition, the owner's choice (2026-12-04):** `events.listeners(name)`, the modules that hear an event, so Delivers offers only the types of modules listening to `shop.order.paid` (422 `shop.cant_deliver` otherwise). This contract had said no kernel change.
  - **A lock wait, not `NOWAIT`** (§7): the hold is one guarded update a variant, in id order, under an 8-second lock timeout. A second checkout waits for the first's commit and is 409 `shop.sold_out` only if there isn't enough left, so a CD's second buyer isn't refused while a painting's is; past the wait, 503 `shop.busy`. The race test holds the row in one session while another waits.
  - **`shop.closed` isn't answered:** a closed Marketplace is payments' 503 `payments.closed`, passed through from `start`; `GET /status` says `open`, and gains `path`.
  - **Addresses:** a product's page is `<path>/product/<slug>`; Stripe returns the buyer to `<path>/thanks?order=<key>`, or `<path>/cart` on cancel. The vocabularies are `shop_category` and `shop_tag` (a vocabulary's key takes no dot).
  - **Shipping:** `shop_rate` as §3, at most 10 rates and 5 a country; with no rates, a cart that ships is 409 `shop.no_shipping`; with more than one region, 422 `shop.country_needed` until the buyer says where.
  - **The export** is `GET /admin/orders/export` answering `{filename, csv}` (every route answers JSON, `tests/test_openapi.py`), not `GET /admin/orders.csv`.
  - **Rate limits** on `POST /quote` (60 a minute) and `GET /orders/view/{key}` (30 a minute) too; `GET /admin/refs?for=about|delivers` and `GET /admin/refs/pick` for the editor's two pickers.
  - **Variants:** dropping one an order names is 409 `shop.variant_sold`; stock set below what checkouts hold is 422 `shop.stock_held`.
  - **Codex on #219:** a sale or a refund's restock changes the product's version, so an editor's save read before it is 409 `shop.changed`; an order line keeps whether checkout held it (`held`), so its hold goes back even if the stock was made unlimited meanwhile; and a refund asked marks the order (`refund_asked_at`), which shipping refuses (409 `shop.refund_underway`) until payments' event turns it refunded.
  - **Server copy** moves `/shop` to the site's path when hook 12 moves it, and `shop.public.page(db, slug)` answers a product's page for the site's own server copy.
  - **CodeRabbit on #219:**
    - An order line's key to its variant is RESTRICT, not SET NULL. A delete racing a checkout that names the variant waits for it, then is 409 `shop.in_use` or `shop.variant_sold`; a checkout whose variant was deleted meanwhile is 409 `shop.sold_out`.
    - A rates save holds an advisory lock to its commit.
    - An erased buyer's order keeps no identity when its payment is heard after (`forgotten_at`).
    - The export holds pending orders too.
    - A refund's restock stops at the stock limit, and stock changes take the variants in id order, their products first.
    - Its second look: an order line keeps what its payment took (`taken`), and its refund gives back only that. A limit set on a variant with none makes the checkouts under way hold what they buy, or is 422 `shop.stock_held`. A checkout that meets a limit set meanwhile holds then, or is 409 `shop.sold_out`. A checkout's lines are written inside its savepoint.
    - `null` clears only `about` and `category`; it's refused for the other fields.
    - The CSV ends each record with CRLF, and the cart keeps whole quantities.
  - **Two PRs:** 0.1.0 is the backend and `public.ts`'s eight hooks (the cart's Vitest with it); Marketplace › Products, its editor and Orders to the boards, and the slot `shop.order.actions`, are 0.1.1.
- **shop 0.1.1, as built** (decision 0089):
  - **The slot** `shop.order.actions` is typed in the kernel, its part given `{orderId, number, status, delivers}`, and drawn by the kernel's `OrderActionParts` on a paid order with nothing to ship, each part in its own error boundary, as `ShareParts` draws `content.share`.
  - **Answers gain what the boards draw,** shop's own and additive: a product row's `stock`, `ships`, `preorder` and `handled_by`; an order row's `summary`, `ships`, `member` and `refund_asked`; the list's `oldest_to_ship`; an order's `picture`. No other module reads them.
  - **`POST /admin/preview`** `{description}` answers `{html}`, the editor's preview of a product's words, made on the server as its page draws them.
  - **The shipping rates** have no board: they're folded under Orders as "Shipping rates". `GET /admin/rates` answers `{items, version}` and `PUT /admin/rates` takes `{version, rates}`: a save from an older read is 409 `shop.rates_changed` with the rates now (CodeRabbit on #222).
  - **Not built:** the board's Import (§2 B has none) and scheduling in the editor (publish and unpublish only).
- **downloads 0.1.0, as built** (decision 0088):
  - **A refund heard first:** a refund is kept (`downloads_refund`), so a delivery heard after makes none; a delivery and a refund of one order take an advisory lock on it.
  - **The key page's path is downloads' own** (hook 12, `Options(path="/downloads")`), not `<shop's path>/downloads`, so downloads installs without shop. Vibrant Mindz gives `/marketplace/downloads`.
  - **`auth.user.deleted` isn't heard:** the kernel emits it only for an unverified account pruned after 7 days, whose paid purchase stays with its address and its keys. An erasure (hook 7) deletes a person's grants.
  - **A resend makes a new key** (only a key's hash is kept); the old one stops. A revoked grant's key is 410 `downloads.revoked`.
  - **A delete is held by grants too**, not only shop's uses: 409 `downloads.in_use` with `uses` and `grants`.
  - **`in_account` off:** `GET /mine` answers `{in_account: false, items: []}`; a purchase's link is 403 `downloads.not_in_account`; the keys still work. A staff or owner link answers `uses_left: null`.
  - **The Rules' own route,** `GET`/`PUT /admin/rules` `{version, changes}` under `downloads.access.manage`, so Downloads' Rules card saves without `kernel.settings.manage`.
  - **`downloads_grant`** gains `order_number`, `name` and `used_at` for the board's Purchases.
  - **The slot `shop.order.actions`** waits for shop 0.1.1, which names it: 0.1.0 has `POST /admin/orders/{order_id}/resend` and the part; a patch fills the slot.
  - **Codex and CodeRabbit on #221:** the files list pages (`GET /admin/files?cursor=`) and Downloads loads older purchases; a guest's purchase becomes the account's whose confirmed address paid it, at delivery or on `auth.user.verified` (which downloads hears); an erasure is kept 30 days (`downloads_forgotten`, no name or address) so a purchase heard after it makes nothing; a delivered file that's gone is in the admin's Activity; with `in_account` off the email is `downloads.ready_keys`, naming no account's Downloads; a revoked key says "refunded or revoked". Two kept, with reasons on their threads: the delete racing a variant's save (hook 11's, as media's), and the page's one permission.
- **shop 0.1.6, a site's own Marketplace pages** (VM Website's SP10 to SP12, approved 2026-12-17): `shop.public.products(db)` and `categories(db)`, `GET /categories` and `useCategories()`, and the card's `price_varies` and `updated_at`. Its own contract: `shop-public-reads.md`.
- **payments 0.1.6 and shop 0.1.7, a buyer who backs out** (VM Website's SP13, approved 2026-12-18): `payments.public.end(db, checkout_id)` ends an open checkout through Stripe's expire. Stripe's Back link (`<path>/cart?back=<key>`) and a next checkout from the same browser (`replaces`) end the one before and give its stock back at once. The quote counts the buyer's own hold as theirs and says what others hold (`held`), and `POST /checkout` answers the order's `key`. Its own contract: `shop-stock-hold.md`.
- **shop 0.1.9, a guest's own link to their order** (VM Website's SP14, approved 2026-12-24): "See your order" in a guest's mails opens that order by a key of that mail's (`shop_order_key`, migration `shop_0002`), where it opened the Marketplace's front page. Its own contract: `shop-guest-link.md`.
- **payments 0.1.7, Connect Stripe** (VM Website's PY14 and PY15, the owner's word on 2026-12-25): the dialog says to choose Snapshot, not Thin; the key's permissions list Charges and refunds: Write, one line; and `PUT /admin/payments/stripe` refuses a key that can't make refunds (422 `payments.key_refused`).
