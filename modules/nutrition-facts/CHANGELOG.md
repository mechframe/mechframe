# Changelog: nutrition-facts

## 0.1.4

- Fixed: a new source has no kind picked. It started as **A lab's analysis**, so a panel whose numbers came off a product's label could say a lab had measured them, unless somebody noticed.
- Changed: a panel can't go on the site, or be saved there, until each source says its kind as well as its name: 422 `nutrition-facts.not_ready`. A draft may be saved without.
- Changed: in a save, a source's `kind` may be null or left out, and staff's answers may say null. The public's never do.
- **To upgrade:** copy the module's files again over the site's. No migration. **Then look at each panel on the site that says "A lab's analysis"**, and pick the right kind where no lab was asked: nothing can tell those from the true ones.
- Tests: each seen failing first.

## 0.1.3

- Changed: "What's the panel for?" is the kit's window (`ItemPicker`, decision 0155): every kind of thing is searched at once as it's typed. One that has a panel already still links to it.
- Changed: the day a source's numbers were taken says its weekday under it (the kit's `DatePicker`, decision 0158).
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.1.2

- Fixed: when **Load more** fails, in "What's the panel for?", what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.1

- Added: **History** in a panel's editor (the kernel's hook 15, decision 0134): the last 50 saves, what differs from now in words, and Bring back this version. It goes through the module's own save, so it's checked as any save is and can itself be undone. On a panel that's on the site it takes `nutrition-facts.panel.publish`, as a save there does, and one that lacks what a panel there needs is refused.
- Numbers brought back onto a panel that's on the site were typed for the dish as it was then, so the panel is flagged until someone says they're right.
- Changed: a deleted panel goes to **Trash** for 30 days with its numbers, and its delete dialog says so. The note after it has Undo. Restored, it's a draft with its id, for the same thing. While that thing has a new panel, restoring is refused: 409 `nutrition-facts.exists`.
- It requires the kernel `^0.1.0-dev.15`: run `mechframe upgrade kernel` first. No migration, and no route or answer of the module's own changes.
- **To upgrade:** copy the module's files again over the site's.

## 0.1.0

- The first build (`dev plans/contracts/nutrition-facts.md`, decision 0123):
  - one panel for each thing, by item reference: its serving, one or two named sources and each nutrient's amount, a draft until someone with `nutrition-facts.panel.publish` puts it live;
  - visitors get the amounts rounded by the US label's rules, with the % Daily Value, and staff alone the amounts as typed;
  - every number an estimate until someone says it isn't, and always one while a food database is a source;
  - a live panel is flagged when what it's for changes later (the kernel's `Ref.changed`), in its editor, in the list and under "Needs you";
  - Content › Nutrition facts and its editor, with the panel as visitors see it beside the form;
  - `public.ts`'s `useNutrition` and `NutritionPanel`, `public.py`'s `words` and `panels`, `Options(about=)` (hook 12) and the seed.
