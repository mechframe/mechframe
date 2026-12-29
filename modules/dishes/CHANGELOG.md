# Changelog: dishes

## 0.1.1

- A dish and each of its versions, as other modules point at them (`dishes.dish`, `dishes.version`), carry the dish's own allergen line and when it was last signed off (the kernel's `Ref.caution` and `Ref.changed`, decision 0125). swap-picker and nutrition-facts show the line beside their own words and ask for another look once the dish is signed off anew. It needs the kernel's `0.1.0-dev.12`; nothing else changes.

## 0.1.0

- The first build (`dev plans/contracts/dishes.md`, decision 0124):
  - dishes with a name, an address, a tagline, a summary, parts with the job each does, versions with ids of their own, an allergen line, a picture, a color, an order and a home page place; no field for an amount, a ratio, a temperature, a time or a method;
  - two permissions: `dishes.dish.manage` (add, edit drafts, order, take down) and `dishes.dish.sign_off` (mark as perfected, which publishes, take down and, with `manage`, change what's published), with who signed off and when on the record;
  - pictures from the site's own renders or the media library, each with an optional second frame of the same size;
  - Content › Dishes and a dish's editor, made for a phone first;
  - the public reads, `useDishes`, `useDish` (a draft too, for people who work on dishes) and `DraftNote`, for the pages the site draws itself;
  - server copy (`CollectionPage`, `MenuItem`, the sitemap), which a site may start its own from;
  - search, item references (`dishes.dish`, `dishes.version`), export and erase, the seed, and the site's options (`Options`, `Render`, `Color`, `Place`).
