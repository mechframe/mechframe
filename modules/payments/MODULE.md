# payments

Takes money for any module: a seller hands payments its lines, payments makes a Stripe Checkout Session from them, the buyer pays on Stripe's own page, and Stripe's signed notice tells the site it's paid. The contract is `dev plans/contracts/marketplace.md` (§2 A); decision 0086 records the module, its key and the kernel's `OWN_ROUTE`.

## What it does

**Starting a checkout.** A module that lists `payments` in `requires` calls `payments.public.start` with a purpose of its own (`shop.order:<id>`), its lines (each priced from its own row, in whole minor units), the buyer's email if it knows it, its success and cancel paths, and its shipping rates if it ships. payments makes the session (card only: Apple Pay and Google Pay come with it on Stripe's page; 31 minutes to pay, Stripe's 30 and one for the clocks), keeps its row in the caller's transaction, and answers `{id, url, expires_at}`: send the buyer to `url`. A start whose transaction is rolled back keeps nothing, and its session lapses with nobody sent to it. `end` ends an open checkout early, as when its buyer comes back from Stripe's page: Stripe expires the session first, then the row is `expired` and `payments.checkout.expired` emitted, as Stripe's own notice would; a checkout paid meanwhile, or a Stripe that won't answer, answers False and changes nothing; one Stripe has ended already, its notice not here yet, is read back and ended here too. Nothing is ever copied into Stripe's catalog, and staff never see a Stripe id.

**Closed until it opens.** Until the owner opens the Marketplace, `start` refuses everyone with 503 `payments.closed` but those who hold `payments.settings.manage`: the owner's order that checks it (a test order; with a live key, a real one). Without a key it refuses everyone with 503 `payments.not_connected`.

**Stripe's notices.** `POST /api/payments/webhooks/stripe` takes a notice only when it's signed with the kept signing secret within Stripe's 300 s window of the site's clock; otherwise 400 and nothing written. Each event's id is kept once, so a notice Stripe sends twice changes nothing the second time. In one transaction:

- `checkout.session.completed`: the checkout `paid`, with Stripe's subtotal, shipping, tax and total, and `payments.checkout.completed`;
- `checkout.session.expired`: the checkout `expired`, and `payments.checkout.expired`;
- `charge.refunded`: the charge's refunds read from Stripe, each first seen succeeded kept and `payments.refund.issued` emitted once, so a refund made in Stripe's dashboard reaches the seller too;
- `refund.updated` and `refund.failed`: the refund read again from Stripe. A pending one that succeeds emits `payments.refund.issued` then; one that fails is kept failed, even after it succeeded (a card refund can), and the Dashboard says so;
- `charge.dispute.created`, `charge.dispute.updated` and `charge.dispute.closed`: a buyer's bank asks about the payment, takes it back, or decides. Each says the whole dispute, so nothing is read back from Stripe, and `payments.dispute.changed` is emitted when how it stands changes.

Stripe doesn't promise its notices' order. A refund's or a dispute's notice that comes before the payment's reads the checkout's session from Stripe and completes it first, so the seller hears `payments.checkout.completed` before `payments.refund.issued`; the payment's notice, when it comes, changes nothing.

**Refunds.** `payments.public.refund` refunds the whole payment once; a second call answers the first refund, and Stripe's notice that follows emits nothing more. While a refund is pending, or once all of the payment is back, a call answers that refund; after a part refunded in Stripe's dashboard, it refunds what's left. After a refund failed, a call doesn't answer the failed one: it starts a new refund, under a new idempotency key, for what's left. A payment the buyer's bank has isn't refunded, 409 `payments.disputed`: Stripe refuses it, and they would be paid twice.

**When a buyer's bank steps in** (0.1.12, decision 0153). A dispute is `inquiry` (the bank asks, no money taken), `open` (it has the money while it decides), `lost`, `won` or `over` (it closed without a decision). While any on a payment is `open` or `lost`, `held(db, checkout_id)` is True, and a seller keeps what was bought closed. `lost(db, checkout_ids)` tells the ones the bank gave to the buyer from the ones it's still deciding, for a page's words (0.1.13). It's never revoked: a bank can decide for the owner months after "lost". The newest notice by Stripe's own time stands, whatever order they come in. `let_go` opens it on a person's word. `answer` puts text on the dispute in Stripe as a draft and can't send it, since a response goes to the bank once: a person reads it there and sends it. Payments draws no page for any of this; the module `chargebacks` does.

