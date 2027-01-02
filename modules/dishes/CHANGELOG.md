# Changelog: dishes

## 0.1.4

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): dishes are the site's own words, and stay.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.3

- Fixed: on a phone, a dish can be dragged by its dots. A finger could only press Move up and Move down.
- Changed: the list is the kit's `SortList` (decision 0156). A dish looks lifted while it's held, its dots take the arrow keys, Home and End, and are 44px on a phone.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.29` or later, so upgrade the kernel first.

## 0.1.2

- Added: **History** in a dish's editor (the kernel's hook 15, decision 0134): the last 50 saves, what differs from now in words, and Bring back this version. It goes through the dish's own save, so it's checked as any save is and can itself be undone. A version of the dish taken off since comes back with the id it had, so what pointed at it finds it again. What can't come (a picture the library or the site no longer has, a color or a home page place the site no longer names, an address another dish took, or any other address once the dish has been on the site) leaves the dish as it is now there, and the note names it.
- **On the site, bringing one back is a sign-off.** Only someone who may sign off can do it, it's recorded as theirs, and one without a summary, a picture or an allergen line is refused.
- Changed: a deleted dish goes to **Trash** for 30 days, and its delete dialog says so. The note after it has Undo. Restored, it's a draft with its parts, its versions, its pictures and its place in the order, and it waits for a sign-off as any draft does.
- Changed: a deleted dish's photos stay "Used in" that dish until it's gone for good, so the library keeps them meanwhile. `dishes.dish.deleted`, and `dishes.version.deleted` for each of its versions, go out then, not at the delete. A version taken off by a save still says so at once.
- It requires the kernel `^0.1.0-dev.15` and media `>=0.2.15`: run `mechframe upgrade kernel`, then upgrade media, first. No migration, and no route or answer of dishes' own changes.
- **To upgrade:** copy the module's files again over the site's.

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
