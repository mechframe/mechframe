# Changelog: payments

## 0.1.14

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): Stripe's ids are others, and its notices don't come along; amounts and states stay. A test copy takes a Stripe test key only: a live one is refused on Connect Stripe, in the key's own field.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.13

- Added: `payments.public`'s `lost(db, checkout_ids)`, the payments among these the bank gave to the buyer, told from the ones it's still deciding. It's for a seller's words alone: what's closed is still `held`'s to say, and nothing about it changes. One let go, or with another chargeback still open, isn't among them.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: lost, still open, won, let go, and one of each on one payment.

## 0.1.12

- Added: **what a buyer's bank does with a payment** (`dev plans/contracts/chargebacks.md`, decision 0153). Payments hears three more of Stripe's notices, `charge.dispute.created`, `.updated` and `.closed`, and keeps each dispute: the amount, the bank's reason, how it stands and when to answer by, with nobody's name or address. While the bank has the money, and after it gave it to the buyer, what the payment bought is held; it opens again if the bank decides for the owner. A bank that only asks, with no money taken, holds nothing.
- Added: `payments.dispute.changed` v1 `{dispute_id, checkout_id, purpose, state, held}`; `payments.public`'s `held`, `waiting`, `answered`, `dispute`, `disputed_by`, `let_go`, `answer` (evidence put in Stripe as a draft, never sent), `unheard`, `money` and the names `EVIDENCE`, `MAX_FIELD` and `WHOLE_CURRENCIES`.
- Changed: a payment the buyer's bank has isn't refunded, 409 `payments.disputed`. Stripe refuses it, and the buyer would have been paid twice.
- **To upgrade:** copy the module's files again over the site's, then migrate: `payments_0002` adds the table `payments_dispute`. Then, in Stripe, under Developers › Webhooks, open the endpoint for this site and add the three notices. **Until that's done the site never hears of a chargeback;** Check, on Payments, names the ones it lacks. The key needs nothing new.
- Tests: each status to its state; notices late, twice, out of order and in one second; two disputes on one payment; a bank that changes its mind after "lost".

## 0.1.11

