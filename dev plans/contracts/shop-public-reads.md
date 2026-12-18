---
feature: shop's public reads for a site's own Marketplace pages, the `shop` module 0.1.6 (SP10 to SP12)
status: approved
approved: 2026-12-17, §8's two answers, each as recommended
plan: VM Website's `dev plans/2026-12-17-ask-shop-public-reads.md`; the owner picked SP10 to SP12 on 2026-12-17
pr: "#273"
---

# Contract: shop's public reads (SP10 to SP12)

## 1. Goal

A site that draws its own Marketplace pages, as VM Website does at `/marketplace`, can do three things it can't today:

- **SP10:** list every live product in its own server copy and sitemap. Shop's own sitemap answers nothing once `Options(path=...)` moves its pages, and `shop.public` gives only one product's page.
- **SP11:** show the categories that have something in them. Nothing public lists them; a card names only its own.
- **SP12:** say "From $20.00" when a product's other variants cost more. A card's `price` is the cheapest variant's, with nothing to say the rest differ.

All three only add. Nothing that answers today changes or goes.

## 2. Interfaces

**Python, `shop.public`** (for the site's own code, SPEC 7):

- `await products(db, *, category=None) -> list[dict]`: every live product, newest published first, each the card `GET /products` gives it, with `updated_at` (a `datetime`, for `server_copy.Entry(modified=...)`). A `category` slug keeps that category's only; an unknown one gives `[]`. No pages: a sitemap needs them all.
- `await categories(db) -> list[dict]`: `{slug, label}` for each `shop_category` term with a live product, in the vocabulary's order (position, then slug), as portfolio's `live_disciplines`.

**HTTP, `/api/shop`:**

| Route | Access | What |
|---|---|---|
| `GET /categories` | public, `max-age=60` | `{items: [{slug, label}]}`, as `categories(db)` |
| `GET /products`, `GET /products/{slug}` | as today | each card gains `updated_at` and `price_varies` |

**The card** (`ProductCard`, and so `LiveProduct`, which extends it) gains:

- `updated_at`: when the product last changed.
- `price_varies`: true when some variant costs more than `price`. Every variant counts, sold out or not, as `price` already does.

**Web, `public.ts`:** `useCategories()`, and the type `Category` (`{slug, label}`).

## 3. Data

No migration and no new table. The reads use `shop_product`, `shop_variant` and the kernel's terms as they are.

## 4. Files, in one PR

- `modules/shop/backend/shop/`: `service.py` (`live_products`, `live_categories`, the card's two fields), `public.py`, `router.py`, `schemas.py`.
- `modules/shop/web/`: `api.ts`, `reads.ts`, `public.ts`; `schema.ts` and `openapi.json` regenerated.
- Tests first, each seen failing: `modules/shop/tests/contract/` (the route, both fields, `products` and `categories`, a draft and a scheduled product left out) and `tests/web/` (`useCategories`).
- `module.json` 0.1.6, `CHANGELOG.md`, `MODULE.md`; `catalog.json` and `docs/HOST-VARIABLES.md` regenerated; a line in `marketplace.md`'s "Changes after approval".

## 5. Conventions this follows

Public reads cached a minute as `GET /products` is; terms read through `kernel.taxonomy` (hook 2) as portfolio does; `shop.public` re-exports from `service` and `server_copy`, as `page` does. US words and dates (decision 0107).

## 6. Non-goals

- Shop's own sitemap and listing at a moved path. The site's server copy answers those with `products(db)` (§8, 2).
- The admin's "From". Its row says "From" when a product has more than one variant, even if they cost the same. That's a board's words, left as they are.
- Which price a card shows when the cheapest variant is sold out. It stays the cheapest of all, as today.
- Shop's own public pages. There are none in MechFrame; the site draws them.

## 7. Acceptance

- `GET /api/shop/categories` names a category only while it has a live product, in staff's order, and drops it when its last product goes back to draft.
- A card says `price_varies: true` for $20 and $40 variants, and false for one variant, or two at $20.
- `products(db)` gives the live products with their `updated_at`, and leaves out drafts and products scheduled for later.
- Shop's backend stays at 85% of its lines or more; lint, types and the module contract lint pass.

## 8. Open questions

1. **SP12's form.** A flag, `price_varies` (recommended: what VM Website asked for; a card says "From" and nothing more), or the dearest price, `price_max` (a site could also show "$20 to $40", but each site compares the prices itself).
2. **Shop's own sitemap when its pages move.** Leave it empty, as today (recommended: the site lists what it draws with `products(db)`, and nothing is listed twice), or list the moved addresses (every moved site gets a sitemap with no work, but a site that also lists them sends each twice, and one that draws no product pages yet sends addresses that 404).
