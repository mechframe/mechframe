# shop

Sells things: products with variants and stock, paid on Stripe's page through payments, and orders shipped or refunded. The contract is `dev plans/contracts/marketplace.md` (§2 B); decision 0087 records the module, the stock held through checkout and the kernel's `events.listeners`.

## What it does

**Products.** A product has a title, a line, words in Markdown, pictures from the media library, a category and tags, and one to 50 variants. A variant has a label, a price in minor units, its stock (none set: unlimited), whether it's a pre-order, whether it ships, and what it delivers once paid. A limit set on a variant with none counts the checkouts under way as holds, and can't go below them. A product is a draft, scheduled or live, as every publishable thing is; a live one is at `<the shop's path>/product/<slug>`. A product may be about another module's thing (the release behind "Listen first", a painting in portfolio), and a site lists "in the shop" beside it with `?about=<type>:<id>`. The editor's History (0.1.13) lists the last 50 saves and brings one back, never the stock, and a deleted product waits in Trash for 30 days: both through the kernel's hook 15.

**Delivers.** A variant may deliver things of another module's (downloads' files now; licensing's and print-on-demand's later) without shop importing it: Delivers offers only the types of modules that hear `shop.order.paid` (the kernel's `events.listeners`), and that module acts on the event. Ten things a variant at most.

**The cart and the quote.** The cart is the buyer's browser's (`useCart`): variants and how many, 25 lines. A variant that ships sells up to 10 at a time; one that doesn't (a file, a licence) sells one at a time, and the quote marks a second as short whatever its stock. `POST /api/shop/quote` reads it back at today's prices and stock, flags gone and short lines, and says where it ships and whether to ask "Ships to" first. Prices never come from the browser.

**Checkout.** `POST /api/shop/checkout` makes the order `pending`, holds its stock and starts Stripe's checkout through payments, in one transaction: a start payments refuses (closed, not connected, Stripe down) keeps no order and holds nothing. Two buyers of a painting's last one: the second waits for the first's hold, then is refused 409 `shop.sold_out` naming the variants; two buyers of a CD with plenty left both go through. A wait past 8 seconds is 503 `shop.busy`. The buyer has Stripe's 31 minutes to pay; if they don't, the hold goes back. A buyer who backs out gets it back at once (`dev plans/contracts/shop-stock-hold.md`): Stripe's Back link comes to `<path>/cart?back=<key>`, where `useBackFromCheckout()` ends that checkout, and the browser keeps its last checkout's key, so the quote counts that hold as the buyer's own and the next checkout ends it first (`replaces`), in a transaction of its own committed before the new one starts. Stock goes back only once Stripe has ended the page (`payments.end`): one paid meanwhile keeps its hold. Each quote line's `held` says how many other people's checkouts hold, so a site can say someone is checking out the last one.

**Once Stripe says so.** payments' events reach shop at least once and in any order, and each is acted on once: paid takes the stock, keeps Stripe's amounts and the buyer's details, mails the receipt, tells staff, and emits `shop.order.paid` with what each line delivers; lapsed gives the hold back; refunded in full (from Orders or Stripe's dashboard) gives unshipped stock back and emits `shop.order.refunded`. A refund heard before its payment settles the payment first. A part refund in Stripe's dashboard changes nothing here.

**When a buyer's bank takes the money back** (0.1.17, decision 0153), the order waits: it isn't among the ones to ship, it can't ship (409 `shop.held`) or be refunded, and shop emits `shop.order.held`, so downloads closes its files. It goes on by itself once the bank decides for the owner; a lost one stays as it is. Orders and the buyer's own pages say so: on Orders "With their bank" and "On hold" while it decides, then "Chargeback lost" and "Not shipped", or "Withdrawn" where nothing ships (0.1.18). An order as its buyer reads it has `held`, and `lost` once the bank gave them the money back (0.1.19), for the site's own pages to say. The bank only asking holds nothing.