- Changed (the owner's pick, 2026-12-30): on a phone, the button of a step before the shop opens stands under the step's words, which take the whole width. Beside them it left a thin column. A step that's done keeps its Done beside its title, and at 601px and wider nothing moves.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: in a browser at 390 and 1440px, seen failing first.

## 0.1.10

- Changed (the owner's words, 2026-12-28): on Roles, the Payments permission's line says to "place an order to check it while it's closed", where it said a test order: with a live Stripe key that order charges a real card.
- **To upgrade:** copy the module's files again over the site's; no migration.

## 0.1.9

- Fixed (the owner's words, 2026-12-27): **with a live Stripe key, Payments no longer calls the order before opening a test.** The banner says an order charges a real card, and the step reads "Check that real payments work", with "Place a real order" and that Stripe keeps its processing fee on a refund. With a test key, or none, the words are as they were.
- Fixed (the owner's pick): the step counts a paid order only in the mode of the key in use, as the notices' step does. A test order no longer ticks it once a live key is in, so a Marketplace opens on a live key only after one live order; refunding that order keeps the tick.
- Fixed: a Stripe key or business details changed at the very moment the owner opens the Marketplace can't get past the steps. A key's change and a save of the money settings now wait for each other.
- **To upgrade:** copy the module's files again over the site's; no migration. A Marketplace that's already open stays open.
- Tests: each seen failing first.

## 0.1.8

- **Stable** (decision 0091): it passes every row of SPEC 16's quality gate in CI, and SPEC is v1.0. Only its status and version change: no code, no answer and no migration.

## 0.1.7

- Fixed (VM Website's PY14, the owner's word): Connect Stripe says to choose Snapshot, not Thin, for what the webhook sends. Stripe recommends Thin now, and a thin notice doesn't carry its object, so payments answers it 400 `payments.bad_event` and no order would show as paid.
- Fixed (PY15, the owner's word): a key Stripe says can't make refunds is refused as it's connected, 422 `payments.key_refused` saying which permission to set, rather than failing at the first refund. The check asks Stripe to refund a payment that can't exist (`pi_mechframe_key_check`), so nothing is refunded; the attempt shows in the account's request logs in Stripe. Only Stripe's `resource_missing` passes it: any other refusal is 502 `payments.stripe_failed` in Stripe's words, and no key is kept. Not proven against Stripe yet: its docs don't say it looks at the permission before the payment, and if it doesn't, such a key still connects as before (`MODULE.md`, known limits). The key's permissions list Charges and refunds: Write on one line, where it had Refunds: Write and Charges: Read: Stripe's docs give making a refund to `charge_write`. A key connected already is kept as it was.
- Tests: each seen failing first; the harness's Stripe fake gains `NO_REFUNDS_KEY`, a key that sells and can't refund.

## 0.1.6

- Added (VM Website's SP13, `dev plans/contracts/shop-stock-hold.md`): `payments.public.end(db, checkout_id)` ends an open checkout early. Stripe expires its session first (`POST /v1/checkout/sessions/{id}/expire`), so its page can't be paid from then on; then the row is `expired` and `payments.checkout.expired` is emitted once, as Stripe's own notice would. It answers False and changes nothing when the row isn't open, or when Stripe won't end it (paid meanwhile, or unreachable), so a seller gives back what it held only for a page that can't be paid. A session Stripe has ended already (its deadline passed, or an earlier end whose transaction rolled back), its notice not here yet, is read back from Stripe and the row follows it. Stripe's notice for an ended session finds the row not open.
- Tests: `test_end.py`, each case seen failing first; the harness's Stripe fake answers the expire call, refusing a session that isn't open, or is past its deadline, as Stripe does. A refusal is asked once, Stripe down three times (the SDK's retries).

## 0.1.5

- Fixed (the v1.0 gate's evidence, `dev plans/2026-12-06-v1-gate-evidence.md`): `MODULE.md` gains Source and license, the eighth section SPEC 17 asks of it, now checked by `tools.validate_schemas`. The contract tests put `PUT /admin/payments/settings` to who may reach it, as every other admin route already was: signed out 401, an admin who isn't the owner 403.

## 0.1.4

- Fixed (VM Website's board check of 0.1.3, PY10 to PY13, the owner's word): Marketplace › Payments against its AdminPayments board. A provider's words run to its pill, with no gap between them, so Stripe's line wraps where the board's does (PY10). Sales tax's row has no rule above it in the money settings, its 12px above and below kept (PY11). A step's mark is 26px square with its border inside, not 28px, so the steps' words start where the board's do (PY12). The grid is 20px apart both ways, so stacked the side column sits 20px under the steps, and it stacks at 960px and below, as every admin board does (PY13).

## 0.1.3

- Fixed (VM Website's board check, PY3 and PY5, the owner's picks): Open it is outlined while it waits and primary once every earlier step is done, so the page's one primary button is the next step's, as the AdminPayments board draws it. Sales tax's switch is labelled as Currency's field is, in the theme's meta size, muted, at 400, so the money settings' card has one label style; the switch and its note are as they were.
- Fixed (PY9, the owner's pick): the cards sit 20px under the alert, the board's, as the grid's columns are apart; they were 16px.

## 0.1.2

- Fixed (VM Website's board check of 0.1.1, PY7): a provider's name, Stripe and PayPal, is in the page's own text colour again, as the AdminPayments board draws it; 0.1.1 set it to the softer `--mf-color-text`. It keeps 0.1.1's 14px.

## 0.1.1

- Fixed (VM Website's board check of 0.1.0, PY1 and PY2): Marketplace › Payments matches its AdminPayments board. The small text is the theme's `type.small` set as a whole `font`, no longer an invalid `font-size` that left it at 16px: a step's line and a provider's name 14px, the steps' count, a step's mark and a provider's line 13px, the money settings' note 12px. The spacing: the grid's columns 20px apart, a step's mark 14px from its words, a step's title 3px above its line, a provider's name 2px above its line, 4px below the progress bar, and the side column's cards 18px inside and 16px apart. Then the owner's yes to one more: the money settings' note 10px under its form.

## 0.1.0

- New (`dev plans/contracts/marketplace.md` §2 A, decision 0086): Stripe's hosted Checkout for any module through `payments.public` (`start`, `checkout`, `details`, `refund`, `connected`, `is_open`, `currency`, `seller`); Stripe's signed notices, each kept once, emitting `payments.checkout.completed`, `payments.checkout.expired` and `payments.refund.issued`; whole refunds, from the site or Stripe's dashboard, emitted once; Marketplace › Payments to VM Website's AdminPayments board, with Connect Stripe, the five steps, the notices' check and the money settings; the Dashboard's `payments.connect` step and `payments.notices` item; and the daily `payments.prune_events`.
- Review fixes before the release (Codex and CodeRabbit on #211): five notices, so a pending refund settles and a failed one is kept failed and shown on the Dashboard; notices heard in any order; a refund after a part refunded in Stripe refunds what's left; the currency held by a lock while a checkout starts; a notice's signature read by ASCII patterns, whole seconds compared; whole-number lines and rates; the page's dialogs kept open while their request is out, the version read again after a conflict before Save is offered again (or said when that read fails), and a save kept shown when the read after it fails.
