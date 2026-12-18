---
feature: a buyer who backs out gets their stock back, payments 0.1.6 and shop 0.1.7 (VM Website's SP13)
status: approved
approved: 2026-12-18, the owner's two answers, each as recommended ("Back, and next checkout"; "Say it's held")
plan: VM Website's `dev plans/2026-12-17-ask-shop-public-reads.md` (SP13); the owner picked SP13 on 2026-12-18
pr: "#274"
---

# Contract: a buyer who backs out gets their stock back (SP13)

## 1. Goal

When a buyer starts a checkout, it holds the stock until Stripe's page lapses, 31 minutes later (`payments.LIFETIME`). If the buyer leaves Stripe's page, by its Back link or by closing it, their own hold makes their one-of-one read as sold out to them for that half hour (seen on VM Website, 2026-12-17). After this change:

- **Stripe's Back link** ends that checkout: Stripe closes the page, and the stock is back at once.
- **A next checkout from the same browser** ends the one before it first. The quote counts the buyer's own hold as theirs, so the cart doesn't refuse them while they're on it.
- **Someone else's hold** is told apart from a sale. The quote says how much other open checkouts hold, so a site can say "Someone is checking out the last one. If they don't buy it, it's back within half an hour."

Stock only goes back once Stripe has ended the page, so nothing sells twice.

## 2. Interfaces

**payments, `payments.public`:** `await end(db, checkout_id) -> bool`. It ends an open checkout early: it locks the row, asks Stripe to expire the session (`POST /v1/checkout/sessions/{id}/expire`), marks the row `expired` and emits `payments.checkout.expired` once, as Stripe's own notice would. It answers False, and changes nothing, when the row isn't open or Stripe won't end it (one exception, below): Stripe ends only an open session, so a paid one stays paid. Stripe being unreachable also answers False, and is logged. The exception: a refusal for a session Stripe has ended already (its deadline passed, or an earlier end whose transaction rolled back) is read back, and the row follows Stripe: True. Stripe's own `checkout.session.expired` notice for that session arrives later and finds the row not open, so it changes nothing.

**shop, HTTP (`/api/shop`):**

| Route | What changes |
| --- | --- |
| `POST /checkout` | Answers `{url, key}`. The `key` is the order's own key, the one in the thank-you address. It may send `replaces: <key>`, the key the browser kept from its last checkout: if that order is still pending, its checkout is ended (`payments.end`) and its stock given back first, in a transaction of its own, committed before the new checkout starts. A new checkout refused then leaves the old one ended, and the two never hold locks on each other's variants at once (cubic and Codex on #274). If Stripe won't end it, its hold stays and the checkout goes on as today, 409 `shop.sold_out` if short. Stripe's cancel address is now `<path>/cart?back=<key>`. |
| `POST /quote` | It may send `replaces`, and the buyer's own pending order's hold then counts as available. The quote ends nothing. Each line gains `held: int`: how many of it other open checkouts hold now (0 when stock is unlimited). |
| `POST /checkout/end` `{key}` | New, public, `rate_limit("20/10m")`, answers 204 for any well-formed key (422 for a malformed one). It ends the pending order's checkout and, once Stripe has ended the page, gives its stock back. Any other key or state, or a Stripe that won't end it: 204 and nothing, so the route tells a stranger nothing. |

An order ended this way is `expired`, as one that lapsed is, with the same audit row (`shop.order.expired`).

**shop, web (`public.ts`):** a site's own cart and thank-you pages get it all by using shop's hooks:

- `useCheckout()` keeps the answer's key in the browser (`localStorage` `mf-shop-checkout`, beside the cart) before it goes to Stripe. `useQuote()` and `useCheckout()` send it as `replaces` on their own.
- `useBackFromCheckout()` (new) belongs on the cart page. When the address has `?back=`, it posts `/checkout/end`, takes `back` out of the address (history replace) and asks for the quote again. It keeps the kept key: the route's 204 doesn't say whether Stripe ended the page, so a checkout still open (Stripe or the site unreachable) is counted as the buyer's own and ended by their next checkout, and an ended one's key counts for nothing. The next checkout or the thank-you page replaces or forgets it. A full storage keeps the key in memory, as the cart does.
- `useOrderView(key)` forgets the kept key once that order isn't pending.
- `QuoteLine.held` is in the `Quote` type. The held words are the site's to draw, these being the owner's.

## 3. Data

No migration. The key is the one `shop_order.view_hash` keeps already (`uq_shop_order_view_hash` finds it).

## 4. Files

payments: `stripe_api.py` (`expire_session`), `service.py` and `public.py` (`end`), its tests. `harness/stripe_fake.py`: the expire route. shop: `service.py`, `schemas.py`, `router.py`, `web/cart.ts`, `web/reads.ts`, `web/api.ts`, `web/public.ts`, its tests. Both modules' `module.json`, `CHANGELOG.md` and `MODULE.md`; shop requires payments `^0.1.6`. Generated: both `openapi.json`, both `schema.ts`, `catalog.json`, `docs/HOST-VARIABLES.md`.

## 5. Non-goals

- A shorter hold: Stripe's shortest session is 30 minutes.
- Ending a checkout from another browser or device. The cart lives in one browser (marketplace §6).
- Ending a checkout when a cart page merely opens. The buyer may still have Stripe open in another tab; only `?back=` or a new checkout ends one.
- New words in shop: it has no cart page of its own.

## 6. Acceptance

- payments: `end` on an open checkout expires Stripe's session, marks the row `expired` and emits once; a second `end`, or Stripe's notice after it, changes nothing. A paid or expired row answers False with no call to Stripe. A Stripe refusal answers False and leaves the row open, except for a session Stripe has expired already: the row follows it, True.
- shop: one of one is in the cart, the buyer checks out and comes `back`: the stock is free at once and the order is `expired`. If instead they close Stripe's page, the quote with `replaces` counts it as available, and the next checkout ends the first and holds again. That needs no wait: it's a test, not a 31-minute clock. Neither the old Stripe page nor the order can be paid after (the fake refuses it).
- shop: a key whose order was paid meanwhile ends nothing, and the new checkout is 409. An unknown key is 204 and nothing. `held` counts other checkouts' holds and not the buyer's own.
- Each fix has a test seen failing first, plus a mutant: giving the stock back before Stripe ends the session.
- Vitest: the key is kept on checkout and sent as `replaces`; `?back=` posts `end` and leaves the address.
- VM Website's `app/web/e2e/marketplace.spec.ts` SP13 test passes once it takes this version (its `fixme` lifted there).

## 7. Open questions

None. The owner answered both on 2026-12-18.

## 8. Changes after review (#274)

- **The last checkout ends in a transaction of its own** (cubic's P1 and Codex): §2 had it ended in the new checkout's transaction. A new checkout refused after Stripe had closed the old page then rolled the old one's end back, its stock held until Stripe's notice. While holding the old variants' locks, it also waited for the new ones' locks, against the order `_hold` keeps. The route now commits the end first. A test refuses the new checkout and finds the old one ended.
- **payments' `end` follows a Stripe that has ended the session already**: a refusal is read back, and an `expired` session ends the row too. The fake refuses a session past its deadline, as Stripe does.
- **The browser keeps the key after Back**, whatever the answer, since 204 doesn't say whether Stripe ended the page. When it finds none kept (the page that kept it in memory is gone), it keeps the one in `back`. That's best effort across tabs: `localStorage` has no lock, so another tab's checkout written between the read and the write can be replaced, and its hold then lapses on its own within half an hour, as any hold does (cubic on #274). A refused key falls back to the page's memory on its own, apart from the cart's storage, so neither hides the other, and such a page removes from storage only the key it had, never another tab's since. Back's address clean-up reads the address as it is when the end comes back, and leaves it be once the buyer has moved on.
- **The quote reads the buyer's own hold and everyone's in one statement**, so the two are of one moment (CodeRabbit on #274).
