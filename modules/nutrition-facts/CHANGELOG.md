# Changelog: nutrition-facts

## 0.1.0

- The first build (`dev plans/contracts/nutrition-facts.md`, decision 0123):
  - one panel for each thing, by item reference: its serving, one or two named sources and each nutrient's amount, a draft until someone with `nutrition-facts.panel.publish` puts it live;
  - visitors get the amounts rounded by the US label's rules, with the % Daily Value, and staff alone the amounts as typed;
  - every number an estimate until someone says it isn't, and always one while a food database is a source;
  - a live panel is flagged when what it's for changes later (the kernel's `Ref.changed`), in its editor, in the list and under "Needs you";
  - Content › Nutrition facts and its editor, with the panel as visitors see it beside the form;
  - `public.ts`'s `useNutrition` and `NutritionPanel`, `public.py`'s `words` and `panels`, `Options(about=)` (hook 12) and the seed.
