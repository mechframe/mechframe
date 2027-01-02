# Changelog

## 0.2.4

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): each reaction stays, by an account that's made up.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.2.3 (2026-12-30)

- Changed: the words of a comment's heart, under the pointer, take the theme's `ext.accent-text` where it names one, else the accent as before. Machined Dark, new with the kernel's `0.1.0-dev.18`, names it: its accent is a button's fill, 3.8:1 as small words on its page. In every other theme nothing changes.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.

## 0.2.2 (2026-12-30)

- Changed: the weekly sweep leaves the reactions of a thing in Trash alone (the kernel's hook 15, decision 0134), so a post brought back has its own again. They go once it's let go. It requires the kernel `^0.1.0-dev.15`: run `mechframe upgrade kernel` first. No migration.

## 0.2.1 (2026-11-29)

- A comment's heart to VM Website's Post board (its C11, comments 0.1.1): 0 14px, 14px words at 600 in the body's colour, the 1px line beside Reply and Report, a 16px icon, and the accent on hover; pressed, still the accent's ring and wash.

## 0.2.0 (2026-11-28)

- For comments' hearts (decision 0069): `public.py`'s `counts(db, type, ids, key)`, how many pressed one reaction on each thing, so comments sorts Top by them; the row's `keys` (only those of the palette) and `small` (the Post board's 40px pill, a comment's heart); `web/public.ts`'s `primeReactions`, a page of rows read at once; and a row's read kept 30 seconds.

## 0.1.1 (2026-11-28)

- The row to VM Website's Post board (its X1 and X2, the owner's call that the board wins): a count is drawn in the font's own figures, not `tabular-nums`, and a pill's line height is `normal`, not its type token's 1.3. Checked in the reactions end-to-end test, in both themes.

## 0.1.0 (2026-11-28)

- Reactions (`dev plans/contracts/reactions.md`, decision 0068): Fire, Love and Mind blown under any module's live thing, named by its content type and id through item references; a count of each and the reader's own; adding for a verified member who may post, taking back for any member; one row each per person, thing and reaction; the palette as the settings section `reactions`; the weekly sweep of things that are gone; export and erase.
- The kernel's `content.reactions` slot and `ReactionParts` for it, and `signInFor` and `SESSION_KEY` on its web surface (decision 0068).