**The buyer.** `details` reads the buyer's email, name, address, chosen rate and card's last four from Stripe when asked: payments keeps no one's address.

**Payments, the page.** Marketplace › Payments, for the owner, drawn to VM Website's AdminPayments board: a banner while the Marketplace can't take payments, the five steps before it opens (connect Stripe, an order that checks it, the notices confirmed, the business details, open it) counted as they're done, the order and the notices only in the mode of the key in use, with a live key's words saying the order charges a real card, the provider with its mode (test or live, from the key's own words), the key's last four characters and the last notice, and the money settings (currency, Stripe Tax). "Connect Stripe" opens a dialog for a restricted key and the webhook's signing secret, listing the permissions the key needs and the address and events the webhook sends; the key is checked with Stripe before it's kept, for checkouts and for refunds, and saving or removing it needs a recent sign-in. "Check" asks Stripe for its webhook endpoints and says whether one at this site's address is on and sends the eight events, naming those it doesn't.

## Use when / avoid when

- Use when: a module sells something and the buyer should pay by card, Apple Pay or Google Pay on Stripe's own page, signed in or as a guest.
- Use when: the owner connects their own Stripe account by pasting a restricted key and the webhook's signing secret.
- Avoid when: subscriptions, PayPal, bank debits or buy now pay later: 0.1.0 takes one card payment a checkout.
- Avoid when: payouts should split between sellers automatically (Stripe Connect).
- Avoid when: nothing is sold: the module adds nothing on its own.

## What it adds

- **Routes**, under `/api/payments`:
  - public: `POST /webhooks/stripe` (exempt from the cross-site check, checked by its signature instead): `{outcome: handled | ignored | repeat}`; 400 `payments.bad_signature` or `payments.bad_event`;
  - `payments.settings.manage`: `GET /admin/payments` (the page: never a key), `PUT /admin/payments/stripe` `{secret_key, webhook_secret}` and `DELETE /admin/payments/stripe` (both need a recent sign-in, 403 `auth.step_up_required`; the save 422 `payments.key_refused` when Stripe won't take the key, or says it can't make checkouts or refunds, and 502 `payments.stripe_failed` when Stripe refuses the check for another reason), `POST /admin/payments/check`, and `PUT /admin/payments/settings` `{version, changes}` (the money settings and the Open switch: 409 `payments.currency_fixed` once a checkout exists, 409 `payments.not_ready` opening before steps 1 to 4); the key's save and the check share a budget of 20 requests every 10 minutes a person, each a call or two to Stripe;
  - refusals from `payments.public`: 503 `payments.not_connected` and `payments.closed`, 502 `payments.stripe_failed`, 404 `payments.not_found` and `payments.dispute_not_found`, 409 `payments.not_paid`, `payments.already_refunded`, `payments.disputed`, `payments.not_held`, `payments.not_answerable` and `payments.key_lacks_disputes`.
- **Tables:** `payments_checkout`, `payments_refund` and `payments_event` (migration `payments_0001`, branch `payments`), and `payments_dispute` (`payments_0002`).
- **Web:** `/admin/payments` (Payments, under the sidebar's Marketplace).
- **Dashboard:** the setup step `payments.connect` ("Connect Stripe"); the item `payments.notices` while checkouts are an hour past their end with no notice from Stripe (its notices may not be arriving); and `payments.refund_failed` while a refund that failed at Stripe in the last 30 days has had none succeed after it (the buyer hasn't had their money back).
- **Jobs:** `payments.prune_events`, daily at 03:40: notices' ids older than 30 days go, but the newest of each mode stays for the page.
- **Events:** emits `payments.checkout.completed` (v1 `{checkout_id, purpose}`), `payments.checkout.expired` (v1 `{checkout_id, purpose}`), `payments.refund.issued` (v1 `{refund_id, checkout_id, purpose, amount, full}`) and `payments.dispute.changed` (v1 `{dispute_id, checkout_id, purpose, state, held}`); listens to nothing.
- **Permissions:** `payments.settings.manage`, granted to no role: the owner holds it.
- **Export and erase:** a person's checkouts (what each was for, its status and total); erasing keeps the checkouts, refunds and disputes, for the books, and forgets whose they were.

## Settings and env vars

- `stripe_secret_key` and `stripe_webhook_secret` (sealed): saved only by Connect Stripe on Payments, never answered or kept in a version.
- `currency` (string, default `usd`): every price's currency, fixed once a checkout exists. A checkout being started holds payments' currency lock shared to its seller's commit, and a change of currency holds it alone, so none is made in a currency that's changing.
- `collect_tax` (bool, default false): Stripe Tax adds sales tax on Stripe's page; set it up in Stripe first.
- `open` (bool, default false): anyone can check out; until then only the owner can, for the order that checks it (a test order; with a live key, a real one).
- `seller_name`, `seller_address`, `policies_url` (strings, default empty): who sells, on receipts and Stripe's page; the policies a page of the site (`/policies`) or an https address.

Every field is in `schemas.OWN_ROUTE`: the kernel's Settings form can't change any of them, so a `kernel.settings.manage` holder can't swap where the payouts go or open the Marketplace past its steps. No env vars: the key is the owner's, typed on Payments.

## Install notes

`mechframe add payments`. Then, as the owner, on Payments:

1. In Stripe, under Developers › API keys, create a restricted key with Checkout Sessions: Write, Charges and refunds: Write (both, where Stripe lists them apart), PaymentIntents: Read, Shipping Rates: Read and Webhook Endpoints: Read.
2. Under Developers › Webhooks, add an endpoint at `<SITE_URL>/api/payments/webhooks/stripe` sending `checkout.session.completed`, `checkout.session.expired`, `charge.refunded`, `refund.updated`, `refund.failed`, `charge.dispute.created`, `charge.dispute.updated` and `charge.dispute.closed`, and copy its signing secret. **A site connected before 0.1.12** adds the three `charge.dispute` ones to the endpoint it has. Choose Snapshot, not the Thin that Stripe recommends: payments can't read a thin notice.
3. Connect Stripe with both, test keys first; make a test order through the selling module, check the notices, and add the business details.
4. Refund the test order while its key is still in, and wait until it shows as refunded: a refund that settles after the keys change can't be read, and what the order took stays out of stock. Then put the live keys in the same way before you open it. Opening then needs an order of their own: a real card is charged, and Stripe keeps its processing fee when it's refunded. A Marketplace that's already open stays open when its keys change, so close it before you swap them if you want that order first.

A site's CSP needs nothing more: the buyer leaves for Stripe's page and comes back.

## Extension points

- Backend `public.py`: `start`, `checkout`, `details`, `refund`, `end`, `connected`, `is_open`, `currency`, `seller`, `money`, and the types `Line`, `Rate`, `Shipping`, `Checkout`, `Paid`, `Buyer`, `Refund` and `Seller`. A seller finds its own thing by an event's `purpose`.
- **A seller closes what a bank took back:** it hears `payments.dispute.changed`, then asks `held(db, checkout_id)` for how the payment stands now, never the event's own word, so the order it hears two in doesn't matter.
- For a module that answers the bank: `waiting`, `answered`, `dispute`, `disputed_by`, `let_go`, `answer`, `unheard`, `EVIDENCE` and `MAX_FIELD`, with the type `Dispute`.

## Known limits

- One card payment a checkout; refunds are of the whole payment.
- The refund check trusts Stripe to refuse a key for its permission before it looks for the payment, which its docs don't say. Were it the other way round, such a key would connect, as it did before 0.1.7, and its first refund fail. A test order refunded in test mode proves it either way.
- A dispute opened before 0.1.12, or before the endpoint sends the three notices, isn't known until Stripe's next notice about it.
- On a site without the module `chargebacks`, what was bought closes and opens by itself, and only Stripe's own email tells the owner why.
- No PayPal yet (the board's "Later"), and no splits between artists: payouts are the owner's.
- "Run a test order" ("Place a real order" with a live key) opens the site: payments has no shop of its own, so the order is the selling module's.

## Source and license

New code for MechFrame, to the Marketplace contract's payments part (`dev plans/contracts/marketplace.md` §2 A, decision 0086) and VM Website's AdminPayments board. Stripe's hosted Checkout through Stripe's `stripe` SDK (MIT), called from the server only. The owner's code, proprietary.
