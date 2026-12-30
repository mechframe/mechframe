# Changelog: portfolio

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
