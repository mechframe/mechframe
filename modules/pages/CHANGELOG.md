# Changelog: pages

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
