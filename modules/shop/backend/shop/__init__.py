"""shop: products sold through payments (`dev plans/contracts/marketplace.md`
§2 B, decision 0087).

A product is published through the kernel's lifecycle (hook 1), filed under a
category and tags (hook 2), pictured from media's library, may be about
another module's thing (hook 11: the release behind "Listen first"), and has
one or more variants, each with its price, its stock (held while a buyer is
on Stripe's page, so a one-of-one can't sell twice), whether it ships, and
what it delivers: things of a module that hears `shop.order.paid`, such as
downloads' files. The cart lives in the browser; `POST /api/shop/checkout`
prices it from the rows, holds the stock, makes the order and starts
payments' checkout in one transaction. payments' events make the order paid
(with Stripe's amounts and buyer), lapsed or refunded; shop sends the
receipt, tells staff, and emits `shop.order.paid` and `shop.order.refunded`
for the modules that deliver. Staff ship, refund before shipping, resend
receipts and export orders.

`SITE_OPTIONS` is `Options` (hook 12, decision 0082): where the site's shop
pages are, `/shop` unless its `app/site/options.py` says otherwise.
`CSP` is empty: pictures are media's to serve, and the buyer pays on Stripe's
page, a navigation away.
"""

from typing import Any

from shop.options import Options

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
SITE_OPTIONS = Options
