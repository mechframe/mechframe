# Changelog: pages

## 0.1.8

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): pages are the site's own words, and stay.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.7

- Changed: when a page goes live is picked with the kit's `DatePicker` (decision 0158): Tomorrow at 9 AM, Friday, Monday, or a day and time of its own, then the whole of it in words, the weekday and the time zone with it. A time that's gone by, or one the clocks skip, is refused in the page.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.1.6

- Fixed: a rarer accent mark in a page's title goes from its address and its letter stays, as the server does it. Such a mark cut the word in two with a hyphen.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: seen failing first.

## 0.1.5

- Fixed: with the question about someone else's save open, typing their words into the page and pressing Save said "Saved." and left the question open. It closes.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.4

- Added: **History** in a page's editor (the kernel's hook 15, decision 0134): the last 50 saves, what differs from now in words, and Bring back this version. It goes through the module's own save, so it's checked as any save is and can itself be undone. A page whose old address is another page's now, or the site's own, keeps the one it has, and the note says so.
- Changed: a deleted page goes to **Trash** for 30 days, and its delete dialog says so. The note after it has Undo. Restored, it's a draft with its words, its place in the menus, its address and the ones that led to it, wherever no page has taken them since.
- It requires the kernel `^0.1.0-dev.15`: run `mechframe upgrade kernel` first. No migration, and no route or answer of the module's own changes.

## 0.1.3

- Changed: a page's day, its "Updated" line (in the server copy too) and the one `public.ts`'s `day` writes, is in US order, "November 22, 2026", whatever order the reader's browser writes dates in (decision 0107; the owner's pick).

## 0.1.2

- Changed (decision 0105, `dev plans/contracts/kernel-people.md`): editors' names are read through the kernel's public `kernel.people`, not the kernel's own account table, so the kernel may change them without breaking this module. It requires the kernel `^0.1.0-dev.2`, the first build with `kernel.people`: run `mechframe upgrade kernel` first. No answer changes.

## 0.1.1

- Its page read, for a site whose own page answers `/:address`: `web/public.ts` (`usePage`, `isMoved`, `day` and the answer's types `LivePage` and `PageMoved`, as `@/modules/pages/public`). pages' own page reads through the same hook (MODULE.md, "Extension points").
- A live page says when it last changed, "Updated" and the day, under its title: in the server copy and on pages' own page.
- The editor's crossed saves, as blog's #123: a save that meets someone else's works from the fields as they stand when it's answered. A field typed back to its saved value while the save waited is asked about, what was typed while it waited survives the conflict's choice, and a publish that lands while a field is asked about shows in the Publish panel.

## 0.1.0

- First version: Markdown pages with addresses, moves that never chain, the header's and footer's menus (decision 0056), the list and the editor, the server copy, and the lifecycle, search, seed, privacy and dashboard hooks (`dev plans/contracts/pages.md`, approved 2026-11-21).
