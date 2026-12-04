# Changelog: payments

## 0.1.0

- New (`dev plans/contracts/marketplace.md` §2 A, decision 0086): Stripe's hosted Checkout for any module through `payments.public` (`start`, `checkout`, `details`, `refund`, `connected`, `is_open`, `currency`, `seller`); Stripe's signed notices, each kept once, emitting `payments.checkout.completed`, `payments.checkout.expired` and `payments.refund.issued`; whole refunds, from the site or Stripe's dashboard, emitted once; Marketplace › Payments to VM Website's AdminPayments board, with Connect Stripe, the five steps, the notices' check and the money settings; the Dashboard's `payments.connect` step and `payments.notices` item; and the daily `payments.prune_events`.
