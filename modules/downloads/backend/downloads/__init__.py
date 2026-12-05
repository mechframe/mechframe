"""downloads: private files bought through shop, or granted, downloaded by
short signed links (`dev plans/contracts/marketplace.md` §2 C, decision 0088).

Staff upload a file straight to the bucket's private half (`kernel.uploads`).
A shop variant delivers it (`REFS`'s `downloads.file`; shop's Delivers offers
it because downloads hears `shop.order.paid`), and a paid order makes a grant
per file with `per_purchase` uses, mailed to the buyer as keys. A grant opens
its file through hook 9 (`GRANTS`): the buyer's account, or one whose
confirmed address bought it. Each download is a signed link of `link_minutes`
that spends a use under the grant's row lock. A refund revokes the order's
grants. Staff see who downloaded what, allow more, resend and revoke.

`SITE_OPTIONS` is `Options` (hook 12, decision 0082): where an emailed key's
page is, `/downloads` unless the site's `app/site/options.py` says otherwise.
`CSP` is empty: a download is a navigation to the bucket, not something the
page loads.
"""

from typing import Any

from downloads.options import Options

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
SITE_OPTIONS = Options
