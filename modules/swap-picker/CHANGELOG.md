# Changelog: swap-picker

## 0.1.0

- The first build (`dev plans/contracts/swap-picker.md`, decision 0122):
  - one picker for each place the site's code names (hook 12): a title, a line under it and 2 to 6 choices, each with a name, a picture (a render of the site's or a photo, either with a second frame), a color, up to two notes and an allergen line; a draft until someone with `swap-picker.picker.publish` puts it live;
  - no picker goes live, or stays as saved while live, with an empty allergen line, and nothing works one out;
  - a choice may be something else on the site, whose own allergen line shows beside the choice's (the kernel's `Ref.caution`), and a live picker is flagged when it changes later (`Ref.changed`), in its editor, in the list and under "Needs you";
  - Content › Swap picker and its editor, made for a phone first;
  - `public.ts`'s `useSwapPicker` and `SwapPicker`, `public.py`'s `words` and `picker`, and the seed.
