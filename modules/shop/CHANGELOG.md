# Changelog: shop

## 0.1.21

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): buyers' names, emails and addresses are made up, tracking numbers go, and each key that opens an order is another; what was bought, prices and stock stay.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.20

- Added: the checkout can be tried with nothing kept (`rehearsals.py`, hook 18, decision 0165), so `site-watch` on another site can say when it stops working. One thing that's for sale is taken through it: the checkout is started at Stripe and ended there at once, so nobody can pay it, and no stock is held, no order kept and no order number used up. A shop that isn't open, or has nothing in stock, says there's nothing to try.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.37` or later, so upgrade the kernel first.

## 0.1.19

- Added: `lost` on an order as its buyer reads it (`GET /orders/mine` and the order opened by a mailed key), beside `held`. Once a chargeback is lost, the buyer has their money back, and a site's own order pages can say that in place of "Your bank is looking into this payment" (decision 0164).
- Changed: `shop.order.held` is v2, `{order_id, held, lost}`, and it's said again when the bank decides for the buyer, so a module that delivers can say the same. What's closed stays closed.
- **To upgrade:** copy the module's files again over the site's. No migration, and orders already lost say so at once. A site that draws its own order pages may show `lost`; one that doesn't is as it was. A module of the site's own that listens to `shop.order.held` may now hear `held` twice.
- Tests: each seen failing first.

## 0.1.18

- Fixed: an order whose chargeback was lost says so on Orders. It said "With their bank" and "On hold" for good, as if the bank were still deciding. Its payment reads **Chargeback lost** now, its delivery **Not shipped**, or **Withdrawn** where nothing ships, and the order says the bank gave the buyer the money back. The words alone change: it still doesn't ship, and what it delivered stays closed.
- Added: `lost` on an order's answers to staff, beside `held` and `held_at`.
- **To upgrade:** upgrade payments first (it requires `^0.1.13`), then copy the module's files again over the site's. No migration: orders already lost say so at once.
- Tests: each seen failing first.

## 0.1.17

- Added: **an order whose buyer's bank took the money back waits** (decision 0153). It leaves the to-ship list and doesn't ship, 409 `shop.held`, and Orders says so where Refund and Mark as shipped were. Its buyer reads that their bank is looking into the payment. It goes on by itself if the bank decides for the owner.
- Added: `shop.order.held` v1 `{order_id, held}`, so a module that delivers closes what it delivered and opens it again. An order's answers say `held`, and staff's `held_at`.
- Added: what shop knows of a sale, for whoever answers the bank (`proof.py`, hook 16): what was bought, when it was paid, that its receipt was queued, the parcel with its address and tracking.
- **To upgrade:** `mechframe upgrade kernel` first (it requires the kernel `^0.1.0-dev.32`), then payments 0.1.12 and this, then migrate: `shop_0003` adds `shop_order.held_at`. A site that draws its own order pages may show `held`; one that doesn't is as it was.
- Tests: held on an open or lost one, let go on a won one, whatever order they're heard in; one heard before its payment.

## 0.1.16

