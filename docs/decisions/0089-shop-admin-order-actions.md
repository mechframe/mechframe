# 0089: shop 0.1.1's admin pages, and the slot `shop.order.actions`

- **Date:** 2026-12-05
- **Status:** Decided; applied with shop 0.1.1. The owner approved `dev plans/contracts/marketplace.md` on 2026-12-02, which names the slot `shop.order.actions` (§2 B's hooks, §2 C's) and puts it in 0.1.1 (§8).
- **Context:**
  - shop 0.1.0 (decision 0087) had no admin pages. 0.1.1 draws Marketplace › Products and Orders to VM Website's boards (`design/site/AdminProducts.dc.html` and `AdminOrders.dc.html`), and a product's editor, which has no board, on the kit, as portfolio's is.
  - The boards draw things 0.1.0's admin answers didn't carry: who handles a product, its stock across variants, an order's items in words, member or guest, the oldest order waiting to ship and an order's picture.
  - An order that delivers another module's thing (downloads' files) needs that module's own action on its panel ("Resend download links"), but shop imports no module that delivers. Slots are typed in the kernel (`kernel/web/src/slots/types.ts`), and a slot whose part is given props has a kernel drawer, as `content.share` has `ShareParts` (decision 0067).
- **Decision:**
  1. **The slot** `shop.order.actions` takes `{id, lazy, permission?}`, its part given `{orderId, number, status, delivers}`, `delivers` the order's lines' things as hook 11 names them (`{type, id}`). shop's order panel draws `<OrderActionParts orderId number status delivers />` for a paid order with nothing to ship; the kernel's drawer draws each part in its own error boundary and nothing while no module on fills it, as `ShareParts` does. An entry without an id is refused at the start. The slot's name is in `SLOT_NAMES` and `schema/module.schema.json`.
  2. **Answers gain what the boards draw,** each shop's own and additive:
     - a product row's `stock` (across its variants, null when any is unlimited), `ships`, `preorder` and `handled_by` ("shop" when a variant ships or nothing delivers, then each delivering module);
     - an order row's `summary` ("2 × Badge tee, M"), `ships` (a line ships: a refund leaves nothing to ship, and the row still says "Not shipped", not "Withdrawn"), `member` and `refund_asked`, and the list's `oldest_to_ship` `{id, number, paid_at}` (the oldest paid order to ship, a refund asked left out);
     - an order's `picture`, its first line's product's first picture.
  3. **`POST /admin/preview`** `{description}` answers `{html}`, the Markdown made HTML on the server as a product's page draws it, for the editor's preview (`shop.product.manage`).
  4. **Pages:** `/admin/shop/products` (search, the category chips, a cursor), `/admin/shop/products/:id` (the editor; `new` for a new one), `/admin/shop/orders` and `/admin/shop/orders/:id` (the order beside the list, at its own address, with the view and search kept). `nav.admin` gains Products and Orders under Marketplace, by `shop.product.manage` and `shop.order.manage`.
  5. **The editor:** title, slug, line, words with a preview; pictures from media's picker in order; category and tags through taxonomy, a new term made when the person holds `kernel.taxonomy.manage`; About and Delivers through `/admin/refs` and `/admin/refs/pick`; variants (price, stock, pre-order, ships, delivers); the version on save, a 409 `shop.changed` drawn as the kit's three-way merge; publish, unpublish, and delete, held by `shop.in_use`.
  6. **Orders:** the note while orders wait to ship, with Ship the oldest; the views All, To ship, Shipped, Digital and Refunded with their counts; ship with a tracking number; refund the whole order before shipping, asked first, `shop.refund_underway` shown; resend the receipt; Export, the view's CSV.
  7. **The shipping rates** have no board: they're folded under Orders as "Shipping rates", the whole list saved at once (`PUT /admin/rates`). The list has a version (`GET /admin/rates` answers it, a save sends it): a save from an older read is 409 `shop.rates_changed` with the rates now, so two people's saves never undo each other unseen (CodeRabbit on #222).
- **Alternatives:**
  - shop drawing `SlotOutlet` with the props itself. Not taken: the kit's slots given props are drawn by a kernel part (decision 0060), so the module that fills one never depends on the one that points.
  - Rates on Payments' page, as its board draws them. Not taken: they're shop's (decision 0086's notes), and payments imports nothing of shop's.
  - Building the board's Import. Not taken: §2 B has no import; it waits for a site that asks.
  - Scheduling in the editor. Not taken: 0.1.1 publishes and unpublishes; `Publishable`'s schedule is offered when a board draws it.
- **Consequences:**
  - SPEC 8's slots paragraph gains `shop.order.actions` and `OrderActionParts`; the change log a line.
  - The contract's "Changes after approval" notes the answers' additions, `POST /admin/preview`, the rates on Orders with their version and what isn't built.
  - downloads 0.1.0 (the side lane, #221) has the part, "Resend download links"; a downloads 0.1.1 patch fills the slot.
  - The end-to-end suite runs in three Playwright projects: payments' specs, which disconnect the site's one Stripe connection to measure its board; the Marketplace's (shop's), after them; and the rest alongside. `--no-deps` runs the Marketplace's alone.
- **See:** `dev plans/contracts/marketplace.md` §2 B, §2 C and §8; decisions 0060, 0067, 0081 and 0087.
