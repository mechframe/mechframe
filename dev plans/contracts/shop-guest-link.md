---
feature: a guest's own link to their order in shop's mails, the `shop` module 0.1.9 (SP14)
status: approved by the owner, 2026-12-24 (§8, answer 1)
plan: VM Website's ask SP14, sent 2026-12-24
---

# Contract: a guest's order link (SP14)

## 1. Goal

A guest's receipt and shipping notice say "See your order", and the link opens the Marketplace's front page (`service.py`, `_receipt` and `ship`: `{base}/orders` for a member, `{base}` alone for a guest). After this it opens that order, with its tracking once it has shipped. A member's link stays as it is.

## 2. How

- Each mail to a guest carries a key of its own: `<path>/thanks?order=<key>`, the page Stripe already returns the buyer to, read by the same `GET /api/shop/orders/view/{key}`.
- Only the key's SHA-256 is kept, as with the thank-you page's key and downloads' keys. The mail is the only place that has the key.
- Every mail's link goes on working: the shipping notice doesn't stop the receipt's, and a resent receipt doesn't stop the first.
- A mailed key only shows the order. It can't end a checkout or give stock back (`replaces`, `POST /checkout/end`): those match the browser's own key (`view_hash`) alone, and a mailed key is never that one.
- What the page shows (`OrderShown`): number, state, items, amounts, dates, tracking. No name, address, email or card, as today.

## 3. Data

Migration `shop_0002`: the table `shop_order_key`, `key_hash` (sha256, its primary key), `order_id` (the order's, CASCADE, indexed), `created_at`. No change to `shop_order`.

A person erased (`forget`): their orders' mailed keys are deleted, so the links stop. The export lists no keys.

## 4. Files, in one PR

- `modules/shop/backend/shop/`: `models.py`, `service.py` (`_mail_link`, used by both mails; `by_key` finds either key; `forget`), the migration.
- Tests first, each seen failing: `tests/contract/` and `tests/backend/test_orders.py`.
- `module.json` 0.1.9, `CHANGELOG.md`, `MODULE.md`; `catalog.json` and `docs/HOST-VARIABLES.md` regenerated; a line in `marketplace.md`'s "Changes after approval" and one in decision 0087.

## 5. Conventions this follows

downloads mails a guest a key per file, only its hash kept (the owner's answer to `marketplace.md` §8, 7: the emailed link works for as long as the purchase stands). The view route keeps its limit of 30 a minute, and a wrong key answers the same 404 as no order.

## 6. Non-goals

- A guest's list of all their orders, or a "find my order" form.
- New words in the mails, or a member's link.
- The page itself. VM Website draws it. It says "Thank you" and empties the cart of a buyer who is paying (`paidNow`), so an old link opened while a newer checkout is under way would empty that newer cart. VM Website guards it: the browser keeps the key of the order it left for Stripe with, and the page empties the cart for that order alone, never because a mail opened it.

## 7. Acceptance

- A guest's receipt, resent receipt and shipping notice each hold a link that answers their order, and all three work at once; the last says it shipped, with its tracking.
- A member's mails still link to Orders.
- A mailed key as `replaces`, or at `POST /checkout/end`, changes nothing.
- After the buyer is erased, each mailed link is 404.
- The key itself is in no table, log line or audit row but the queued mail; `shop_order_key` keeps only its hash.

## 8. The owner's answer

Asked 2026-12-24, answered the same day: **their order** (1).

**What should a guest's "See your order" open?**

1. *Recommended:* their order, by a private link. A guest can check what they bought and follow the parcel without an account. Anyone they forward the mail to can see the items, amounts and tracking, but no name or address. It takes a small table.
2. *The other way:* no private link. A guest's mail says "Visit the Marketplace" instead. Nothing to store and nothing to forward, but a guest has only the email itself to go by.
