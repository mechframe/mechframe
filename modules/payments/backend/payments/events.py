"""The events payments emits (SPEC.md section 11; `dev plans/contracts/marketplace.md` §2 A).

Each goes in the transaction that handles Stripe's notice (or a refund made
here), so it's emitted once: a notice is kept by its id, and a refund's event
goes only when it first turns `succeeded`. A seller finds its own thing by
`purpose` (`shop.order:<id>`) and reads the rest through `payments.public`.

- `payments.checkout.completed` v1 `{checkout_id, purpose}`: paid; the amounts
  are Stripe's (`checkout`), the buyer's address Stripe's too (`details`).
- `payments.checkout.expired` v1 `{checkout_id, purpose}`: it lapsed unpaid.
- `payments.refund.issued` v1 `{refund_id, checkout_id, purpose, amount, full}`:
  money went back, from Payments or from Stripe's dashboard; `full` when the
  whole payment has.
"""

from __future__ import annotations

from kernel import events


@events.payload("payments.checkout.completed", v=1)
class CheckoutCompleted(events.Payload):
    checkout_id: str
    purpose: str


@events.payload("payments.checkout.expired", v=1)
class CheckoutExpired(events.Payload):
    checkout_id: str
    purpose: str


@events.payload("payments.refund.issued", v=1)
class RefundIssued(events.Payload):
    refund_id: str
    checkout_id: str
    purpose: str
    amount: int
    full: bool