**Orders.** Numbered from 1001. The thank-you page reads its order by the key in Stripe's return address (`<path>/thanks?order=<key>`), asking again while Stripe's notice is on its way; a signed-in buyer sees their orders. "See your order" in the receipt and the shipping notice opens a member's orders, or a guest's own order at that same page (`dev plans/contracts/shop-guest-link.md`). Each mail to a guest has its own key: every link goes on working, shows no name, address or email, and stops if the buyer is erased. Staff mark an order shipped with a tracking number (mailed to the buyer), refund it before it ships (from then it can't ship, and it leaves the to-ship list), resend the receipt, and export the orders as CSV. A sale or a refund that moves stock changes the product's version, so an editor's save read before it is refused rather than putting a sold one back on sale.

**Shipping.** Up to 10 fixed rates, each for a set of countries, at most 5 a country (Stripe's page shows 5). With more than one region, the cart asks "Ships to" first and Stripe shows only that country's rates.

## Use when / avoid when

- Use when: the site sells things, physical or delivered by another module, paid by card on Stripe's page, by members or guests.
- Use when: a one-of-one must never sell twice.
- Use when: staff ship by hand and want a tracking number on the order.
- Avoid when: payments recur or split between sellers, or prices depend on weight or a carrier's rates.
- Avoid when: nothing is sold: use portfolio or pages.

## What it adds

- **Routes**, under `/api/shop`:
  - public: `GET /status` `{open, currency, path}`; `GET /products?category=&about=&cursor=` (live, 40 a page, `max-age=60`; each card's `price` is its cheapest variant's, `price_varies` true when another costs more); `GET /products/{slug}` (404 `shop.product_not_found`); `GET /categories` (the categories with a live product, in staff's order, `max-age=60`); `POST /quote` `{lines, country?, replaces?}` (60 a minute; each line's `held`); `POST /checkout` `{lines, country?, replaces?}` (10 every 10 minutes) → 201 `{url, key}`, refused 409 `shop.sold_out` (`extra.variants`), 409 `shop.no_shipping`, 422 `shop.country_needed`, 503 `shop.busy`, and payments' 503 `payments.closed` and `payments.not_connected`; `POST /checkout/end` `{key}` (20 every 10 minutes; 204 for any well-formed key, known or not, its stock back only once Stripe has ended the page; 422 for a malformed one); `GET /orders/view/{key}` (30 a minute, 404 `shop.order_not_found`);
  - signed in: `GET /orders/mine?cursor=`;
  - `shop.product.manage`: `GET /admin/products?q=&category=&cursor=`, `POST /admin/products`, `GET`, `PATCH` and `DELETE /admin/products/{id}` (`version`: 409 `shop.changed` with the product as it is; 409 `shop.in_use` deleting one an order names, 409 `shop.variant_sold` dropping a variant one does, 422 `shop.stock_held` setting stock below what checkouts hold), `POST .../publish` and `.../unpublish`, `GET /admin/refs?for=about|delivers` and `GET /admin/refs/pick` (the things a product may be about or deliver), `POST /admin/preview` `{description}` → `{html}` (the editor's Preview). A product's row says who handles it (`handled_by`: `shop` when it ships, then each module whose things it delivers), whether it ships, its pre-order and its stock;
  - `shop.order.manage`: `GET /admin/rates` → `{items, version}` and `PUT /admin/rates` `{version, rates}` (409 `shop.rates_changed` with the list now, if someone saved it since; 422 `shop.too_many_rates`), `GET /admin/orders?q=&view=to_ship|shipped|digital|refunded&cursor=`, `GET /admin/orders/export` → `{filename, csv}`, `GET /admin/orders/{id}`, `POST .../ship` `{tracking}` (409 `shop.not_to_ship`, `shop.held` while the buyer's bank has the payment, and `shop.refund_underway` once a refund is asked, until payments' event turns the order refunded), `POST .../refund` (409 `shop.already_shipped`, `shop.not_paid`, and payments' `payments.disputed`), `POST .../receipt`. The list's rows say their items in words (`summary`), whether they ship, whether a member bought them and whether a refund is asked, and the list names the order that has waited longest to ship (`oldest_to_ship`); an order shows its first product's first picture (none while public storage is off).
- **Tables:** `shop_product`, `shop_variant`, `shop_product_image`, `shop_rate`, `shop_order`, `shop_order_line` and `shop_order_key`, and the sequence `shop_order_number` (migrations `shop_0001`, branch `shop`, after `payments_0001` and `media_0002`, `shop_0002`, the order keys, and `shop_0003`, `shop_order.held_at`).
- **Events:** emits `shop.order.paid` (v1 `{order_id, number, user_id, email, name, lines: [{line_id, title, quantity, delivers}]}`), `shop.order.refunded` (v1 `{order_id, line_ids}`) and `shop.order.held` (v2 `{order_id, held, lost}`, said again when the bank decides for the buyer); listens to `payments.checkout.completed`, `.expired`, `payments.refund.issued` and `payments.dispute.changed`.
- **Email:** `shop.receipt`, `shop.shipped`, and `shop.order_paid`, the notice to holders of `shop.order.manage`.
- **Dashboard:** the item `shop.to_ship` ("2 orders are waiting to ship"); the setup steps `shop.product` and `shop.publish`.
- **Hooks:** lifecycle (`shop.product`), taxonomy (`shop_category`, `shop_tag`), search, hook 11's `USES` ("<product> in the shop", "Sold as <product>"), server copy, the site's options (`SITE_OPTIONS`), and versions and the trash (0.1.13, hook 15: `shop.product`, every save of what the editor saves, prices included and stock left out, for staff holding `shop.product.manage`; a deleted product held for 30 days with its variants, their stock and its pictures), and proof of a sale (hook 16: the items, the payment, the receipt and the parcel); a rehearsal (hook 18, `shop.checkout`): one thing for sale taken to Stripe's page, which is ended there at once, with no order kept, no stock held and no order number used. It takes the one whose price is the nearest at or above 5.00, since Stripe refuses a few cents.
- **Web:**
  - **Marketplace › Products** (`/admin/shop/products`, `shop.product.manage`), drawn to VM Website's AdminProducts board: the note while the Marketplace isn't open, the chips by category, and the table with each product's picture, category, who handles it, price, stock and state.
  - **The product editor** (`/admin/shop/products/<id>`, `/new` for a new one), drawn on the kit as blog's post editor is (no board draws it): title, one line, the description in Markdown with its Preview, the variants (price, stock, Ships, Pre-order, Delivers), Publish and Unpublish, Delete (to Trash; refused while orders name it), the address, category and tags (new ones made with the words typed, for someone holding `kernel.taxonomy.manage`), the pictures from media's picker, and About. A save someone else got to first asks which to keep. History, beside Save, lists earlier versions.
  - **Marketplace › Orders** (`/admin/shop/orders`, `shop.order.manage`), drawn to the AdminOrders board: "2 orders are waiting to ship" with Ship the oldest, a search, the chips All, To ship, Shipped, Digital and Refunded, the table, and the order chosen beside it at `/admin/shop/orders/<id>`: ship with a tracking number, refund before shipping (asked first), resend the receipt, and other modules' actions on an order with nothing to ship (the kernel's slot `shop.order.actions`, decision 0089: downloads' "Resend download links"). Export saves what the view shows as CSV. The shipping rates are folded under the list (no board draws them).
  - `public.ts`: `useShopStatus`, `useProducts`, `useProduct`, `useCategories`, `useCart`, `useQuote`, `useCheckout`, `useBackFromCheckout`, `useMyOrders`, `useOrderView`, with `money`, `productPath` and the answers' types.
- **Permissions:** `shop.product.manage` (admin, editor), `shop.order.manage` (admin).
- **Export and erase:** a person's orders (`shop_orders`: what, when, the amounts, the address); erasing keeps the orders and their amounts, for the books, and forgets the name, email, address and card's last four.

## Settings and env vars

None. The money settings (currency, Stripe Tax, the seller's details, the Open switch) are payments'. The shipping rates are shop's own, set under Marketplace › Orders. The site's option:

- `Options(path="/shop")` in the site's `app/site/options.py` (hook 12): where the site's shop pages are, for links, Stripe's return addresses and server copy. When it isn't `/shop`, shop's server copy at `/shop` moves there, and the site's own server copy answers a product's page with `shop.public.page(db, slug)`, and lists the products in its listing and sitemap with `shop.public.products(db)`.

## Install notes

`mechframe add shop` (it adds payments and media, 0.2.15 or later, since a product's versions name its pictures with `names`). Connect Stripe on Payments first. Then set the shipping rates, add a product and publish it, make the owner's order that checks it (a test order; with a live key, a real one), and open the Marketplace on Payments. The site draws its own shop, product, cart and thank-you pages from `@/modules/shop/public`.

The rates are under Marketplace › Orders, Shipping rates; Add product on Marketplace › Products makes the first product, and Publish puts it in the shop.

## Extension points

- Backend `public.py`: `Options`, `base()`, `page(db, slug)`, `products(db, *, category=None)` (every live card, with `updated_at` a `datetime`) and `categories(db)`.
- A module that delivers: give a type through hook 11's `REFS`, listen to `shop.order.paid` (each line's `delivers` names your things), `shop.order.refunded` and `shop.order.held` (close what the order delivered while `held`, and open it after; nothing is revoked; `lost` is for what its page says), and read `kernel.refs.uses` to hold a delete while a variant delivers it. Its action on a paid order with nothing to ship goes in the kernel's web slot `shop.order.actions` (`{id, lazy, permission?}`, its part given `{orderId, number, status, delivers}`), which Orders draws beside Refund.
- Web `public.ts`, as above.

## Known limits

- The board's Import (WooCommerce) isn't built (the contract's §6). A product isn't scheduled from its editor: Publish is now.
- A version is what the editor saves, so bringing one back never puts a product on sale or takes it off, and brings its prices back with it: History shows them before it does. A variant taken off and brought back has no stock until staff set it.
- Refunds are of the whole order, before it ships. No discounts, gift cards or tips; no weight- or carrier-priced shipping; no cart on the server.
- An order the bank gave to the buyer before it shipped keeps its stock taken: put it back on the product by hand.
- Every currency payments offers has two decimals; `money` assumes it.
- Erasure finds a person's orders by their account and address. A guest's checkout still pending has neither until Stripe's notice names the buyer, so once paid it's kept as a guest's order, with what its receipt and shipping need.
- A guest's mailed link shows the order to anyone the mail is forwarded to. It has no end date.

## Source and license

New code for MechFrame, to the Marketplace contract's shop part (`dev plans/contracts/marketplace.md` §2 B, decisions 0087 and 0089) and VM Website's AdminProducts and AdminOrders boards. The owner's code, proprietary.
