# Changelog: snag-list

## 0.1.2

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): snags are staff's, about the site, and stay.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.1

Three small faults its first site found. Nothing to migrate.

- On a computer, the bar you point with says all of "Links and buttons do nothing while you point.", where the end of it was cut off.
- On the Snag list page, an address isn't broken in the middle of a word like "/marketplace": its column keeps room for about 14 letters, and a long address goes on at its next part. One part longer than that can still break inside itself where there's no more room.
- The page names the theme each one was seen in only on a site that offers light and dark. On a site with one theme it said the same in every row. It's still kept, and **Copy as text** still says it.

## 0.1.0

The first version (`dev plans/contracts/snag-list.md`, decision 0160).

- A flag on the site's own pages, for staff alone. **Point at it** picks what's pressed, by mouse, finger or keys, and the page never hears the press. What's wrong is said in words, or of the whole page.
- Each open one numbered at its spot on the page. **Mark fixed**, then **It's good** or **Still wrong** once somebody has looked.
- `/admin/snags`: to fix, to check and done, each opened where it is, and in a window as wide as it was seen.
- What's to fix as text, page by page, for a person or an AI agent.
- It requires the kernel `^0.1.0-dev.34`, which has the slot `site.tools`.
