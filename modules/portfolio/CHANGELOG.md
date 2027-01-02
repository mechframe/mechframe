# Changelog: portfolio

## 0.1.13

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): pieces are the site's own words, and stay.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.12

- Changed: when a piece goes live is picked with the kit's `DatePicker` (decision 0158): Tomorrow at 9 AM, Friday, Monday, or a day and time of its own, then the whole of it in words, the weekday and the time zone with it. A time that's gone by, or one the clocks skip, is refused in the page.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.1.11

- Changed: "Avoid when" names `galleries` for many photos of one event or job. Nothing a site does changes.
- **To upgrade:** copy the module's files again over the site's. No migration.

## 0.1.10

- Fixed: a rarer accent mark in a piece's title goes from its address and its letter stays, as the server does it. Such a mark cut the word in two with a hyphen.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: seen failing first.

## 0.1.8

- Fixed: when someone else saved the Art page's settings first, Settings says to choose which values to keep and draws the choice, as every other section does. It said so and drew nothing, so the only way on was to reload.
- Fixed: when **Load more** fails, in Portfolio and on the Art page, what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.7

- Added: **History** in a piece's editor (the kernel's hook 15, decision 0134): the last 50 saves, what differs from now in words, and Bring back this version. It goes through the portfolio's own save, so it's checked as any save is and can itself be undone. What can't come (an address another piece took, a picture or a discipline deleted since, an artist who may not add pieces any more) leaves the piece as it is now there, and the note names it. An artist sees and brings back versions of their own pieces, but never changes who one is by.
- Changed: a deleted piece goes to **Trash** for 30 days, and its delete dialog says so. The note after it has Undo. Restored, it's a draft with its address, its picture, its discipline and its artist. An artist finds their own pieces there, staff holding `portfolio.piece.manage` every one.
- Changed: a deleted piece's picture stays "Used in" that piece until the piece is gone for good, so the library keeps the picture meanwhile. `portfolio.piece.deleted` goes out then, not at the delete.
- It requires the kernel `^0.1.0-dev.15` and media `>=0.2.15`: run `mechframe upgrade kernel`, then upgrade media, first. No migration, and no route or answer of the portfolio's own changes.
- **To upgrade:** copy the module's files again over the site's.

## 0.1.6

- Fixed: in a piece's editor, "Use theirs" with nothing else changed said "Saved." and left every field off until "Back to the form" was pressed. The question closes and the fields come back.
- **To upgrade:** copy the module's files again over the site's. No migration.

## 0.1.5

- Fixed: in a piece's editor, what was typed while a new piece's first save was on the way, or while it asked which of two versions to keep, was lost. The fields hold still for both, and come back as they were typed if the save doesn't go through.
- **To upgrade:** copy the module's files again over the site's. No migration.

## 0.1.4

- Fixed: in a piece's editor, Change picture with a photo that has no alt text yet, a fresh upload most of all, no longer reloads the page when its alt text is saved and loses the piece's unsaved edits. The picker's own form was inside the editor's, which a browser doesn't allow; it's beside it now.
- **To upgrade:** copy the module's files again over the site's. No migration.

## 0.1.3

- **New:** `useArtPage()` in `public.ts`, the Art page's lead and commission link, for a site that draws its own Art page (VM Website's PF3).
- Fixed, to VM Website's board of Collective › Portfolio: 18 px under the note about pieces with no artist, where there was none (PF1); and "No photo yet" is as big as a picture, not 4 px bigger each way (PF2), "No picture yet" in the editor too.
- **To upgrade:** copy the module's files again over the site's. No migration.

## 0.1.2

- Changed (decision 0105, `dev plans/contracts/kernel-people.md`): artists' names and who may be one are read through the kernel's public `kernel.people`, not the kernel's own account and role tables, so the kernel may change them without breaking this module. It requires the kernel `^0.1.0-dev.2`, the first build with `kernel.people`: run `mechframe upgrade kernel` first. No answer changes.

## 0.1.1

- Requires media `>=0.1.4 <0.3`, so a site takes media 0.2.0's videos with it; it uses nothing of media's that changed (decision 0083).

## 0.1.0

- The first build (`dev plans/contracts/portfolio.md`, decision 0074), from the Vibrant Mindz backend scaffold of 2026-11-15:
  - pieces with a picture from media, one discipline (the kernel's `portfolio_discipline`), the account they're credited to, a year, a few words and an optional YouTube link, drafted, scheduled and published through the kernel's lifecycle;
  - two permissions: `portfolio.piece.add` (add pieces, and change your own while you hold it) and `portfolio.piece.manage` (every piece, and its credit);
  - Collective › Portfolio, drawn to VM Website's AdminPortfolio board: the note while pieces have no artist, the chips, the tiles and their pills, the editor, and the Disciplines dialog;
  - the Art page at `/art`, `/art/:discipline` and `/art/piece/:slug`, drawn to the Art board, with its server copy (`VisualArtwork`, `CollectionPage`, the sitemap);
  - search, item references (`portfolio.piece`), export and erase, the seed, and the Settings section "Art page";
  - `public.py`'s `piece_cards` and `pieces_by`, and `public.ts`'s `PieceCard` and reads.
