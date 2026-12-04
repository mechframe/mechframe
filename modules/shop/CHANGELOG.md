# Changelog: shop

## 0.1.0

- Added (decision 0087, `dev plans/contracts/marketplace.md` §2 B): products with variants, stock, pictures, a category and tags, publishable, about another module's thing, and delivering others' things once paid; the cart's quote; checkout that holds stock and starts Stripe's through payments in one transaction, a second buyer of the last one waiting then refused; payments' three events acted on once each, in any order; orders numbered from 1001, shipped with tracking, refunded before shipping, receipts, the CSV export; shipping rates by region; the Dashboard's item and steps, search, hook 11's uses, server copy, privacy and the site's path. The web gives `public.ts`'s reads, the cart, checkout and the buyer's orders; the admin pages come with 0.1.1.
