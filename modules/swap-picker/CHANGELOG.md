# Changelog: swap-picker

## 0.1.4

- Changed: "What is it?" is the kit's window (`ItemPicker`, decision 0155): every kind of thing is searched at once as it's typed. The kind had to be picked first, then Search pressed.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.28` or later, so upgrade the kernel first.

## 0.1.3

- Fixed: when **Load more** fails, in "What is it?", what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.2

- Added: **History** in a picker's editor (the kernel's hook 15, decision 0134): the last 50 saves, what differs from now in words, and Bring back this version. It goes through the module's own save, so it's checked as any save is and can itself be undone. On a picker that's on the site it takes `swap-picker.picker.publish`, as a save there does. A choice removed since comes back with the id it had. What can't come (a picture deleted since, a render or a color the site's code dropped, what a choice was on the site) leaves the choice as it is now there, and the note names it.
- A choice linked to a dish that comes back other than it is now counts as not read beside its dish: a picker on the site is flagged until someone looks.
- Changed: a deleted picker goes to **Trash** for 30 days, and its delete dialog says so. After a delete the editor goes to the list, with Undo in the note. Restored, it's a draft in its place, with its id and its choices' ids. While the place has a new picker, restoring is refused: 409 `swap-picker.place_taken`.
- Changed: a deleted picker's photos stay "Used in" it until it's gone for good, so the library keeps them meanwhile.
- `AdminPicker` answers the picker's `id` too, and `/admin/swap-picker/<id>` goes on to its place's address.
- It requires the kernel `^0.1.0-dev.15` and media `>=0.2.15`: run `mechframe upgrade kernel`, then upgrade media, first. No migration.
- **To upgrade:** copy the module's files again over the site's.

## 0.1.1

- Fixed: a page whose place has no picker on the site yet logged a 404 in the browser's console at every visit. `GET /pickers/{place}` now answers 200 with `{empty: true}` for a place the site's code names with no picker live, a draft's included; a place it doesn't name is still 404. `useSwapPicker` gives `picker: null` as before, with `error` null too, and `SwapPicker` still draws nothing.
- **To upgrade:** copy the module's files again over the site's. No migration. Code of your own that calls the address itself gets `{empty: true}` where it had a 404.

## 0.1.0

- The first build (`dev plans/contracts/swap-picker.md`, decision 0122):
  - one picker for each place the site's code names (hook 12): a title, a line under it and 2 to 6 choices, each with a name, a picture (a render of the site's or a photo, either with a second frame), a color, up to two notes and an allergen line; a draft until someone with `swap-picker.picker.publish` puts it live;
  - no picker goes live, or stays as saved while live, with an empty allergen line, and nothing works one out;
  - a choice may be something else on the site, whose own allergen line shows beside the choice's (the kernel's `Ref.caution`), and a live picker is flagged when it changes later (`Ref.changed`), in its editor, in the list and under "Needs you";
  - Content › Swap picker and its editor, made for a phone first;
  - `public.ts`'s `useSwapPicker` and `SwapPicker`, `public.py`'s `words` and `picker`, and the seed.