- Changed: what a product is about, and what it delivers, are found in the kit's window (`ItemPicker`, decision 0155): every kind of thing is searched at once as it's typed. Nothing about selling changes.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.28` or later, so upgrade the kernel first.

## 0.1.15

- Fixed: a product's Pictures card says Pictures once. Under the card's title stood the same word again; it's there for screen readers alone now, as the name of the group.
- Fixed: a rarer accent mark in a product's or a category's name goes from its address and its letter stays, as the server does it. Such a mark cut the word in two with a hyphen.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.14

- Fixed: a product's tags past the twentieth were dropped without a word, and "Saved." was said. The box says how many to take off now, and nothing is saved until they are.
- Fixed: when **Load more** fails, in Products, Orders and What it's about, what's shown stays and a note beside it says what didn't come, with Try again. Every product or order went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.13

- Added: **History** in a product's editor (the kernel's hook 15, decision 0134): the last 50 saves, what differs from now in words, and Bring back this version, which can itself be undone. A version holds what the editor saves, each variant's price included. It never holds the stock: each variant keeps the stock it has today, and one taken off since comes back with none, which the note says. A variant that orders name stays, and what else can't come (an address another product took, a category, tag or picture deleted since, a file a variant delivered) leaves the product as it is now there, named in the note.
- Changed: a deleted product goes to **Trash** for 30 days, and its delete dialog says so. The note after it has Undo. Restored, it's a draft with its address, its pictures, its variants and the stock they had. A product orders name still can't be deleted.
- Changed: a deleted product's pictures stay "Used in" that product until it's gone for good, so the library keeps them meanwhile.
- It requires the kernel `^0.1.0-dev.15` and media `>=0.2.15`: run `mechframe upgrade kernel`, then upgrade media, first. No migration, and no route or answer of the shop's own changes.
- **To upgrade:** copy the module's files again over the site's.

## 0.1.12

- Added: the receipt, the shipping notice and the notice to staff each carry names for staff, shown by a site's Email log: Order receipt, Order on its way, and New order, for staff (decision 0128). No email's own words change. It requires the kernel `^0.1.0-dev.14`: run `mechframe upgrade kernel` first. No migration.

## 0.1.11

- Fixed: in a product's editor, a tag or a new category named only in letters no address can be made from, such as 夜, or a new category with no name, cleared the ones the product had and said "Saved." Each is marked now, and nothing is saved until it's put right. An empty Tags box, and None, still clear them.
- Fixed: "Use theirs" with nothing else changed said "Saved." and left the question open. It closes.
- Fixed: a new category being named was closed, and the product's own cleared by the next save, when a save already on its way came back, or the product came off sale. The box stays open now.
- Fixed: "Use theirs" picked over a new category, where theirs is none, saved nothing and left the question open. The rest is saved now.
- **To upgrade:** copy the module's files again over the site's; no migration.
- Tests: each seen failing first.

## 0.1.10

- Changed (the owner's words, 2026-12-27): Products, before the Marketplace opens, says to "place an order to check it", where it said a test order: with a live Stripe key that order charges a real card.
- **To upgrade:** copy the module's files again over the site's; no migration.
- Tests: seen failing first.

## 0.1.9

VM Website's SP14, a guest's own link to their order (`dev plans/contracts/shop-guest-link.md`, the owner's answer of 2026-12-24).

- Changed: "See your order" in a guest's receipt and shipping notice opens **that order**, `<path>/thanks?order=<key>`, where it opened the Marketplace's front page. Each mail has a key of its own, only its hash kept, so the receipt's link, a resent receipt's and the shipping notice's all go on working. `GET /orders/view/{key}` reads either kind of key. A member's link still opens their orders.
- A mailed key only shows the order, with its tracking once it ships: no name, address, email or card, and it ends no checkout. Erasing the buyer stops their links.
- **To upgrade:** copy the module's files again over the site's and run the migration `shop_0002` (an empty table, `shop_order_key`). A site's thank-you page is opened from a mail now too, days later: empty the cart there only for the browser's own checkout, never because the page was opened. Mails sent before the upgrade keep the link they had.
- Tests: each seen failing first.

## 0.1.8

- Changed: **a price is in US format whatever the reader's browser writes numbers in**, "$25.00" and "$1,234.56" (the owner's pick, 2026-12-19), to match the dates, which are in US order by decision 0107. `money()` gave "US$25.00" in a British browser. A site may still name its own `locale`. Nothing changes in a US browser, so nothing looks different on the boards.
- **To upgrade:** copy the module's files again over the site's. There's no migration, and no answer changes.
- Its test, in `tests/web/cart.test.tsx`, was seen failing first, in a browser that writes numbers the British way.

## 0.1.7

VM Website's SP13, a buyer who backs out gets their stock back (`dev plans/contracts/shop-stock-hold.md`, the owner's answers of 2026-12-18). Needs payments 0.1.6.

- Added: Stripe's Back link is `<path>/cart?back=<key>`, and `POST /api/shop/checkout/end` `{key}` (public; 204 for any well-formed key, known or not, 422 for a malformed one) ends that order's checkout through `payments.end` and, once Stripe has ended the page, gives its stock back at once, the order `expired`. While Stripe won't end it (paid meanwhile, or unreachable), the order and its hold stay as they are. `useBackFromCheckout()` does it on a site's cart page and takes `back` out of the address.
- Added: `POST /checkout` answers the order's `key` beside `url`, and `useCheckout()` keeps it in the browser (`mf-shop-checkout`). `useQuote()` and `useCheckout()` send it as `replaces`: the quote counts what that order holds as the buyer's own, and the next checkout ends it first, in a transaction of its own committed before the new one starts, so a refused new checkout leaves it ended (cubic and Codex on #274). A checkout Stripe won't end (paid meanwhile) keeps its hold, and the new one is 409 `shop.sold_out` as before. `useOrderView()` forgets the key once its order isn't pending; `useBackFromCheckout()` keeps it, since the route's 204 doesn't say whether Stripe ended the page: a checkout still open is ended by the next one. Finding none kept (its page gone), it keeps the one in `back`, best effort across tabs. A full storage keeps the key in memory, apart from the cart's storage, and removes from storage only the key that page had. The quote reads the buyer's own hold and everyone's in one statement.
- Added: each quote line's `held`, how many other people's open checkouts hold, so a site can say someone is checking out the last one rather than "Sold out".
- Tests: each seen failing first. Giving the stock back before Stripe has ended the page, and `held` counting the buyer's own hold, each fail them again.

## 0.1.6

VM Website's asks for its own Marketplace pages (`dev plans/contracts/shop-public-reads.md`, SP10 to SP12):

- Added (SP10): `shop.public.products(db, *, category=None)`, every live product's card, newest first, with `updated_at` as a `datetime`, so a site whose shop is at its own path can list its products in its own server copy and sitemap.
- Added (SP11): `GET /api/shop/categories` (public, cached a minute), `shop.public.categories(db)` and `useCategories()`: the categories with a live product, in the order staff set.
- Added (SP12): a card's `price_varies`, true when some variant costs more than its `price`, so a card can say "From". Each card also gains `updated_at`. Both are on `GET /products` and `GET /products/{slug}`.
- Tests: each seen failing first; the categories' live filter and the "From" rule each fail them again when broken.

## 0.1.5

- Changed (decision 0102, `dev plans/contracts/kernel-dev-builds.md`): requires the kernel `^0.1.0-dev.1`, the first build with `refs.find(..., pin=True)` (decision 0092), which it calls. `mechframe add` and `mechframe check` now refuse it on an older kernel, which it would have failed on without a word; run `mechframe upgrade kernel` first. Nothing else changes.

## 0.1.4

- Fixed (decision 0092, `dev plans/contracts/refs-delete-race.md`): a product's save pins what it's about and what its variants deliver (`kernel.refs.find(..., pin=True)`), so a delete of one under way meanwhile makes the save wait, then refuse it as gone (`shop.no_such_thing`, `shop.cant_deliver`), and a delete asked meanwhile waits for the save, then sees the product as a use. A buyer can no longer pay for a file deleted as its variant was saved.
- Tests: a save holds what it's about and delivers until it ends, seen failing first, and failing again with either pin taken out.

## 0.1.3

VM Website's board check of 0.1.1 (Dev 43, its `dev plans/2026-12-06-take-shop-011.md`), measured at 1440 and 390 in `boards.spec.ts`:

- Changed (SP5): Products draws the picture and the name in one cell under one head, Product, as the AdminProducts board's colspan does: the picture 18px in and the name 74px in, with no column of the picture's own taking the table's spare width. A screen reader names each row by the product alone.
- Changed (SP9): How products are handled is the kit's Accordion, as Orders' Shipping rates, its line beside the title at every width and the chevron at the right.
- Changed (SO2): an order's Total, Paid with and Ships to sit in the font's own line, as the AdminOrders board's, not the small type's 21px.
- Changed (SO6, SO7, VM Website's measure of #228): an order's number and its item line beside the picture sit in the font's own line too, as the board's (23px for 18px Big Shoulders, 18px for 14px Geist), not 23.4px and 21px.

## 0.1.2

- Fixed (the v1.0 gate's evidence, `dev plans/2026-12-06-v1-gate-evidence.md`): `MODULE.md` gains Source and license, the eighth section SPEC 17 asks of it, now checked by `tools.validate_schemas`.
- Fixed (the side lane, from CodeRabbit on #225): `shop.spec.ts` connecting Stripe while downloads' order-actions spec does the same on another worker. The later save is 409 `kernel.settings_conflict`; the spec reads again and goes on once Stripe is connected.

## 0.1.1

- Added (`dev plans/contracts/marketplace.md` §2 B, VM Website's AdminProducts and AdminOrders boards): Marketplace › Products, the product editor and Marketplace › Orders, with the shipping rates folded under Orders, and their sidebar links under Marketplace.
- Added: a product's row says who handles it, whether it ships, its pre-order and its stock; an order's row says its items in words, whether it ships, whether a member bought it and whether a refund is asked; the list names the order that has waited longest to ship; an order shows its first picture; `POST /admin/preview` for the editor's description.
- Added: Orders draws the kernel's slot `shop.order.actions` (decision 0089) on a paid order with nothing to ship, where downloads puts "Resend download links".
- Changed: `GET /admin/rates` answers the rates' `version`, and `PUT /admin/rates` takes it: a save from an older read is 409 `shop.rates_changed` with the rates now, and the editor keeps what's typed and offers "Show theirs".
- Review (Codex and CodeRabbit on #222), before landing:
  - **The editor:** typed words that still read as the same tags stay as typed, and tags a merge brings in are written back into the box; what's typed while a new product is being made stays as the address moves to it; a conflict resolved keeps what was typed while it was asked.
  - **The rates:** a read in the background never replaces what's typed, and a save sends the version it was typed over.
  - **Orders:** a refunded order that would have shipped says "Not shipped", not "Withdrawn" (`ships` on a row); an order opens without its picture while public storage is off.

## 0.1.0

- Added (decision 0087, `dev plans/contracts/marketplace.md` §2 B): products with variants, stock, pictures, a category and tags, publishable, about another module's thing, and delivering others' things once paid; the cart's quote; checkout that holds stock and starts Stripe's through payments in one transaction, a second buyer of the last one waiting then refused; payments' three events acted on once each, in any order; orders numbered from 1001, shipped with tracking, refunded before shipping, receipts, the CSV export; shipping rates by region; the Dashboard's item and steps, search, hook 11's uses, server copy, privacy and the site's path. The web gives `public.ts`'s reads, the cart, checkout and the buyer's orders; the admin pages come with 0.1.1.
- Review (Codex and CodeRabbit on #219), before landing:
  - **Stock:** a sale or a refund's restock changes the product's version. An order line keeps whether it held stock, its key to its variant is RESTRICT, and a restock stops at the limit.
  - **Orders:** a refund asked holds shipping. An erased buyer stays erased when a late payment is heard, and the export holds pending orders.
  - **Saves:** the rates save is serialized. `null` is refused except for `about` and `category`.
  - **Small fixes:** CRLF in the CSV, whole quantities in the cart, and hook 11's `USES` query typed as JSONB.
  - **CodeRabbit's second look:** an order line keeps what its payment took, and its refund gives back only that. A limit set on a variant with none counts the checkouts under way as holds. A checkout holds a limit set as it starts, and writes its lines inside its savepoint, so a variant deleted meanwhile is sold out.
