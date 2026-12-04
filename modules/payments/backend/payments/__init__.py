"""payments: money taken for any module through Stripe's hosted Checkout
(`dev plans/contracts/marketplace.md` §2 A, decision 0086).

A module that sells (shop, later licensing and print-on-demand) lists
`payments` in `requires` and calls `payments.public.start` with its own rows'
lines and prices: payments makes a Stripe Checkout Session, card only (Apple
Pay and Google Pay come with it on Stripe's page), and keeps one row for it.
The buyer pays on Stripe's page, never the site's. Stripe's signed notices
(`POST /api/payments/webhooks/stripe`) say it was paid, lapsed or refunded:
each is checked against the sealed signing secret within Stripe's 300 s,
kept once by its id, and handled in one transaction that emits
`payments.checkout.completed`, `.expired` or `payments.refund.issued` for the
seller to act on. The amounts are Stripe's, never the browser's.

The owner connects Stripe on Payments (`payments.settings.manage`, owner
only): a restricted key, checked with Stripe before it's sealed, and the
webhook's signing secret, after a recent sign-in. Every setting is saved only
by payments' own routes (`schemas.OWN_ROUTE`): the kernel's Settings form
can't swap the key. Until the owner opens it, only they can check out, for a
test order.

The browser is sent to Stripe's page by its address, a navigation no CSP
directive holds back, and loads nothing from Stripe here: `CSP` is empty.
"""

from typing import Any

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
